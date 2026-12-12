# Catatan Tahap A — Spatial Data Preparation (Global Mapper Pro v25.1)

## A.1 Pemeriksaan data awal (06/12/2026)

### Point cloud: KIPP IKN_CROP_AOI_RESAMPLE 25CM.laz
- Ukuran file: 4,55 GB; LAS 1.2, Point Data Format 3 (XYZ + GPS time + RGB)
- Jumlah titik: 364.687.326; kerapatan 88,28 titik/m²; spasi titik rata-rata 0,106 m
- CRS horizontal: WGS 84 / UTM zona 50S (EPSG:32750), satuan meter
- Referensi tinggi: TIDAK tercantum di header (tidak ada GeoKey vertikal) -> perlu dicek/diasumsikan
- Rentang Z: -27,39 m s.d. 185,82 m (nilai negatif kemungkinan noise)
- Batas: X 466169,731–469120,957; Y 9890784,780–9894206,754 (bbox 10,10 km²)
- Multi-return (Return No. 1–5), scan angle -38° s.d. +38° -> data LiDAR (bukan fotogrametri)
- Klasifikasi awal: 0 Created/never classified 91,67%; 4 Medium Vegetation 2,09%; 5 High Vegetation 6,24%
  -> belum ada kelas Ground (2), Building (6), maupun Noise (7): klasifikasi harus dilakukan
- Tanggal akuisisi (FLIGHT_DATE): 21/11/2026; dibuat dengan Global Mapper

### Orthophoto: ORTHO KIPP IKN_CROP_INC BGN.ecw (+ .eww, .prj)
- CRS: WGS 84 / UTM zona 50S
- Resolusi piksel: 0,051 m
- Pojok kiri atas: 466169,746 E; 9894207,957 N

### AOI: aoi_crop.shp
- CRS: WGS 84 / UTM zona 50S; poligon tunggal, luas 5,72 km², keliling 12,708 km
- Bbox: 466169,72–469120,97 E; 9890784,75–9894207,98 N

### Konsistensi
- Ketiga data memakai CRS horizontal yang sama (EPSG:32750)
- Pojok kiri atas point cloud, ortho, dan AOI berimpit (selisih < 2 m)

## A.2 Klasifikasi otomatis (Lidar Analysis > Automatic Point Cloud Analysis)
Input: 25CM.laz (seluruh titik). Resolusi bersama: 3,5 point spacings (default).
- Ground — metode Grid MCC (Multiscale Curvature Classification); bin size 3 m;
  max deviation 0,3 m; max height delta 50 m; max terrain slope 7,5°;
  max building width 150 m (diubah dari default 100 m karena gedung pemerintahan KIPP besar);
  max curvature 1; reset existing points = ya
- Building — metode Max Likelihood (default); reset existing = ya
- Noise — metode Grid; min standard deviations 3; local area base bin 128 m;
  identify noise from already-classified points = ya; tidak di-withheld

### Catatan proses (06/12/2026)
- Percobaan pertama: klasifikasi Building (Max Likelihood) dijalankan bersamaan dengan Ground & Noise
  pada seluruh 364,7 juta titik. Tahap Building berjalan sangat lambat (±14 tile/jam, >500 tile;
  estimasi >20 jam) sehingga dibatalkan; Global Mapper berhenti merespons dan ditutup paksa.
- Percobaan kedua (10:15 WIB): hanya Ground (parameter sama, max building width 150 m) + Noise.
  Hasil disimpan sebagai LAZ terklasifikasi di folder OLAHAN sebelum langkah berikutnya.
- Footprint bangunan diturunkan dengan cara terpisah (lihat A.3/B.1), tidak dari klasifikasi
  Building di seluruh area.

## A.2b Hasil klasifikasi (percobaan kedua, selesai 10:27 WIB, ±12 menit)
| Kelas | Jumlah titik | % | Z min (m) | Z maks (m) |
|---|---|---|---|---|
| 0 Created, never classified | 306.444.260 | 84,03 | 1,41 | 155,19 |
| 2 Ground | 27.858.967 | 7,64 | 0,92 | 70,15 |
| 4 Medium Vegetation (bawaan data) | 7.619.842 | 2,09 | 5,89 | 49,56 |
| 5 High Vegetation (bawaan data) | 22.758.197 | 6,24 | -0,68 | 83,04 |
| 7 Low Point (Noise) | 2 | 0,00 | -27,39 | -27,16 |
| 18 High Point (Noise) | 6.058 | 0,00 | 38,26 | 185,82 |
Catatan: kelas vegetasi bawaan tidak di-reset oleh klasifikasi ground. Rentang Z ground 0,9–70 m
mengindikasikan tinggi orthometrik (terhadap geoid/MSL), bukan tinggi elipsoid -> perlu offset
undulasi geoid untuk Cesium (yang memakai tinggi elipsoid WGS84).

## A.1b Referensi tinggi
- Header LAZ tidak menyimpan datum vertikal.
- Undulasi geoid di pusat AOI (-0,9726; 116,7092) menurut GeographicLib GeoidEval v2.5.2:
  EGM2008 N = 53,14 m; EGM96 N = 53,46 m; EGM84 N = 52,74 m.
- Elevasi ground data 0,9–70 m. Jika data adalah tinggi elipsoid, tinggi orthometriknya
  menjadi -52 s.d. +17 m — tidak masuk akal untuk kawasan perbukitan KIPP. Kesimpulan:
  elevasi data adalah tinggi orthometrik (terhadap geoid/MSL; model geoid pastinya tidak
  terdokumentasi, kemungkinan EGM2008 atau geoid lokal InaGeoid).
- Untuk Cesium (tinggi elipsoid WGS84): h = H + N, dengan N = 53,14 m (konstan untuk AOI ±3 km).
- Uji silang independen: 12 titik tanah terbuka (nDSM < 1 m dalam radius 10 m) dibandingkan
  dengan Open-Meteo Elevation API (Copernicus DEM 90 m, tinggi terhadap EGM2008).
  Selisih Copernicus − DTM: rerata +10,8 m, median +7,4 m (rentang +4,7 s.d. +28,9 m).
  Bila data LiDAR bertinggi elipsoid, selisihnya akan sekitar −53 m; jadi hasil ini konsisten
  dengan tinggi orthometrik. Selisih positif wajar karena Copernicus DEM adalah model permukaan
  (ikut tajuk/objek), beresolusi 90 m, dan direkam sebelum pematangan lahan KIPP.

## A.1c Konsistensi point cloud – orthophoto
- Ketiga data ber-CRS sama (EPSG:32750); pojok kiri atas berimpit (< 2 m).
- Uji visual: footprint bangunan hasil LiDAR (nDSM) ditumpang-susun pada orthophoto 0,6 m —
  tepi atap dan bangunan berhimpit tanpa pergeseran sistematis yang terlihat
  (docs/gambar/konsistensi_lidar_ortho.jpg).

## A.2c Perbaikan klasifikasi ground (v2, 06/12/2026 12:05–12:32 WIB)
Masalah: titik berkelas vegetasi bawaan data (kelas 4 dan 5, 30.378.039 titik) tidak ikut
diproses oleh klasifikasi ground, sehingga di hutan lebat (±12% AOI) tidak ada titik ground
dan DTM v1 di sana hanya interpolasi TIN (bidang datar).
Perbaikan: Lidar Analysis > Switch Lidar Class: kelas 4 & 5 -> 1 Unclassified, lalu klasifikasi
Noise + Ground diulang dengan parameter yang sama.
| Kelas | Jumlah titik | % | Z min (m) | Z maks (m) |
|---|---|---|---|---|
| 0 Created, never classified | 323.617.310 | 88,74 | 0,87 | 155,19 |
| 1 Unclassified | 8.738.001 | 2,40 | -0,27 | 59,30 |
| 2 Ground | 32.325.955 | 8,86 | -0,68 | 70,15 |
| 7 Low Point (Noise) | 2 | 0,00 | -27,39 | -27,16 |
| 18 High Point (Noise) | 6.058 | 0,00 | 38,26 | 185,82 |
Titik ground bertambah 4,47 juta (+16%). Disimpan: OLAHAN/KIPP_IKN_25CM_classified_ground_v2.laz,
DTM baru: OLAHAN/DTM_1m_utm50s_v2.tif (metode sama: TIN, 1 m).
Perbandingan DTM v2 − v1 di dalam AOI: 87,5% piksel berubah < 1 m (identik di area terbuka);
12,5% berubah > 1 m dan 9,7% > 3 m, terkumpul di blok hutan selatan-tengah, dengan beda
hingga -18 m (persentil 1%) — bidang interpolasi v1 terlalu tinggi di atas lembah yang tertutup
hutan. Uji konsistensi: hanya 0,09% piksel DTM v2 yang lebih tinggi dari DSM + 1 m.
Semua produk turunan (terrain web, kontur, hillshade, slope, LOD1) dibuat ulang dari DTM v2.

## A.3 Grid DTM/DSM (Terrain Analysis > Create Elevation Grid from 3D Vector/Lidar Data)
| Produk | Kelas titik | Metode | Resolusi | Berkas |
|---|---|---|---|---|
| DTM | 2 Ground | Triangulation (TIN) | 1 m | OLAHAN/DTM_1m_utm50s.tif |
| DSM | semua kecuali 7 & 18 (noise) | Binning maksimum (DSM) | 0,5 m | OLAHAN/DSM_50cm_utm50s.tif |
| DSM non-vegetasi | 0, 1, 2, 6 | Binning maksimum (DSM) | 0,5 m | OLAHAN/DSM_noveg_50cm_utm50s.tif |
Semua GeoTIFF float32, UTM 50S, tinggi orthometrik (m), nodata -32767, tanpa overview.
Rentang DTM 1,01–70,13 m (rerata 27,0 m di dalam AOI); DSM -0,62–155,19 m.

Kualitas: sekitar 0,70 km² (12,3% AOI) tidak memiliki titik ground/non-vegetasi dalam radius 5 m
(terutama hutan lebat di bagian selatan-tengah AOI; titiknya berkelas vegetasi bawaan data).
Di area ini DTM hanya hasil interpolasi TIN (segitiga besar, permukaan datar), sehingga slope,
kontur, dan hillshade di sana tidak representatif -> dicatat sebagai keterbatasan.

## A.3b Dataset Tahap A yang diserahkan (folder OLAHAN)
- KIPP_IKN_25CM_classified_ground_v2.laz — point cloud terklasifikasi (ground/noise)
- DTM_1m_utm50s_v2.tif (mentah, TIN mengisi convex hull) dan DTM_1m_v2_AOI_utm50s.tif
  (dipotong ke AOI dan cakupan LiDAR; dipakai untuk analisis)
- DSM_50cm_utm50s.tif, DSM_noveg_50cm_utm50s.tif
- HILLSHADE_1m_utm50s.tif, SLOPE_deg_1m_utm50s.tif (GeoTIFF DEFLATE, nodata -9999),
  KONTUR_5m_wgs84.geojson (atribut elevasi, indeks)
- ORTHO_30cm_utm50s.jpg (+ .jgw, .prj)

## A.4 Layer analisis (scripts/terrain_layers.py, scripts/web_layers.py)
- Hillshade: Horn (1981), azimut 315°, altitude 45°.
- Slope: Horn (1981); kelas Van Zuidam (1985). Luas per kelas (ha) dari DTM v2 1 m dalam AOI:
  0–2% 35,61 | 2–7% 127,94 | 7–15% 135,15 | 15–30% 167,01 | 30–70% 96,11 | >70% 2,27.
  Slope rerata 9,6°. Elevasi DTM dalam AOI -0,6–70,1 m (rerata 26,3 m).
- Kontur: interval 5 m (indeks 25 m), 750 garis, level 0–70 m, dari DTM v2 dalam AOI.
- Orthophoto: ekspor JPG 0,30 m dari Global Mapper, dipotong menjadi tile XYZ Web Mercator
  (WebP) zoom 14–19, 1.568 tile (±35 MB).

## B. Rekonstruksi bangunan 3D (LOD1)
- Footprint: scripts/detect_buildings.py pada nDSM = DSM_noveg − DTM (0,5 m) + indeks Excess
  Green orthophoto untuk membuang vegetasi; parameter: h_min 3 m, kekasaran median ≤ 2,0 m,
  solidity ≥ 0,6, luas ≥ 200 m², median nDSM ≥ 5 m, Douglas-Peucker toleransi 1 m.
  Dari 256 kandidat, 60 footprint dipilih manual setelah ditumpang-susun di atas orthophoto
  (kandidat berupa tajuk pohon/timbunan tanah dibuang). QA visual lanjutan terhadap ke-60
  footprint (lembar kontak per bangunan di atas ortho): 2 dibuang (tajuk pohon; jalan layang)
  dan 1 dipotong (bagian jembatan di sebelah gedung ikut terdeteksi karena jembatan juga
  menjulang di atas DTM/air) -> 58 bangunan.
- Tinggi: scripts/build_lod1.py — z_dasar = median DTM v2, z_atap = persentil-70 DSM_noveg,
  tinggi = z_atap − z_dasar. Hasil: 58 bangunan, tinggi 6,1–49,5 m (median 14,2 m); beda
  terhadap DTM v1 maksimal 0,2 m (bangunan berada di area terbuka yang tidak terdampak perbaikan).
- Catatan reproduksi: kandidat footprint (data/footprints_utm_kandidat.geojson, 256 fitur) dibuat
  dari nDSM berbasis DTM v1; dengan DTM v2 detektor menghasilkan 246 kandidat. Seleksi 60 fitur
  (data/seleksi_manual.txt) mengacu ke berkas kandidat v1; footprint terpilih kemudian disunting
  manual seperti dijelaskan di atas (lihat atribut "catatan" pada BGN-011).
- Format model 3D (scripts/export_3d.py):
  * app/data/model3d/bangunan_lod1.city.json — CityJSON 1.1 (Ledoux dkk., 2019), 58 CityObject
    "Building", geometri Solid LOD1, UTM 50S, tinggi orthometrik; atribut id, nama, jenis, tinggi.
  * app/data/model3d/bangunan_lod1.glb — glTF 2.0 biner, 58 node (nama = ID, atribut di extras),
    koordinat ENU lokal terhadap titik asal (116,7019938; -0,9693996; h elipsoid 68,23 m),
    dimuat aplikasi Cesium sebagai layer "Bangunan LOD1 (model glTF)".
  * app/data/buildings_lod1.geojson — footprint + atribut (WGS84), diekstrusi Cesium; layer
    yang dipakai untuk klik atribut.
  Validasi geometri: 58/58 solid tertutup dengan orientasi konsisten (tiap sisi dipakai tepat dua
  kali berlawanan arah), volume bertanda positif (normal ke luar), dan volume solid = luas × tinggi
  dengan selisih ≤ 0,17% (CityJSON dan GLB) -> triangulasi atap/alas lengkap.
- Evaluasi tinggi (docs/evaluasi_tinggi_bangunan.json): cakupan titik atap 100% untuk semua
  footprint. Uji sensitivitas terhadap metode dipakai (atap P70 DSM_noveg − alas median DTM):
  | Alternatif | Rerata beda | Median |beda| | Maks |beda| |
  |---|---|---|---|
  | atap P50 | −3,65 m | 1,36 m | 39,11 m |
  | atap P90 | +1,70 m | 1,18 m | 8,60 m |
  | atap maksimum | +6,93 m | 2,93 m | 69,67 m |
  | alas P10 DTM | +1,47 m | 0,76 m | 7,30 m |
  | DSM termasuk vegetasi | −0,01 m | 0,00 m | 0,65 m |
  Untuk bangunan tunggal, pilihan persentil hanya menggeser tinggi ±1–1,5 m (median). Beda besar
  muncul pada kompleks bertingkat ganda (mis. BGN-015: P50 8,2 m vs P70 47,3 m — menara dan podium
  tergabung dalam satu footprint) dan pada lonjakan titik (BGN-004: maks 102 m, kemungkinan crane/
  noise) -> alasan memakai persentil, bukan nilai maksimum. 14 bangunan berdiri di lahan dengan
  variasi elevasi alas > 5 m (P90−P10 DTM), sehingga satu nilai z_dasar adalah penyederhanaan LOD1.
- Keterbatasan: beberapa kompleks gedung yang saling berdempet tergabung menjadi satu footprint;
  fungsi bangunan tidak diketahui dari LiDAR sehingga atribut "jenis" berbasis ukuran/tinggi
  (aturan usulan sendiri: tinggi ≥ 40 m -> gedung tinggi; luas ≥ 3000 m² -> gedung/kompleks besar;
  luas ≥ 600 m² -> gedung menengah; selain itu bangunan rendah). LOD1 memberi satu tinggi per
  footprint; kompleks dengan menara + podium akan lebih tepat dimodelkan sebagai beberapa bagian
  bangunan (LOD1.3 menurut Biljecki dkk., 2016).

## B.5 Bangunan final (11–12/12/2026)
- Footprint: 58 poligon digitasi manual di QGIS (GeoPackage `digitasi_ikn.gpkg`, geometri kosong
  diabaikan) + 14 gedung otomatis yang rapi dari nDSM (dipilih visual; tidak tumpang tindih dengan
  digitasi manual). Bagian yang berupa jalan/jembatan dibuang (BGN-075-1..4, BGN-071-1).
- Tingkat bangunan (usulan penyusun): puncak histogram nDSM di dalam tapak (bin 0,5 m, beda antar
  tingkat ≥ 4 m, luas ≥ 120 m²); bagian tingkat-k = piksel tingkat ≥ k; bentuk diluruskan dengan
  persegi panjang minimum (bila mengisi ≥ 85%) atau Douglas–Peucker 1,5 m. Untuk digitasi manual,
  poligon manual dipakai apa adanya sebagai bagian dasar.
- Tinggi tiap bagian = persentil-70 nDSM pada piksel tingkat itu (definisi sama dengan Tahap B).
- Hasil: 72 gedung, 165 bagian; CityJSON 1.1 (Building + BuildingPart) dan glTF 2.0.

## C/D Ringkasan web & kualitas data
- Area tanpa titik LiDAR (blok 2 m tanpa sel DSM terisi): 7,2 ha (1,26% AOI 571,9 ha).
- DSM dalam AOI −0,6 … 155,2 m; nDSM 0 … 102,5 m.
- Terrain web: DTM diresample ±5 m; kontur web 10 m; point cloud web ditipiskan 1:250.
- API: Open-Meteo Forecast & Air Quality, diperbarui otomatis tiap 15 menit.
