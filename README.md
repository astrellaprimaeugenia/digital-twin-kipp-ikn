# Digital Twin KIPP IKN

Prototipe Digital Twin Kawasan Inti Pusat Pemerintahan (KIPP) Ibu Kota Nusantara
berbasis point cloud LiDAR dan orthophoto. Tugas Final Project mata kuliah Kembaran Digital.

## Struktur repositori

```
app/        Aplikasi web CesiumJS (index.html, app.js, terrain.js, environment.js, config.js)
app/data/   Data hasil olahan yang dibaca aplikasi (DTM, ortho tiles, bangunan, kontur, overlay)
scripts/    Script Python pengolahan (LOD1, layer terrain, utilitas proyeksi)
docs/       Catatan metodologi dan parameter pengolahan
```

## Alur pengolahan (ringkas)

Detail parameter dan angka hasil: `docs/catatan_pengolahan.md`.

1. **Global Mapper Pro 25.1** — buka `KIPP IKN_CROP_AOI_RESAMPLE 25CM.laz`, cek CRS (EPSG:32750),
   *Lidar Analysis > Automatic Point Cloud Analysis*: klasifikasi Noise + Ground (Grid MCC),
   setelah kelas vegetasi bawaan (4, 5) diubah ke Unclassified; ekspor LAZ terklasifikasi.
2. Global Mapper — *Terrain Analysis > Create Elevation Grid*: DTM 1 m (ground, TIN), DSM 0,5 m
   (tanpa noise, binning maks), DSM non-vegetasi 0,5 m (kelas 0, 1, 2, 6 — dibuat SEBELUM kelas
   vegetasi 4/5 diubah); ekspor GeoTIFF float32. Ortho → JPG 0,3 m.
3. `python scripts/web_layers.py DTM_1m_utm50s_v2.tif ORTHO_30cm_utm50s.jpg aoi_crop.shp app/data --ortho-x0 466169.720045 --ortho-y0 9894207.982837 --dsm DSM_50cm_utm50s.tif`
   — DTM WGS84 untuk terrain, batas AOI, kontur 5 m, tile orthophoto XYZ.
4. `python scripts/terrain_layers.py work/dtm_aoi_cov_utm.tif app/data --bounds 116.69593 -0.98809 116.72246 -0.95712`
   — hillshade & slope (kelas Van Zuidam) + statistik.
5. `python scripts/make_ndsm.py DTM_1m_utm50s_v2.tif DSM_noveg_50cm_utm50s.tif ORTHO_30cm_utm50s.jpg aoi_crop.shp work --ortho-x0 466169.720045 --ortho-y0 9894207.982837` (nDSM + ExG), lalu
   `python scripts/detect_buildings.py work/ndsm.npy data/footprints_utm_kandidat.geojson --x0 466169.7310446374 --y0 9894206.753876807 --exg work/exg.npy --exg-max 0.08 --r-max 2 --s-min 0.6 --a-min 200`
   — kandidat footprint; 60 dipilih manual lalu di-QA menjadi 58 → `data/footprints_utm_terpilih.geojson`.
6. `python scripts/build_lod1.py data/footprints_utm_terpilih.geojson DTM_1m_utm50s_v2.tif DSM_noveg_50cm_utm50s.tif app/data/buildings_lod1.geojson`
   — model bangunan LOD1 + atribut.
7. `python scripts/export_3d.py data/footprints_utm_terpilih.geojson app/data/buildings_lod1.geojson app/data/model3d`
   — model 3D LOD1 dalam CityJSON 1.1 dan glTF 2.0 (.glb).
8. `python scripts/export_dataset.py work/dtm_aoi_cov_utm.tif <folder>` — GeoTIFF DTM AOI, hillshade, slope.

Lanjutan Tahap B (bangunan final, 11–12/12/2026):

9. Digitasi manual di QGIS di atas orthophoto (berkas `digitasi_ikn.gpkg`), dibaca tanpa GDAL:
   `python scripts/baca_gpkg.py digitasi_ikn.gpkg work/manual/digitasi_user.geojson`
10. Tingkat bangunan (podium/menara) di dalam tapak manual, tapak manual dipakai apa adanya:
   `python scripts/digitasi_bertingkat.py work/manual/footprint_manual.geojson DSM_noveg_50cm_utm50s.tif work/dtm_aoi_utm.tif work/manual --keep-base --prefix MANUAL`
11. Gedung yang tidak didigitasi manual: kandidat nDSM + ROI visual (`scripts/tambah_gedung.py`), lalu
   `digitasi_bertingkat.py` tanpa `--keep-base`; hanya 14 gedung yang rapi dipakai (lihat docs).
   Hasil gabungan: `OLAHAN/BANGUNAN_FINAL_utm50s.geojson` (72 gedung, 165 bagian) dan
   `app/data/buildings_parts.geojson`; model 3D: `python scripts/export_3d.py ...` + CityJSON Building/BuildingPart.
12. Kualitas data (area tanpa titik, cakupan per 10 m, statistik DSM/nDSM):
   `python scripts/data_quality.py DSM_50cm_utm50s.tif work/dtm_aoi_utm.tif aoi_crop.shp app/data/kualitas`
13. Point cloud untuk web: di QGIS jalankan `thin_pointcloud.py` (pdal:thinbydecimate, 1 dari 250 titik), lalu
   `python scripts/pointcloud_web.py OLAHAN/pointcloud_thin.las app/data/pointcloud --aoi app/data/aoi.geojson`
14. Kontur web 10 m = kontur 5 m yang elevasinya kelipatan 10 (`app/data/contours_10m.geojson`);
   terrain web = DTM diresample ±5 m (`app/data/dtm_wgs84_5m.tif`) agar ringan.

Catatan: kandidat footprint di `data/` dibuat dari nDSM berbasis DTM v1 (lihat docs).

Kebutuhan Python: `numpy`, `scipy`, `scikit-image`, `tifffile`, `pillow`, `matplotlib` (tanpa GDAL).

### Alternatif Tahap B di QGIS

`scripts/qgis_tahap_b.py` menjalankan langkah 5–6 (nDSM, ExG, kandidat footprint, tinggi LOD1)
di Python Console QGIS (hanya numpy + GDAL bawaan QGIS):

```
exec(open(r"D:\Semester 5\KEMBARAN DIGITAL\FINPRO\QGIS_TAHAP_B\qgis_tahap_b.py", encoding="utf-8").read())
```

Hasil uji (QGIS 3.44.9): 234 kandidat footprint (versi skimage: 246 — beda kecil karena
poligonisasi GDAL vs penelusuran kontur), dan tinggi 58 bangunan final identik
(min/median/maks 6,1 / 14,2 / 49,5 m).

## Menjalankan aplikasi

Aplikasi harus dibuka lewat server HTTP lokal (bukan klik dua kali file HTML):

```
cd app
python -m http.server 8000
```

Lalu buka <http://localhost:8000> di browser (Chrome/Edge).
Di Windows: klik dua kali `JALANKAN_APP.bat` (memakai Python Anaconda/QGIS), atau lewat *Anaconda Prompt*:
`cd /d "...\kipp-ikn-digital-twin\app"` lalu `python -m http.server 8000`. Internet diperlukan untuk library
CesiumJS (CDN), peta dasar (Esri/OSM/CARTO), dan API lingkungan.

Fitur web (CesiumJS 1.123): orthophoto, terrain dari DTM sendiri, bangunan LOD1 bertingkat (klik = atribut),
point cloud terklasifikasi (warna kelas/RGB/elevasi), kontur 10 m, hillshade, kelas lereng, navigasi
zoom/pan/tilt/orbit + tur, panel Bangunan (warna, filter, statistik, histogram, pencarian), panel Analisis
(genangan bathtub, bangunan di lereng × hujan, analisis gempa USGS → PGA Donovan 1973 & MMI Wald dkk. 1999 di KIPP + periode getar bangunan SNI 1726:2019, bayangan matahari, profil elevasi), panel Data (kualitas
point cloud, klasifikasi, model elevasi, validasi, rujukan), data lingkungan live + bilah waktu 72 jam.

### Versi online (GitHub Pages)

1. Klik dua kali `UPLOAD_GITHUB.bat` (perlu Git; buat repo kosong dulu di github.com/new).
2. Di GitHub: *Settings > Pages > Deploy from a branch > main / (root) > Save*.
3. Buka `https://NAMAKAMU.github.io/digital-twin-kipp-ikn/` — `index.html` di akar repo
   mengarahkan ke `app/`. Semua data statis, API dipanggil langsung dari browser.

## Sumber data dinamis (REST API)

| Sumber | Endpoint | Parameter |
|---|---|---|
| Open-Meteo Forecast API | `api.open-meteo.com/v1/forecast` | suhu, suhu terasa, kelembapan, curah hujan, kode cuaca WMO, tutupan awan, kecepatan/arah/hembusan angin; per jam 24 jam lalu – 48 jam ke depan |
| Open-Meteo Air Quality API | `air-quality-api.open-meteo.com/v1/air-quality` | US AQI, PM2.5, PM10, CO, NO₂, O₃ |
| USGS Earthquake Catalog (FDSN) | `earthquake.usgs.gov/fdsnws/event/1/query` | gempa M ≥ 3 dalam radius 800 km, 30 hari: magnitudo, kedalaman, lokasi, waktu |

Ketiganya tanpa API key. Data diperbarui otomatis tiap 15 menit (`config.js > api.refreshMinutes`), sesuai interval data
"current" Open-Meteo (15 menit). Tanpa API key; batas pemakaian gratis Open-Meteo jauh di atas
kebutuhan (±192 permintaan/hari untuk 2 endpoint). Di adegan 3D: label cuaca, PM2.5/AQI, gempa terdekat + panah angin di pusat
AOI, serta titik episentrum gempa (ukuran = magnitudo, warna = kedalaman); prakiraan hujan dipakai skenario genangan, status lereng × hujan, dan tombol peringatan.

## Referensi tinggi

Data LiDAR memakai tinggi orthometrik (MSL), sedangkan Cesium memakai tinggi elipsoid WGS84.
Aplikasi menambahkan undulasi geoid EGM2008 N = 53,14 m (GeographicLib GeoidEval) pada terrain
dan bangunan (`config.js > heightOffset`).
