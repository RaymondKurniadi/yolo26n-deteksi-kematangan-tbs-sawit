-- ============================================================================
-- Skema Basis Data Sistem Deteksi Kematangan TBS Kelapa Sawit (Bab 3.5.2)
-- ============================================================================
CREATE DATABASE IF NOT EXISTS db_tbs_sawit
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE db_tbs_sawit;

CREATE TABLE IF NOT EXISTS tb_riwayat_deteksi (
    id_deteksi INT AUTO_INCREMENT PRIMARY KEY,
    waktu_deteksi TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    nama_file_citra VARCHAR(255) NOT NULL,
    jumlah_mentah INT NOT NULL DEFAULT 0,
    jumlah_matang INT NOT NULL DEFAULT 0,
    jumlah_terlalu_matang INT NOT NULL DEFAULT 0,
    waktu_latensi DECIMAL(10, 2) NOT NULL COMMENT 'Waktu komputasi inferensi model dalam milidetik (ms)'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Kueri verifikasi untuk tangkapan layar Gambar 4.12:
-- SELECT * FROM tb_riwayat_deteksi ORDER BY id_deteksi DESC LIMIT 10;