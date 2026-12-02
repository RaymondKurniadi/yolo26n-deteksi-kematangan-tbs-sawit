# Deteksi Tingkat Kematangan TBS Kelapa Sawit (YOLO26n NMS-Free & Web FastAPI)

Repositori ini berisi notebook eksperimen Google Colaboratory (GPU NVIDIA T4) serta implementasi aplikasi web berbasis Python FastAPI, Bootstrap 5.3, dan MySQL untuk deteksi tingkat kematangan Tandan Buah Segar (TBS) kelapa sawit tiga kelas (**Mentah**, **Matang**, dan **Terlalu Matang**).

## Struktur Repositori
- `YOLO26n_Deteksi_Kematangan_TBS_Sawit.ipynb` — Notebook pelatihan, evaluasi data uji, ekspor ONNX bebas NMS, dan pengujian lintas-dataset (*Out-of-Distribution*).
- `tbs_yolo26_web/` — Kode sumber sistem web (`backend/`, `frontend/`, `models/best_yolo26n_tbs.pt`, `uploads/` berisi 5 citra sampel input & output, `schema.sql`, `requirements.txt`, dan `CARA_MENJALANKAN.txt`).

## Ringkasan Kinerja Model Optimal (Skenario 1: 50 Epoch, lr0 = 0,01)
- **mAP@50 (Data Uji, 78 citra):** 87,06% | **Precision:** 85,94% | **Recall:** 76,82% | **F1-Score:** 81,13%
- **Latensi GPU NVIDIA T4:** 14,55 ms (`.pt`) / 13,04 ms (`.onnx` NMS-Free)
- **Latensi Inferensi Web Lokal:** rata-rata 54,22 ms (47,47–61,21 ms)
- **Uji Lintas-Dataset (OOD, 5 citra):** 4/5 tepat (80%), rata-rata *confidence* 61,31%

## Cara Menjalankan Aplikasi Web
1. Klik tombol hijau **Code → Download ZIP**, lalu ekstrak berkasnya.
2. Ikuti langkah instalasi MySQL (`schema.sql`), pembuatan `venv`, dan eksekusi `uvicorn` pada berkas `tbs_yolo26_web/CARA_MENJALANKAN.txt`.
