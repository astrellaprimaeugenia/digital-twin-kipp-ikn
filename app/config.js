// Konfigurasi aplikasi Digital Twin KIPP IKN — ubah nilai di sini tanpa menyentuh logika aplikasi.
window.DT_CONFIG = {
  center: { lon: 116.7092, lat: -0.9726 },                                   // pusat AOI (WGS84)
  bounds: { west: 116.69593, south: -0.98809, east: 116.72246, north: -0.95712 },

  data: {
    orthoTiles: "data/ortho/{z}/{x}/{y}.webp", orthoMaxZoom: 19,             // tile XYZ orthophoto
    dtm: "data/dtm_wgs84_5m.tif",            // DTM untuk web (±5 m, ringan); produk Tahap A tetap DTM 1 m
    buildingParts: "data/buildings_parts.geojson",   // bangunan LOD1 bertingkat (digitasi manual + otomatis)
    buildingsGlb: "data/model3d/bangunan_lod1.glb", buildingsGlbOrigin: "data/model3d/bangunan_lod1_origin.json",
    contours: "data/contours_10m.geojson", aoi: "data/aoi.geojson",
    hillshade: "data/hillshade.png", slope: "data/slope.png",
    gap: "data/kualitas/area_tanpa_data.png", coverage: "data/kualitas/cakupan_titik.png",
    quality: "data/kualitas/kualitas_data.json",
    pointcloud: "data/pointcloud/pointcloud.bin", pointcloudMeta: "data/pointcloud/pointcloud.json"   // scripts/pointcloud_web.py
  },

  // Tinggi data = orthometrik (MSL). Cesium memakai tinggi elipsoid: h = H + N.
  heightOffset: 53.14,      // N EGM2008 di pusat AOI (GeographicLib GeoidEval)
  floorHeight: 4,           // asumsi tinggi per lantai (m) untuk perkiraan jumlah lantai

  // Titik permintaan data cuaca (pusat AOI) — indikator 3D & panah angin ditampilkan di sini
  stations: [{ nama: "Pusat KIPP", lon: 116.7092, lat: -0.9726 }],

  // Gempa dari USGS Earthquake Catalog: radius dari pusat AOI, rentang hari, magnitudo minimum
  quakes: { radiusKm: 800, days: 30, minMag: 3 },

  api: {
    refreshMinutes: 15      // Open-Meteo memperbarui data "current" tiap 15 menit
  },

  // Metadata untuk tab Data (dari laporan pengolahan Tahap A & B)
  dataInfo: {
    points: 364687326, format: "LAS 1.2, point format 3", density: 88.28, spacing: 0.106, zrange: "−27,39 … 185,82 m",
    classes: [["0 Belum diklasifikasi (non-ground)", 88.74, "#64748b"], ["1 Unclassified (eks-vegetasi)", 2.40, "#94a3b8"],
              ["2 Ground", 8.86, "#b45309"], ["7 + 18 Noise", 0.0017, "#ef4444"]],
    validation: [["Ortho – LiDAR – AOI", "pojok berimpit, selisih < 2 m"],
                 ["Datum tinggi (12 titik vs Copernicus DEM)", "selisih median +7,4 m → orthometrik"],
                 ["Undulasi geoid EGM2008", "53,14 m"],
                 ["Tinggi P70 vs P50 / P90 (58 gedung Tahap B)", "median |Δ| 1,36 / 1,18 m"],
                 ["Kemiringan rata-rata AOI", "9,6°"]],
    refs: ["Horn (1981) — hillshade & kemiringan lereng", "Van Zuidam (1985) — kelas kemiringan lereng",
           "Biljecki, Ledoux & Stoter (2016) — tingkat detail (LOD) model kota 3D",
           "Peters dkk. (2022) 3D BAG — tinggi atap persentil-70", "Douglas & Peucker (1973) — penyederhanaan garis",
           "Woebbecke dkk. (1995) — indeks Excess Green (ExG)", "U.S. EPA AirNow — kategori US AQI", "USGS Earthquake Catalog (FDSN Event Web Service) — data gempa; jarak dengan rumus haversine",
           "Donovan (1973) — percepatan tanah maksimum (PGA) dari magnitudo & jarak hiposenter",
           "Wald, Quitoriano, Heaton & Kanamori (1999), Earthquake Spectra 15(3) — konversi PGA ke intensitas MMI",
           "SNI 1726:2019 — periode fundamental pendekatan Ta = 0,1N",
           "BMKG — kategori curah hujan harian", "Chow, Maidment & Mays (1988) — metode rasional, koefisien limpasan C",
           "Usulan penyusun: pemecahan tingkat bangunan, cincin lereng 10–30 m, matriks lereng × hujan, genangan bathtub"]
  }
};
