(() => {
  const ALLOWED_EXT = ["jpg", "jpeg", "png"];
  const ALLOWED_MIME = ["image/jpeg", "image/png", "image/jpg", "image/pjpeg", "image/x-png"];

  const viewHome = document.getElementById("viewHome");
  const viewPreview = document.getElementById("viewPreview");
  const viewProcessing = document.getElementById("viewProcessing");
  const viewResult = document.getElementById("viewResult");

  const fileInput = document.getElementById("fileInput");
  const dropZone = document.getElementById("dropZone");
  const errorBanner = document.getElementById("errorBanner");
  const errorMessageText = document.getElementById("errorMessageText");
  const btnCloseError = document.getElementById("btnCloseError");
  const btnStartHome = document.getElementById("btnStartHome");

  const previewImage = document.getElementById("previewImage");
  const metaFilename = document.getElementById("metaFilename");
  const metaFormat = document.getElementById("metaFormat");
  const metaSize = document.getElementById("metaSize");
  const metaResolution = document.getElementById("metaResolution");
  const btnStartDetect = document.getElementById("btnStartDetect");
  const btnChangeImage = document.getElementById("btnChangeImage");

  const processingThumb = document.getElementById("processingThumb");
  const processingProgress = document.getElementById("processingProgress");

  const resultImage = document.getElementById("resultImage");
  const resLatency = document.getElementById("resLatency");
  const resWebTime = document.getElementById("resWebTime");
  const countMentah = document.getElementById("countMentah");
  const countMatang = document.getElementById("countMatang");
  const countOver = document.getElementById("countOver");
  const countTotal = document.getElementById("countTotal");
  const detectionList = document.getElementById("detectionList");
  const dbSavedBadge = document.getElementById("dbSavedBadge");
  const btnDetectAnother = document.getElementById("btnDetectAnother");
  const btnOpenHistory = document.getElementById("btnOpenHistory");
  const historyTableBody = document.getElementById("historyTableBody");

  let selectedFile = null;
  let currentObjectUrl = null;

  function showView(target) {
    [viewHome, viewPreview, viewProcessing, viewResult].forEach((el) => el.classList.add("d-none"));
    target.classList.remove("d-none");
  }

  function showFormatError(message) {
    errorMessageText.textContent = message;
    errorBanner.classList.remove("d-none");
    errorBanner.classList.add("d-flex");
    dropZone.classList.add("drop-zone-error");
    btnStartHome.disabled = true;
    selectedFile = null;
    showView(viewHome);
  }

  function clearError() {
    errorBanner.classList.add("d-none");
    errorBanner.classList.remove("d-flex");
    dropZone.classList.remove("drop-zone-error");
  }

  function formatFileSize(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function validateAndPreviewFile(file) {
    if (!file) return;
    const ext = file.name.includes(".") ? file.name.split(".").pop().toLowerCase() : "";
    const isExtValid = ALLOWED_EXT.includes(ext);
    const isMimeValid = !file.type || ALLOWED_MIME.includes(file.type.toLowerCase());

    if (!isExtValid || !isMimeValid) {
      showFormatError(
        `Berkas "${file.name}" ditolak. Sistem hanya menerima berkas citra berformat JPG, JPEG, atau PNG.`
      );
      fileInput.value = "";
      return;
    }

    clearError();
    selectedFile = file;
    if (currentObjectUrl) URL.revokeObjectURL(currentObjectUrl);
    currentObjectUrl = URL.createObjectURL(file);

    const imgObj = new Image();
    imgObj.onload = () => {
      previewImage.src = currentObjectUrl;
      processingThumb.src = currentObjectUrl;
      metaFilename.textContent = file.name;
      metaFormat.textContent = ext.toUpperCase();
      metaSize.textContent = formatFileSize(file.size);
      metaResolution.textContent = `${imgObj.naturalWidth} × ${imgObj.naturalHeight} px`;
      showView(viewPreview);
    };
    imgObj.onerror = () => {
      showFormatError(`Berkas "${file.name}" tidak dapat dibaca sebagai citra JPG/PNG yang sah.`);
    };
    imgObj.src = currentObjectUrl;
  }

  async function runDetection() {
    if (!selectedFile) return;

    btnStartDetect.disabled = true;
    btnChangeImage.disabled = true;
    processingProgress.style.width = "35%";
    showView(viewProcessing);

    const formData = new FormData();
    formData.append("file", selectedFile);

    const tClientStart = performance.now();
    try {
      processingProgress.style.width = "70%";
      const response = await fetch("/api/detect", {
        method: "POST",
        body: formData,
      });

      const data = await response.json();
      const totalClientMs = performance.now() - tClientStart;

      if (!response.ok) {
        showFormatError(data.detail || "Terjadi kesalahan saat memproses citra di peladen.");
        return;
      }

      processingProgress.style.width = "100%";
      resultImage.src = `${data.result_image_url}?t=${Date.now()}`;
      resLatency.textContent = `${data.latency_ms.toFixed(1)} ms`;
      resWebTime.textContent = `${totalClientMs.toFixed(0)} ms`;

      countMentah.textContent = data.counts.mentah;
      countMatang.textContent = data.counts.matang;
      countOver.textContent = data.counts.terlalu_matang;
      countTotal.textContent = data.counts.total;

      if (data.database && data.database.saved) {
        dbSavedBadge.className = "badge bg-success-subtle text-success border border-success px-3 py-2";
        dbSavedBadge.innerHTML = `<i class="bi bi-database-check me-1"></i>Tersimpan di MySQL (ID #${data.database.id_deteksi})`;
      } else {
        dbSavedBadge.className = "badge bg-warning-subtle text-warning-emphasis border border-warning px-3 py-2";
        dbSavedBadge.innerHTML = `<i class="bi bi-database-exclamation me-1"></i>MySQL Tidak Aktif`;
      }

      if (data.detections && data.detections.length > 0) {
        const badgeColor = {
          mentah: "text-bg-danger",
          matang: "text-bg-success",
          terlalu_matang: "text-bg-primary",
        };
        detectionList.innerHTML = data.detections
          .map(
            (det, idx) => `
              <div class="d-flex justify-content-between align-items-center py-1 border-bottom">
                <span>#${idx + 1} <span class="badge ${badgeColor[det.kode_kelas] || "text-bg-secondary"}">${det.kelas}</span></span>
                <span class="fw-semibold">${det.confidence.toFixed(1)}%</span>
              </div>
            `
          )
          .join("");
      } else {
        detectionList.innerHTML = `<div class="text-secondary text-center py-2">Tidak ada objek TBS terdeteksi di atas ambang kepercayaan.</div>`;
      }

      showView(viewResult);
    } catch (err) {
      showFormatError(`Gagal terhubung ke peladen FastAPI: ${err.message}`);
    } finally {
      btnStartDetect.disabled = false;
      btnChangeImage.disabled = false;
    }
  }

  async function loadHistoryTable() {
    historyTableBody.innerHTML = `<tr><td colspan="6" class="text-center text-secondary py-3">Memuat data...</td></tr>`;
    try {
      const res = await fetch("/api/history?limit=10");
      const payload = await res.json();
      if (payload.status !== "ok" || !payload.data.length) {
        historyTableBody.innerHTML = `<tr><td colspan="6" class="text-center text-secondary py-3">Belum ada data riwayat atau MySQL belum terhubung.</td></tr>`;
        return;
      }
      historyTableBody.innerHTML = payload.data
        .map(
          (row) => `
            <tr>
              <td class="fw-semibold">#${row.id_deteksi}</td>
              <td>${row.waktu_deteksi}</td>
              <td><span class="badge text-bg-danger">${row.jumlah_mentah}</span></td>
              <td><span class="badge text-bg-success">${row.jumlah_matang}</span></td>
              <td><span class="badge text-bg-primary">${row.jumlah_terlalu_matang}</span></td>
              <td>${Number(row.waktu_latensi).toFixed(2)} ms</td>
            </tr>
          `
        )
        .join("");
    } catch (e) {
      historyTableBody.innerHTML = `<tr><td colspan="6" class="text-center text-danger py-3">Gagal memuat riwayat: ${e.message}</td></tr>`;
    }
  }

  dropZone.addEventListener("click", () => fileInput.click());
  dropZone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fileInput.click();
    }
  });
  dropZone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropZone.classList.add("drag-over");
  });
  dropZone.addEventListener("dragleave", () => dropZone.classList.remove("drag-over"));
  dropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropZone.classList.remove("drag-over");
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      validateAndPreviewFile(e.dataTransfer.files[0]);
    }
  });

  fileInput.addEventListener("change", (e) => {
    if (e.target.files && e.target.files.length > 0) {
      validateAndPreviewFile(e.target.files[0]);
    }
  });

  btnCloseError.addEventListener("click", clearError);
  btnChangeImage.addEventListener("click", () => {
    fileInput.value = "";
    fileInput.click();
  });
  btnStartDetect.addEventListener("click", runDetection);
  btnDetectAnother.addEventListener("click", () => {
    selectedFile = null;
    fileInput.value = "";
    clearError();
    showView(viewHome);
  });
  btnOpenHistory.addEventListener("click", loadHistoryTable);
})();