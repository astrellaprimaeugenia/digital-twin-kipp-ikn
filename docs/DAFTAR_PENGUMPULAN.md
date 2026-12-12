# Daftar pengumpulan — Final Project Kembaran Digital (KIPP IKN Digital Twin Challenge)

Status per 12/12/2026. ✅ = sudah ada, ⏳ = masih dikerjakan kelompok.

| Diminta di soal | Berkas / lokasi | Status |
|---|---|---|
| **Dataset hasil olahan** | `OLAHAN/` | |
| – point cloud terklasifikasi (ground, noise) | `KIPP_IKN_25CM_classified_ground_v2.laz` (lengkap) + `pointcloud_thin.las` (1:250) | ✅ |
| – DTM & DSM GeoTIFF | `DTM_1m_utm50s_v2.tif`, `DTM_1m_v2_AOI_utm50s.tif`, `DSM_50cm_utm50s.tif`, `DSM_noveg_50cm_utm50s.tif` | ✅ |
| – hillshade, lereng, kontur | `HILLSHADE_1m_utm50s_8bit.tif`, `SLOPE_deg_1m_utm50s.tif`, `SLOPE_kelas_VanZuidam_rgb.tif`, `KONTUR_5m_wgs84.geojson`, `KONTUR_10m_wgs84.geojson` (dipakai di web) | ✅ |
| – orthophoto diproses | `ORTHO_30cm_utm50s.jpg/.jgw/.prj` + tile web `app/data/ortho/` | ✅ |
| – footprint & bangunan LOD1 (≥ 15–20) | `BANGUNAN_FINAL_utm50s.geojson`, `digitasi ikn.gpkg` (72 gedung, 165 bagian; atribut ID, nama, jenis, tinggi) | ✅ |
| – model 3D format web | `BANGUNAN_FINAL_lod1.glb` (glTF 2.0), `BANGUNAN_FINAL_lod1.city.json` (CityJSON 1.1), `app/data/buildings_parts.geojson` (GeoJSON terekstrusi) | ✅ |
| **Repositori Git + script + cara reproduksi** | folder `kipp-ikn-digital-twin/` (`scripts/`, `app/`, `docs/`, `README.md`); https://github.com/astrellaprimaeugenia-cloud/digital-twin-kipp-ikn (perbarui dengan `UPLOAD_GITHUB.bat`) | ✅ |
| **Aplikasi web** (lokal atau URL) | `app/` — `JALANKAN_APP.bat` → http://localhost:8000; online: https://astrellaprimaeugenia-cloud.github.io/digital-twin-kipp-ikn/ | ✅ |
| **ZIP pengumpulan** | `FINPRO/BUAT_ZIP_PENGUMPULAN.bat` → `PENGUMPULAN_KIPP_IKN.zip` (folder 1–5 sesuai soal) | ✅ script |
| **Laporan** | metodologi (`docs/catatan_pengolahan.md`), diagram arsitektur (`docs/arsitektur.svg`), kualitas data (tab Data web + docs), API (README), analisis, keterbatasan, tangkapan layar (tombol 📷 di web) | ⏳ disusun kelompok |
| **Video 5–7 menit** | rekam layar: tur (tombol ▶ Tur), klik bangunan, layer, analisis, bilah waktu | ⏳ |

## Kesesuaian fitur dengan soal

- **Tahap A**: cek CRS (EPSG:32750), datum tinggi (orthometrik; uji silang Copernicus), konsistensi
  point cloud–ortho (< 2 m); filter noise; klasifikasi ground; DTM & DSM; hillshade, lereng, kontur.
- **Tahap B**: ekstraksi footprint (digitasi manual 58 + otomatis LiDAR 14); tinggi dari DSM−DTM
  (persentil-70 per bagian); 72 gedung LOD1 bertingkat; GeoJSON, glTF, CityJSON; atribut ID/nama/jenis/tinggi.
- **Tahap C** (CesiumJS): orthophoto, terrain DTM sendiri, bangunan 3D, navigasi zoom/pan/tilt/orbit,
  kontrol layer, klik objek → atribut.
- **Tahap D**: 3 sumber API dari 2 penyedia berbeda (Open-Meteo Forecast & Air Quality, USGS Earthquake),
  > 3 parameter (suhu, kelembapan, hujan, angin, PM2.5, PM10, CO, NO₂, O₃, US AQI, magnitudo & kedalaman gempa),
  pembaruan otomatis 15 menit, tampil di adegan 3D (label cuaca + PM2.5/AQI + gempa terdekat, panah angin,
  titik episentrum gempa; genangan dan status lereng memakai prakiraan hujan).
- **Analisis** (tab Analisis): genangan bathtub, bangunan di lereng × hujan, analisis gempa terhadap KIPP
  (PGA Donovan 1973, MMI Wald dkk. 1999, periode getar Ta = 0,1N SNI 1726:2019, cincin jarak 3D),
  bayangan matahari, profil elevasi.

## Keterbatasan (untuk bab laporan)

- Point cloud di web ditipiskan 1:250 agar ringan; terrain web ±5 m (produk tetap 1 m).
- Footprint otomatis dan pemecahan tingkat bangunan, cincin lereng 10–30 m, matriks lereng × hujan,
  dan genangan bathtub adalah metode usulan penyusun (skrining, bukan kajian teknis).
- Analisis gempa memakai rumus atenuasi empiris umum (Donovan 1973) tanpa efek tanah setempat dan
  magnitudo USGS apa adanya; hanya perkiraan kasar, bukan kajian bahaya gempa (PSHA).
- Nama bangunan generik ("Bangunan 0xx"); jenis dari aturan tinggi/luas, bukan fungsi sebenarnya.
- "Cakupan titik" adalah proksi (persentase sel 0,5 m terisi), bukan kerapatan titik per m².
