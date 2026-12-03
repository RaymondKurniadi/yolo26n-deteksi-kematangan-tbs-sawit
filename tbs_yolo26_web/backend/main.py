import io
import os
import time
import uuid
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List

import cv2
import numpy as np
import mysql.connector
from mysql.connector import Error as MySQLError
from PIL import Image, UnidentifiedImageError
from dotenv import load_dotenv
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from ultralytics import YOLO
from ultralytics.cfg import DEFAULT_CFG_DICT

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("tbs-yolo26-backend")

MODEL_PATH = BASE_DIR / os.getenv("MODEL_PATH", "models/best_yolo26n_tbs.pt")
CONF_THRESHOLD = float(os.getenv("CONF_THRESHOLD", "0.25"))
NMS_FREE_KWARGS = {"nms": False} if "nms" in DEFAULT_CFG_DICT else {}

UPLOAD_ORIG_DIR = BASE_DIR / "uploads" / "original"
UPLOAD_RES_DIR = BASE_DIR / "uploads" / "results"
FRONTEND_DIR = BASE_DIR / "frontend"

UPLOAD_ORIG_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_RES_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png"}
ALLOWED_MIMES = {"image/jpeg", "image/png", "image/jpg", "image/pjpeg", "image/x-png"}

# Kode warna BGR sesuai rancangan Bab 3.5.6: Merah=Mentah, Hijau=Matang, Biru=Terlalu Matang
CLASS_COLORS_BGR = {
    "mentah": (37, 48, 217),          # Merah (#D93025)
    "matang": (71, 168, 46),          # Hijau (#2EA847)
    "terlalu_matang": (232, 115, 26), # Biru  (#1A73E8)
}

CLASS_DISPLAY_ID = {
    "mentah": "Mentah",
    "matang": "Matang",
    "terlalu_matang": "Terlalu Matang",
}

ml_state: Dict[str, Any] = {"model": None}


def normalize_class_label(raw_name: str) -> str:
    """Menormalisasi label kelas dari model.names secara dinamis tanpa bergantung urutan indeks."""
    key = str(raw_name).strip().lower().replace("-", "_").replace(" ", "_")
    if any(k in key for k in ("terlalu", "over_ripe", "overripe")):
        return "terlalu_matang"
    if any(k in key for k in ("mentah", "under_ripe", "underripe", "unripe")):
        return "mentah"
    if any(k in key for k in ("matang", "ripe")):
        return "matang"
    return key


def get_db_connection():
    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "db_tbs_sawit"),
        connect_timeout=5,
    )


def save_detection_history(
    nama_file_citra: str,
    jumlah_mentah: int,
    jumlah_matang: int,
    jumlah_terlalu_matang: int,
    waktu_latensi: float,
) -> Dict[str, Any]:
    """Mencatat riwayat deteksi otomatis ke tabel tb_riwayat_deteksi (Bab 3.5.2)."""
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        sql = """
            INSERT INTO tb_riwayat_deteksi
                (nama_file_citra, jumlah_mentah, jumlah_matang, jumlah_terlalu_matang, waktu_latensi)
            VALUES (%s, %s, %s, %s, %s)
        """
        cursor.execute(
            sql,
            (
                nama_file_citra,
                int(jumlah_mentah),
                int(jumlah_matang),
                int(jumlah_terlalu_matang),
                round(float(waktu_latensi), 2),
            ),
        )
        conn.commit()
        return {"saved": True, "id_deteksi": cursor.lastrowid, "error": None}
    except MySQLError as exc:
        logger.warning("Gagal mencatat ke MySQL: %s", exc)
        return {"saved": False, "id_deteksi": None, "error": str(exc)}
    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Memuat bobot YOLO26n satu kali saat startup & menjalankan warm-up."""
    if not MODEL_PATH.exists():
        logger.error("Berkas model tidak ditemukan di %s", MODEL_PATH)
    else:
        logger.info("Memuat model YOLO26n dari %s ...", MODEL_PATH)
        model = YOLO(str(MODEL_PATH), task="detect")
        dummy = np.zeros((640, 640, 3), dtype=np.uint8)
        _ = model.predict(dummy, imgsz=640, conf=CONF_THRESHOLD, verbose=False, **NMS_FREE_KWARGS)
        ml_state["model"] = model
        logger.info("Model YOLO26n siap (mode NMS-free) dengan kelas: %s", model.names)
    yield
    ml_state.clear()


app = FastAPI(
    title="Sistem Deteksi Kematangan TBS Kelapa Sawit - YOLO26n",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR / "static")), name="static")
app.mount("/uploads", StaticFiles(directory=str(BASE_DIR / "uploads")), name="uploads")


@app.get("/")
async def serve_spa():
    return FileResponse(str(FRONTEND_DIR / "index.html"))


@app.get("/api/health")
async def health_check():
    return {
        "status": "ok",
        "model_loaded": ml_state.get("model") is not None,
        "model_path": str(MODEL_PATH.name),
    }


@app.post("/api/detect")
async def detect_tbs(file: UploadFile = File(...)):
    """Validasi berkas, inferensi YOLO26n bebas NMS, render bounding box, dan simpan ke MySQL."""
    if ml_state.get("model") is None:
        raise HTTPException(
            status_code=503,
            detail="Model YOLO26n belum tersedia. Tempatkan best_yolo26n_tbs.pt di folder models/.",
        )

    orig_filename = file.filename or "citra_tbs.jpg"
    ext = Path(orig_filename).suffix.lower()

    if ext not in ALLOWED_EXTENSIONS or (file.content_type and file.content_type.lower() not in ALLOWED_MIMES):
        raise HTTPException(
            status_code=400,
            detail=f"Format berkas '{orig_filename}' tidak didukung. Hanya menerima format JPG atau PNG.",
        )

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Berkas citra kosong.")

    try:
        pil_img = Image.open(io.BytesIO(raw_bytes))
        pil_img.verify()
    except (UnidentifiedImageError, Exception):
        raise HTTPException(
            status_code=400,
            detail=f"Berkas '{orig_filename}' rusak atau bukan citra JPG/PNG yang valid.",
        )

    np_arr = np.frombuffer(raw_bytes, np.uint8)
    img_bgr = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
    if img_bgr is None:
        raise HTTPException(status_code=400, detail="Gagal membaca matriks piksel citra.")

    unique_id = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    safe_ext = ".png" if ext == ".png" else ".jpg"
    orig_saved_name = f"orig_{unique_id}{safe_ext}"
    res_saved_name = f"det_{unique_id}.jpg"

    orig_save_path = UPLOAD_ORIG_DIR / orig_saved_name
    res_save_path = UPLOAD_RES_DIR / res_saved_name
    orig_save_path.write_bytes(raw_bytes)

    model: YOLO = ml_state["model"]
    t_start = time.perf_counter()
    results = model.predict(
        img_bgr,
        imgsz=640,
        conf=CONF_THRESHOLD,
        verbose=False,
        **NMS_FREE_KWARGS,
    )
    t_end = time.perf_counter()

    res = results[0]
    speed_info = res.speed or {}
    raw_infer_ms = float(speed_info.get("inference", (t_end - t_start) * 1000.0))
    total_infer_ms = (t_end - t_start) * 1000.0

    counts = {"mentah": 0, "matang": 0, "terlalu_matang": 0}
    detections: List[Dict[str, Any]] = []
    annotated = img_bgr.copy()

    h_img, w_img = annotated.shape[:2]
    thickness = max(2, int(round(min(h_img, w_img) / 260)))
    font_scale = max(0.55, min(1.05, min(h_img, w_img) / 750.0))

    for box in res.boxes:
        x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
        conf = float(box.conf[0])
        cid = int(box.cls[0])
        raw_cls = res.names[cid]
        norm_cls = normalize_class_label(raw_cls)

        if norm_cls in counts:
            counts[norm_cls] += 1

        disp_cls = CLASS_DISPLAY_ID.get(norm_cls, raw_cls)
        color = CLASS_COLORS_BGR.get(norm_cls, (255, 255, 255))
        label_text = f"{disp_cls} {conf * 100:.1f}%"

        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, thickness)
        (tw, th), baseline = cv2.getTextSize(label_text, cv2.FONT_HERSHEY_SIMPLEX, font_scale, max(1, thickness - 1))
        y_top = max(0, y1 - th - baseline - 8)
        cv2.rectangle(annotated, (x1, y_top), (min(w_img, x1 + tw + 10), y_top + th + baseline + 8), color, -1)
        cv2.putText(
            annotated,
            label_text,
            (x1 + 5, y_top + th + 4),
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale,
            (255, 255, 255),
            max(1, thickness - 1),
            cv2.LINE_AA,
        )

        detections.append({
            "kelas": disp_cls,
            "kode_kelas": norm_cls,
            "confidence": round(conf * 100.0, 2),
            "bbox": [x1, y1, x2, y2],
        })

    cv2.imwrite(str(res_save_path), annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 92])

    db_file_record = f"uploads/original/{orig_saved_name} | uploads/results/{res_saved_name}"
    db_status = save_detection_history(
        nama_file_citra=db_file_record,
        jumlah_mentah=counts["mentah"],
        jumlah_matang=counts["matang"],
        jumlah_terlalu_matang=counts["terlalu_matang"],
        waktu_latensi=total_infer_ms,
    )

    return {
        "status": "success",
        "filename": orig_filename,
        "resolution": f"{w_img} x {h_img} px",
        "result_image_url": f"/uploads/results/{res_saved_name}",
        "original_image_url": f"/uploads/original/{orig_saved_name}",
        "counts": {
            "mentah": counts["mentah"],
            "matang": counts["matang"],
            "terlalu_matang": counts["terlalu_matang"],
            "total": counts["mentah"] + counts["matang"] + counts["terlalu_matang"],
        },
        "latency_ms": round(total_infer_ms, 2),
        "raw_inference_ms": round(raw_infer_ms, 2),
        "detections": detections,
        "database": db_status,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


@app.get("/api/history")
async def get_history(limit: int = 10):
    """Mengambil catatan terbaru dari tb_riwayat_deteksi untuk verifikasi Skenario 5."""
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id_deteksi, waktu_deteksi, nama_file_citra,
                   jumlah_mentah, jumlah_matang, jumlah_terlalu_matang, waktu_latensi
            FROM tb_riwayat_deteksi
            ORDER BY id_deteksi DESC
            LIMIT %s
            """,
            (int(limit),),
        )
        rows = cursor.fetchall()
        for r in rows:
            if r.get("waktu_deteksi"):
                r["waktu_deteksi"] = str(r["waktu_deteksi"])
            r["waktu_latensi"] = float(r["waktu_latensi"])
        return {"status": "ok", "data": rows}
    except MySQLError as exc:
        return {"status": "error", "data": [], "message": str(exc)}
    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()