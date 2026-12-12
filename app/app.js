// Digital Twin KIPP IKN — aplikasi utama (CesiumJS)
(async function () {
  const cfg = window.DT_CONFIG;
  const $ = (id) => document.getElementById(id);
  const fmt = (v, d = 0) => Number(v).toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });
  const status = (t) => ($("status").textContent = t);
  const C = (css) => Cesium.Color.fromCssColorString(css);

  // ---------- Jam WITA ----------
  const tick = () => ($("clock").textContent = new Date().toLocaleTimeString("id-ID",
    { timeZone: "Asia/Makassar", hour: "2-digit", minute: "2-digit", second: "2-digit" }));
  tick(); setInterval(tick, 1000);

  // ---------- Viewer ----------
  Cesium.Ion.defaultAccessToken = undefined;
  const BASEMAPS = {
    satelit: () => new Cesium.UrlTemplateImageryProvider({ maximumLevel: 19, credit: "Esri, Maxar, Earthstar Geographics",
      url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}" }),
    osm: () => new Cesium.OpenStreetMapImageryProvider({ url: "https://tile.openstreetmap.org/" }),
    gelap: () => new Cesium.UrlTemplateImageryProvider({ maximumLevel: 19, subdomains: "abcd", credit: "© OpenStreetMap © CARTO",
      url: "https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png" })
  };
  const viewer = new Cesium.Viewer("cesiumContainer", {
    baseLayer: new Cesium.ImageryLayer(BASEMAPS.satelit()), baseLayerPicker: false, geocoder: false, timeline: false,
    animation: false, sceneModePicker: false, navigationHelpButton: false, homeButton: false, fullscreenButton: false,
    infoBox: false, selectionIndicator: true, terrainProvider: new Cesium.EllipsoidTerrainProvider(),
    contextOptions: { webgl: { preserveDrawingBuffer: true } },
    requestRenderMode: true, maximumRenderTimeChange: Infinity      // gambar ulang hanya saat ada perubahan
  });
  const scene = viewer.scene, cam = viewer.camera;
  scene.globe.depthTestAgainstTerrain = true;
  scene.globe.baseColor = C("#0b1220");
  viewer.resolutionScale = Math.min(window.devicePixelRatio, 1);
  // pengaturan ringan agar lancar di laptop biasa
  scene.globe.maximumScreenSpaceError = 3; scene.globe.tileCacheSize = 200; scene.globe.preloadSiblings = false;
  scene.globe.showGroundAtmosphere = false; scene.fog.enabled = false; scene.highDynamicRange = false;
  ["input", "change", "click"].forEach((e) => document.addEventListener(e, () => scene.requestRender(), true));
  let baseLayer = viewer.imageryLayers.get(0);
  const ellipsoid = new Cesium.EllipsoidTerrainProvider();

  // ---------- Terrain dari DTM LiDAR ----------
  let dtm = null, dtmProvider = null;
  try {
    status("memuat DTM…");
    const res = await loadDtmTerrain(cfg.data.dtm, { heightOffset: cfg.heightOffset });
    dtm = res.raster; dtmProvider = res.provider; viewer.terrainProvider = dtmProvider;
  } catch (e) { console.error("DTM gagal dimuat", e); }
  const heightAt = (lon, lat) => (dtmProvider ? dtmProvider.sample(lon, lat) : 0);
  const elevAt = (lon, lat) => heightAt(lon, lat) - cfg.heightOffset;

  // ---------- Raster: orthophoto + overlay ----------
  const b = cfg.bounds, aoiRect = Cesium.Rectangle.fromDegrees(b.west, b.south, b.east, b.north);
  const ortho = viewer.imageryLayers.addImageryProvider(new Cesium.UrlTemplateImageryProvider({
    url: cfg.data.orthoTiles, maximumLevel: cfg.data.orthoMaxZoom, rectangle: aoiRect, credit: "Orthophoto KIPP IKN" }));
  const overlay = (url, alpha = 0.65) => {
    const l = viewer.imageryLayers.addImageryProvider(new Cesium.SingleTileImageryProvider({ url, rectangle: aoiRect, tileWidth: 1024, tileHeight: 1024 }));
    l.show = false; l.alpha = alpha; return l;
  };
  const hill = overlay(cfg.data.hillshade), slopeL = overlay(cfg.data.slope);
  const gapL = overlay(cfg.data.gap, 1), covL = overlay(cfg.data.coverage, 0.8);

  // ---------- Vektor: AOI & kontur ----------
  // Digambar sebagai PolylineCollection dengan tinggi dari DTM (bukan "clampToGround") karena
  // garis yang ditempel ke terrain sangat berat dirender ulang tiap kali tile terrain berubah.
  const lines = scene.primitives.add(new Cesium.PolylineCollection());
  const contourLines = scene.primitives.add(new Cesium.PolylineCollection()); contourLines.show = false;
  let aoiRing = [], contourData = null;
  try { aoiRing = (await (await fetch(cfg.data.aoi)).json()).features[0].geometry.coordinates[0]; } catch (e) { console.warn(e); }
  const exag = () => scene.verticalExaggeration || 1;
  function drawAoi() {     // tepi AOI dipadatkan tiap ±10 m, tinggi = DTM + 1,5 m
    lines.removeAll(); if (!aoiRing.length) return;
    const pts = [];
    for (let i = 0; i < aoiRing.length - 1; i++) {
      const [x0, y0] = aoiRing[i], [x1, y1] = aoiRing[i + 1];
      const n = Math.max(1, Math.ceil(Math.hypot((x1 - x0) * 111320, (y1 - y0) * 110574) / 10));
      for (let k = 0; k < n; k++) { const x = x0 + (x1 - x0) * k / n, y = y0 + (y1 - y0) * k / n;
        pts.push(Cesium.Cartesian3.fromDegrees(x, y, (terrainOnNow() ? heightAt(x, y) : 0) * exag() + 1.5)); }
    }
    pts.push(pts[0]);
    lines.add({ positions: pts, width: 3, material: Cesium.Material.fromType("Color", { color: C("#fbbf24") }) });
  }
  async function drawContours() {   // kontur 10 m pada elevasinya sendiri (+ offset geoid)
    if (!contourData) contourData = await (await fetch(cfg.data.contours)).json();
    contourLines.removeAll();
    const mat = Cesium.Material.fromType("Color", { color: C("#fde68a").withAlpha(0.85) });
    contourData.features.forEach((f) => {
      const h = ((terrainOnNow() ? f.properties.elevasi + cfg.heightOffset : 0) * exag()) + 0.8;
      const parts = f.geometry.type === "MultiLineString" ? f.geometry.coordinates : [f.geometry.coordinates];
      parts.forEach((ln) => { if (ln.length > 1) contourLines.add({ positions: Cesium.Cartesian3.fromDegreesArray(ln.flat())
        .map((p) => { const c = Cesium.Cartographic.fromCartesian(p); return Cesium.Cartesian3.fromRadians(c.longitude, c.latitude, h); }),
        width: f.properties.indeks ? 2 : 1, material: mat }); });
    });
    scene.requestRender();
  }
  let terrainOnFlag = true; const terrainOnNow = () => terrainOnFlag;
  drawAoi();

  // ---------- Bangunan (LOD1 bertingkat) ----------
  const TYPE = { "Gedung tinggi (>=40 m)": "#f87171", "Gedung/kompleks besar": "#60a5fa", "Gedung menengah": "#e2e8f0", "Bangunan rendah": "#fbbf24" };
  const VZ = [{ max: 2, n: "Datar", c: "#16a34a" }, { max: 7, n: "Landai", c: "#84cc16" }, { max: 15, n: "Miring", c: "#facc15" },
    { max: 30, n: "Agak curam", c: "#fb923c" }, { max: 70, n: "Curam", c: "#ef4444" }, { max: Infinity, n: "Sangat curam", c: "#991b1b" }];
  const vz = (p) => VZ.find((c) => p < c.max);
  const RISK = { Aman: "#22c55e", Waspada: "#facc15", Siaga: "#f97316", Bahaya: "#ef4444" };
  const buildings = new Cesium.CustomDataSource("buildings"); viewer.dataSources.add(buildings);
  const recs = [];
  try {
    const gj = await (await fetch(cfg.data.buildingParts)).json();
    const by = new Map();
    gj.features.forEach((f) => { const g = f.properties.id_gedung; if (!by.has(g)) by.set(g, []); by.get(g).push(f); });
    by.forEach((fs, gid) => {
      const q0 = fs[0].properties, top = Math.max(...fs.map((f) => f.properties.tinggi_m));
      const r = { rid: recs.length, ents: [], parts: fs.map((f) => f.properties),
        p: { id: gid, nama: q0.nama, jenis: q0.jenis, asal: q0.asal, z_dasar: q0.z_dasar, tinggi_m: top,
             z_atap: q0.z_dasar + top, luas_m2: q0.luas_gedung_m2 } };
      let sx = 0, sy = 0, n = 0;
      fs.forEach((f) => {
        const q = f.properties, ring = f.geometry.coordinates[0];
        ring.forEach(([x, y]) => { sx += x; sy += y; n++; });
        const e = buildings.entities.add({ id: q.id, name: q0.nama,
          polygon: { hierarchy: Cesium.Cartesian3.fromDegreesArray(ring.flat()), height: q0.z_dasar + cfg.heightOffset,
            extrudedHeight: q0.z_dasar + q.tinggi_m + cfg.heightOffset, material: Cesium.Color.GRAY, shadows: Cesium.ShadowMode.ENABLED },
          properties: { rid: r.rid } });
        e._h = q.tinggi_m; r.ents.push(e);
      });
      r.lon = sx / n; r.lat = sy / n;
      const tierTop = {};
      r.parts.forEach((q) => (tierTop[q.tier] = Math.max(tierTop[q.tier] || 0, q.tinggi_m)));
      r.vol = r.parts.reduce((a, q) => a + q.luas_m2 * (q.tinggi_m - (q.tier ? tierTop[q.tier - 1] || 0 : 0)), 0);
      r.nTier = Object.keys(tierTop).length;
      recs.push(r);
    });
  } catch (e) { console.error("Bangunan gagal dimuat", e); }
  const recOf = (e) => (e && e.properties && e.properties.rid ? recs[e.properties.rid.getValue()] : null);
  [...recs].sort((a, c) => c.p.tinggi_m - a.p.tinggi_m).forEach((r, i) => (r.rankH = i + 1));
  [...recs].sort((a, c) => c.p.luas_m2 - a.p.luas_m2).forEach((r, i) => (r.rankA = i + 1));

  // Kemiringan di sekitar bangunan: rata-rata pada cincin 10–30 m di luar tapak (tapak ≈ lingkaran seluas bangunan),
  // kemiringan tiap titik dengan beda hingga pusat 2 m. Cara cincin = usulan penyusun; kelas Van Zuidam (1985).
  const mLat = 110574, mLon = 111320 * Math.cos(Cesium.Math.toRadians(cfg.center.lat));
  if (dtmProvider) recs.forEach((r) => {
    const r0 = Math.sqrt(r.p.luas_m2 / Math.PI); let s = 0, n = 0;
    for (const d of [10, 20, 30]) for (let k = 0; k < 16; k++) {
      const a = (k / 16) * 2 * Math.PI, R = r0 + d, lon = r.lon + R * Math.sin(a) / mLon, lat = r.lat + R * Math.cos(a) / mLat;
      const dx = 2 / mLon, dy = 2 / mLat;
      const gx = (elevAt(lon + dx, lat) - elevAt(lon - dx, lat)) / 4, gy = (elevAt(lon, lat + dy) - elevAt(lon, lat - dy)) / 4;
      s += Math.hypot(gx, gy) * 100; n++;
    }
    r.slope = s / n;
  });

  // ---------- Pewarnaan, filter, statistik, histogram, daftar ----------
  let mode = "type", minH = 0, floorH = cfg.floorHeight || 4, query = "", selected = null, riskOn = false, rain24 = 0;
  const floors = (r) => Math.max(1, Math.round(r.p.tinggi_m / floorH));
  const hs = recs.map((r) => r.p.tinggi_m), hMin = Math.min(...hs), hMax = Math.max(...hs);
  const ramp = (t) => Cesium.Color.fromHsl(0.62 - 0.62 * Math.min(1, Math.max(0, t)), 0.8, 0.56);
  const rampCss = "linear-gradient(90deg," + [0, .25, .5, .75, 1].map((t) => ramp(t).toCssColorString()).join(",") + ")";
  // Matriks status lereng × hujan 24 jam (usulan penyusun). Kategori hujan harian BMKG:
  // ringan <20, sedang 20–50, lebat 50–100, sangat lebat 100–150, ekstrem >150 mm.
  const riskOf = (r) => {
    const s = r.slope || 0, p = rain24;
    if (s < 15) return "Aman";
    if (s < 30) return p >= 100 ? "Siaga" : p >= 50 ? "Waspada" : "Aman";
    if (s < 70) return p >= 100 ? "Bahaya" : p >= 50 ? "Siaga" : p >= 20 ? "Waspada" : "Aman";
    return p >= 50 ? "Bahaya" : p >= 20 ? "Siaga" : "Waspada";
  };
  const colorCss = (r) => {
    if (riskOn) return RISK[riskOf(r)];
    if (mode === "height") return ramp((r.p.tinggi_m - hMin) / (hMax - hMin)).toCssColorString();
    if (mode === "floors") { const f = recs.map(floors); return ramp((floors(r) - Math.min(...f)) / (Math.max(...f) - Math.min(...f) || 1)).toCssColorString(); }
    if (mode === "risk") return r.slope != null ? vz(r.slope).c : "#94a3b8";
    return TYPE[r.p.jenis] || "#94a3b8";
  };
  const visible = () => recs.filter((r) => r.p.tinggi_m >= minH);
  function applyStyle() {
    recs.forEach((r) => {
      const col = r === selected ? C("#38bdf8") : C(colorCss(r)), show = r.p.tinggi_m >= minH;
      r.ents.forEach((e) => { e.polygon.material = col; e.show = show; });
    });
    renderLegend(); renderStats(); renderList(); scene.requestRender();
  }
  function renderLegend() {
    const lg = $("legend"), item = (c, t) => "<span><i style='background:" + c + "'></i>" + t + "</span>";
    if (riskOn) lg.innerHTML = Object.entries(RISK).map(([k, c]) => item(c, k)).join("");
    else if (mode === "type") lg.innerHTML = Object.entries(TYPE).map(([k, c]) => item(c, k)).join("");
    else if (mode === "risk") lg.innerHTML = VZ.map((c, i) => item(c.c, c.n + " " + (i ? VZ[i - 1].max : 0) + (c.max === Infinity ? "+" : "–" + c.max) + "%")).join("");
    else { const f = recs.map(floors), isF = mode === "floors";
      lg.innerHTML = "<div class='ramp' style='background:" + rampCss + "'></div><div class='rampl'><span>" +
        (isF ? Math.min(...f) + " lantai" : hMin.toFixed(0) + " m") + "</span><span>" + (isF ? Math.max(...f) + " lantai" : hMax.toFixed(0) + " m") + "</span></div>"; }
  }
  let histChart = null;
  function renderStats() {
    const v = visible(), H = v.map((r) => r.p.tinggi_m);
    $("stN").textContent = v.length + " / " + recs.length;
    $("stA").textContent = fmt(v.reduce((a, r) => a + r.p.luas_m2, 0) / 1e4, 2) + " ha";
    $("stH").textContent = v.length ? fmt(H.reduce((a, c) => a + c, 0) / H.length, 1) + " m" : "–";
    $("stMax").textContent = v.length ? fmt(Math.max(...H), 1) + " m" : "–";
    $("stV").textContent = fmt(v.reduce((a, r) => a + r.vol, 0) / 1e6, 2) + " jt m³";
    $("stF").textContent = fmt(v.reduce((a, r) => a + r.p.luas_m2 * floors(r), 0) / 1e4, 1) + " ha";
    const bins = new Array(11).fill(0); v.forEach((r) => bins[Math.min(10, Math.floor(r.p.tinggi_m / 5))]++);
    const data = { labels: bins.map((_, i) => i < 10 ? i * 5 + "–" + (i * 5 + 5) : "≥50"),
      datasets: [{ data: bins, backgroundColor: bins.map((_, i) => ramp(i / 10).toCssColorString()), borderRadius: 4 }] };
    if (histChart) { histChart.data = data; histChart.update("none"); return; }
    histChart = new Chart($("histChart"), { type: "bar", data, options: { animation: false, maintainAspectRatio: false,
      plugins: { legend: { display: false }, tooltip: { callbacks: { title: (c) => c[0].label + " m", label: (c) => c.raw + " bangunan" } } },
      scales: { x: { ticks: { color: "#94a3b8", font: { size: 11 } }, grid: { display: false } },
        y: { ticks: { color: "#94a3b8", precision: 0, font: { size: 12 } }, grid: { color: "#ffffff10" } } } } });
  }
  function renderList() {
    const q = query.toLowerCase();
    const items = visible().filter((r) => !q || [r.p.id, r.p.nama, r.p.jenis, r.nTier > 1 ? "menara bertingkat" : ""].join(" ").toLowerCase().includes(q))
      .sort((a, c) => c.p.tinggi_m - a.p.tinggi_m);
    $("bList").innerHTML = items.map((r) => "<li data-r='" + r.rid + "'" + (r === selected ? " class='sel'" : "") +
      "><span class='dot' style='background:" + colorCss(r) + "'></span><span class='nm'>" + r.p.id + "<small>" + r.p.jenis +
      (r.nTier > 1 ? " · " + r.nTier + " tingkat" : "") + "</small></span><span class='h'>" + fmt(r.p.tinggi_m, 1) + " m</span></li>").join("");
  }
  $("bList").onclick = (e) => { const li = e.target.closest("li"); if (li) select(recs[+li.dataset.r], true); };

  // ---------- Klik objek → kartu atribut ----------
  const flyTo = (r) => viewer.flyTo(r.ents, { duration: 1.6, offset: new Cesium.HeadingPitchRange(Cesium.Math.toRadians(30), Cesium.Math.toRadians(-30), 0) });
  function select(r, fly) {
    selected = r; applyStyle();
    const card = $("detailCard");
    if (!r) { card.classList.add("hidden"); return; }
    const p = r.p, avg = hs.reduce((a, c) => a + c, 0) / hs.length, tc = TYPE[p.jenis] || "#94a3b8";
    const cmp = p.tinggi_m > avg * 1.15 ? "lebih tinggi dari" : p.tinggi_m < avg * 0.85 ? "lebih rendah dari" : "sebanding dengan";
    const kv = (k, v) => "<div class='kv'><span>" + k + "</span><b>" + v + "</b></div>";
    card.innerHTML = "<div class='dh'><div><h2>" + p.id + "</h2><span class='tag' style='background:" + tc + "33;color:" + tc + "'>" + p.jenis +
      "</span></div><button class='x' id='dcX'>×</button></div>" +
      "<p>" + p.nama + " — tinggi puncak " + fmt(p.tinggi_m, 1) + " m (±" + floors(r) + " lantai), " + cmp + " rata-rata kawasan (" + fmt(avg, 1) +
      " m). Peringkat tinggi " + r.rankH + " dan luas " + r.rankA + " dari " + recs.length + " bangunan.</p>" +
      "<div class='tiles'><div><span>Tinggi</span><b>" + fmt(p.tinggi_m, 1) + " m</b></div><div><span>Luas tapak</span><b>" + fmt(p.luas_m2) + " m²</b></div>" +
      "<div><span>Elevasi dasar</span><b>" + fmt(p.z_dasar, 1) + " m</b></div><div><span>Elevasi atap</span><b>" + fmt(p.z_atap, 1) + " m</b></div>" +
      "<div><span>Volume LOD1</span><b>" + fmt(r.vol) + " m³</b></div><div><span>Lereng sekitar</span><b>" + (r.slope != null ? fmt(r.slope, 1) + "% " + vz(r.slope).n : "–") + "</b></div></div>" +
      (r.parts.length > 1 ? "<p><b>Bagian (" + r.nTier + " tingkat):</b> " + [...r.parts].sort((x, y) => x.tier - y.tier)
        .map((q) => q.bagian + " " + fmt(q.tinggi_m, 1) + " m").join(" · ") + "</p>" : "") +
      kv("Status lereng × hujan 24 j", riskOf(r) + " (hujan " + fmt(rain24, 1) + " mm)") +
      kv("Periode getar T<sub>a</sub> = 0,1·N", floors(r) <= 12 ? fmt(0.1 * floors(r), 1) + " s" : "N &gt; 12, perlu analisis") + kv("Asal geometri", p.asal || "–") +
      "<p class='note'>Tinggi = persentil-70 nDSM (DSM tanpa vegetasi − DTM) per bagian; elevasi = tinggi orthometrik (MSL). Sumber: LiDAR 25 cm.</p>" +
      "<div class='acts'><button class='wide' id='dcFly'>Terbang ke sini</button><button class='wide' id='dcList'>Lihat di daftar</button></div>";
    card.classList.remove("hidden");
    $("dcX").onclick = () => (viewer.selectedEntity = undefined);
    $("dcFly").onclick = () => flyTo(r);
    $("dcList").onclick = () => { openTab("tBuild"); const li = document.querySelector("#bList li.sel"); if (li) li.scrollIntoView({ block: "center" }); };
    if (viewer.selectedEntity !== r.ents[0]) viewer.selectedEntity = r.ents[0];
    if (fly) flyTo(r);
  }
  viewer.selectedEntityChanged.addEventListener((e) => { const r = recOf(e); if (r !== selected) select(r || null); });

  // ---------- Lingkungan & timeline ----------
  const env = new EnvironmentLayer(viewer, cfg, heightAt);
  env.onUpdate = () => { try { refreshQuake(); } catch (e) { /* belum siap */ } refreshRain(); };
  env.start();
  $("envRefresh").onclick = () => env.refresh();
  $("timeSlider").oninput = (e) => env.setHour(+e.target.value);
  $("tNow").onclick = () => env.setHour(env.nowIdx);
  $("trendParam").onchange = () => env.renderChart();
  let play = null;
  $("tPlay").onclick = () => {
    if (play) { clearInterval(play); play = null; $("tPlay").textContent = "▶"; return; }
    $("tPlay").textContent = "❚❚";
    play = setInterval(() => env.setHour(env.idx >= env.rows.length - 1 ? 0 : env.idx + 1), 550);
  };

  // ---------- Point cloud 3D (hasil klasifikasi, ditipiskan 1:250) ----------
  // Berkas biner dari scripts/pointcloud_web.py: per titik float32 E,N,U (m, terhadap titik asal ENU),
  // uint8 kelas, uint8 R,G,B, uint16 elevasi orthometrik ×10.
  const pc = { prim: null, mode: "class", data: null };
  const PC_CLASS = { 0: [148, 163, 184], 1: [203, 213, 225], 2: [180, 120, 50], 7: [239, 68, 68], 18: [239, 68, 68] };
  async function loadPointCloud() {
    if (pc.data) return pc.data;
    const meta = await (await fetch(cfg.data.pointcloudMeta)).json();
    const buf = await (await fetch(cfg.data.pointcloud)).arrayBuffer(), n = meta.count, dv = new DataView(buf);
    const M = Cesium.Transforms.eastNorthUpToFixedFrame(Cesium.Cartesian3.fromDegrees(meta.lon0, meta.lat0, meta.h0));
    const pos = new Float64Array(n * 3), cls = new Uint8Array(n), rgb = new Uint8Array(n * 3), z = new Float32Array(n), tmp = new Cesium.Cartesian3();
    for (let i = 0, o = 0; i < n; i++, o += 18) {
      tmp.x = dv.getFloat32(o, true); tmp.y = dv.getFloat32(o + 4, true); tmp.z = dv.getFloat32(o + 8, true);
      Cesium.Matrix4.multiplyByPoint(M, tmp, tmp); pos[i * 3] = tmp.x; pos[i * 3 + 1] = tmp.y; pos[i * 3 + 2] = tmp.z;
      cls[i] = dv.getUint8(o + 12); rgb[i * 3] = dv.getUint8(o + 13); rgb[i * 3 + 1] = dv.getUint8(o + 14); rgb[i * 3 + 2] = dv.getUint8(o + 15);
      z[i] = dv.getUint16(o + 16, true) / 10;
    }
    pc.data = { n, pos, cls, rgb, z, meta };
    $("pcNote").textContent = fmt(n) + " titik (1 dari " + meta.thin + " titik asli) · kelas: abu = non-ground, cokelat = ground, merah = noise.";
    return pc.data;
  }
  function buildPointCloud() {
    const d = pc.data, n = d.n, col = new Uint8Array(n * 4);
    const zmin = d.meta.zmin, zr = d.meta.zmax - d.meta.zmin || 1;
    for (let i = 0; i < n; i++) {
      let c;
      if (pc.mode === "rgb") c = [d.rgb[i * 3], d.rgb[i * 3 + 1], d.rgb[i * 3 + 2]];
      else if (pc.mode === "elev") { const k = ramp((d.z[i] - zmin) / zr); c = [k.red * 255, k.green * 255, k.blue * 255]; }
      else c = PC_CLASS[d.cls[i]] || PC_CLASS[0];
      col.set([c[0], c[1], c[2], 255], i * 4);
    }
    if (pc.prim) scene.primitives.remove(pc.prim);
    const geom = new Cesium.Geometry({ primitiveType: Cesium.PrimitiveType.POINTS,
      attributes: { position: new Cesium.GeometryAttribute({ componentDatatype: Cesium.ComponentDatatype.DOUBLE, componentsPerAttribute: 3, values: d.pos }),
        color: new Cesium.GeometryAttribute({ componentDatatype: Cesium.ComponentDatatype.UNSIGNED_BYTE, componentsPerAttribute: 4, normalize: true, values: col }) },
      boundingSphere: Cesium.BoundingSphere.fromVertices(d.pos) });
    const appearance = new Cesium.Appearance({ translucent: false, closed: false, renderState: { depthTest: { enabled: true }, depthMask: true },
      vertexShaderSource: "in vec3 position3DHigh;\nin vec3 position3DLow;\nin vec4 color;\nin float batchId;\nout vec4 v_color;\n" +
        "void main() { vec4 p = czm_computePosition(); v_color = color; gl_Position = czm_modelViewProjectionRelativeToEye * p; gl_PointSize = 2.5; }",
      fragmentShaderSource: "in vec4 v_color;\nvoid main() { out_FragColor = v_color; }" });
    pc.prim = scene.primitives.add(new Cesium.Primitive({ geometryInstances: new Cesium.GeometryInstance({ geometry: geom }),
      appearance, asynchronous: false, compressVertices: false }));
    pc.prim.show = $("lyPc").checked && terrainOn;
    scene.requestRender();
  }
  $("lyPc").onchange = async (ev) => { const on = ev.target.checked;
    $("pcSeg").classList.toggle("hidden", !on); $("pcNote").classList.toggle("hidden", !on);
    if (!on) { if (pc.prim) pc.prim.show = false; scene.requestRender(); return; }
    try { $("pcNote").textContent = "Memuat point cloud…"; await loadPointCloud(); if (!pc.prim) buildPointCloud(); else pc.prim.show = terrainOn; scene.requestRender(); }
    catch (e) { $("pcNote").textContent = "Point cloud belum tersedia (jalankan scripts/pointcloud_web.py)."; console.warn(e); }
  };
  document.querySelectorAll("#pcSeg button").forEach((bt) => (bt.onclick = () => {
    document.querySelectorAll("#pcSeg button").forEach((x) => x.classList.toggle("active", x === bt));
    pc.mode = bt.dataset.pc; if (pc.data) buildPointCloud();
  }));

  // ---------- Kamera ----------
  const home = () => cam.flyTo({ destination: Cesium.Cartesian3.fromDegrees(cfg.center.lon, cfg.center.lat - 0.03,
    (dtm ? dtm.mean : 0) + cfg.heightOffset + 2300), orientation: { heading: 0, pitch: Cesium.Math.toRadians(-40), roll: 0 }, duration: 2 });
  home();

  // ---------- Kontrol layer ----------
  const bind = (id, fn) => ($(id).onchange = (e) => fn(e.target.checked));
  document.querySelectorAll("#bmSeg button").forEach((bt) => (bt.onclick = () => {
    document.querySelectorAll("#bmSeg button").forEach((x) => x.classList.toggle("active", x === bt));
    viewer.imageryLayers.remove(baseLayer, true); baseLayer = viewer.imageryLayers.addImageryProvider(BASEMAPS[bt.dataset.bm](), 0);
  }));
  bind("lyOrtho", (on) => (ortho.show = on));
  bind("lyHill", (on) => (hill.show = on));
  bind("lySlope", (on) => (slopeL.show = on));
  bind("lyAoi", (on) => (lines.show = on));
  bind("lyBuild", (on) => (buildings.show = on));
  bind("lyCont", async (on) => { contourLines.show = on; if (on && !contourLines.length) await drawContours(); scene.requestRender(); });
  bind("lySta", (on) => { env.show.stations = on; env.render3D(); });
  bind("lyQuake", (on) => { env.show.quakes = on; env.render3D(); });
  $("qkView").onclick = () => { stopOrbit(); cam.flyTo({ destination: Cesium.Cartesian3.fromDegrees(cfg.center.lon, cfg.center.lat - 9, 2.2e6),
    orientation: { heading: 0, pitch: Cesium.Math.toRadians(-60), roll: 0 }, duration: 2.5 }); };
  bind("qGap", (on) => (gapL.show = on));
  bind("qCov", (on) => (covL.show = on));
  bind("hq", (on) => { viewer.resolutionScale = on ? window.devicePixelRatio : Math.min(window.devicePixelRatio, 1);
    scene.globe.maximumScreenSpaceError = on ? 2 : 3;
    scene.postProcessStages.fxaa.enabled = on; scene.fog.enabled = on; });
  $("oa").oninput = (e) => { ortho.alpha = e.target.value / 100; $("oaV").textContent = e.target.value + "%"; };
  let terrainOn = true;
  const updateHeights = () => {
    const ex = scene.verticalExaggeration || 1;
    recs.forEach((r) => {
      const base = terrainOn && dtmProvider ? (r.p.z_dasar + cfg.heightOffset) * ex : 0;
      r.ents.forEach((e) => { e.polygon.height = base; e.polygon.extrudedHeight = base + e._h; });
    });
    if (pc.prim) pc.prim.show = $("lyPc").checked && terrainOn && (scene.verticalExaggeration || 1) === 1;
    terrainOnFlag = terrainOn; drawAoi(); if (contourLines.length) drawContours();
    updateFlood(); env.render3D();
  };
  bind("lyTerrain", (on) => { terrainOn = on; viewer.terrainProvider = on && dtmProvider ? dtmProvider : ellipsoid; updateHeights(); });
  $("ex").oninput = (e) => { scene.verticalExaggeration = +e.target.value; $("exV").textContent = e.target.value + "×"; updateHeights(); };

  // Tab & panel
  function openTab(id) {
    document.querySelectorAll(".tabs button[data-tab]").forEach((x) => x.classList.toggle("active", x.dataset.tab === id));
    document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.id === id));
  }
  document.querySelectorAll(".tabs button[data-tab]").forEach((bt) => (bt.onclick = () => openTab(bt.dataset.tab)));
  const side = (show) => { $("sidebar").classList.toggle("hidden", !show); $("sideShow").classList.toggle("hidden", show); document.body.classList.toggle("noside", !show); };
  $("sideHide").onclick = () => side(false); $("sideShow").onclick = () => side(true);
  const rp = (show) => { $("rightPanel").classList.toggle("hidden", !show); $("rShow").classList.toggle("hidden", show); document.body.classList.toggle("noright", !show); };
  $("rHide").onclick = () => rp(false); $("rShow").onclick = () => rp(true);

  // Kontrol bangunan
  document.querySelectorAll("#cmSeg button").forEach((bt) => (bt.onclick = () => {
    document.querySelectorAll("#cmSeg button").forEach((x) => x.classList.toggle("active", x === bt));
    mode = bt.dataset.cm; riskOn = false; $("rkOn").checked = false; applyStyle();
  }));
  $("minH").oninput = (e) => { minH = +e.target.value; $("minHV").textContent = minH + " m"; applyStyle(); };
  $("fl").oninput = (e) => { floorH = +e.target.value; $("flV").textContent = fmt(floorH, 1) + " m"; applyStyle(); if (selected) select(selected); };
  $("bSearch").oninput = (e) => { query = e.target.value; renderList(); };
  applyStyle();

  // ---------- Navigasi ----------
  const target = () => { const c = new Cesium.Cartesian2(viewer.canvas.clientWidth / 2, viewer.canvas.clientHeight / 2);
    return scene.pickPosition(c) || cam.pickEllipsoid(c) || Cesium.Cartesian3.fromDegrees(cfg.center.lon, cfg.center.lat); };
  const orbit = (dH, dP) => { const t = target(), R = Cesium.Cartesian3.distance(cam.positionWC, t);
    const p = Cesium.Math.clamp(cam.pitch + dP, Cesium.Math.toRadians(-89), Cesium.Math.toRadians(-5));
    cam.lookAt(t, new Cesium.HeadingPitchRange(cam.heading + dH, p, R)); cam.lookAtTransform(Cesium.Matrix4.IDENTITY); };
  let orb = null;
  const stopOrbit = () => { if (orb) { clearInterval(orb); orb = null; $("nvOrbit").classList.remove("on"); } };
  $("nvOrbit").onclick = () => { if (orb) return stopOrbit(); $("nvOrbit").classList.add("on"); orb = setInterval(() => orbit(Cesium.Math.toRadians(0.35), 0), 30); };
  $("nvBuild").onclick = () => { stopOrbit(); viewer.flyTo(buildings, { duration: 2, offset: new Cesium.HeadingPitchRange(0, Cesium.Math.toRadians(-35), 0) }); };
  $("nvTop").onclick = () => { stopOrbit(); cam.flyTo({ destination: aoiRect, duration: 2 }); };
  $("nvTu").onclick = () => orbit(0, Cesium.Math.toRadians(10));
  $("nvTd").onclick = () => orbit(0, Cesium.Math.toRadians(-10));
  $("nvRl").onclick = () => orbit(Cesium.Math.toRadians(-25), 0);
  $("btnHome").onclick = () => { stopOrbit(); stopTour(); home(); };
  viewer.canvas.addEventListener("pointerdown", () => { stopOrbit(); stopTour(); });

  // Tangkapan layar
  $("btnShot").onclick = () => { scene.render(); viewer.canvas.toBlob((bl) => { const a = document.createElement("a");
    a.href = URL.createObjectURL(bl); a.download = "digital-twin-kipp-" + Date.now() + ".png"; a.click(); }); };

  // Modal
  const modal = (html) => { $("mBody").innerHTML = html; $("modal").classList.remove("hidden"); };
  $("mClose").onclick = () => $("modal").classList.add("hidden");
  $("modal").onclick = (e) => { if (e.target.id === "modal") $("modal").classList.add("hidden"); };
  $("btnHelp").onclick = () => modal("<h2>Cara pakai</h2><ul>" +
    "<li><b>Navigasi:</b> kiri-geser = geser peta · scroll = zoom · Ctrl + kiri-geser = miring &amp; putar · tombol di tab Layer.</li>" +
    "<li><b>Klik bangunan</b> untuk melihat atribut (ID, jenis, tinggi, elevasi, luas, volume, bagian bertingkat).</li>" +
    "<li><b>Layer:</b> nyalakan/matikan orthophoto, terrain DTM, bangunan, point cloud (warna kelas/RGB/elevasi), kontur, hillshade, lereng, indikator cuaca.</li>" +
    "<li><b>Bangunan:</b> ganti mode warna, filter tinggi, lihat statistik &amp; histogram, cari bangunan.</li>" +
    "<li><b>Analisis:</b> simulasi genangan, bangunan di lereng × hujan, analisis gempa (PGA &amp; MMI di KIPP dari data USGS), bayangan matahari, profil elevasi.</li>" +
    "<li><b>Data:</b> kualitas point cloud, klasifikasi, model elevasi, validasi.</li>" +
    "<li><b>Bilah waktu:</b> ▶ memutar data 72 jam; indikator 3D dan grafik tren ikut berubah. Data API diperbarui otomatis tiap " + cfg.api.refreshMinutes + " menit.</li></ul>");

  // ---------- Tur ----------
  const tallest = [...recs].sort((a, c) => c.p.tinggi_m - a.p.tinggi_m)[0], largest = [...recs].sort((a, c) => c.p.luas_m2 - a.p.luas_m2)[0];
  const TOUR = [
    { t: "<b>KIPP IKN</b> — terrain dari DTM LiDAR, orthophoto, dan " + recs.length + " bangunan LOD1 bertingkat.", go: home, w: 5500 },
    { t: "<b>Bangunan tertinggi</b>: " + tallest.p.id + " (" + fmt(tallest.p.tinggi_m, 1) + " m, " + tallest.nTier + " tingkat)", go: () => flyTo(tallest), w: 5500 },
    { t: "<b>Tapak terluas</b>: " + largest.p.id + " (" + fmt(largest.p.luas_m2) + " m²)", go: () => flyTo(largest), w: 5500 },
    { t: "<b>Relief kawasan</b> — elevasi DTM " + (dtm ? fmt(dtm.min, 0) + "–" + fmt(dtm.max, 0) : "") + " m MSL, exaggerasi 2×.",
      go: () => { $("ex").value = 2; $("ex").oninput({ target: $("ex") }); cam.flyTo({ destination: Cesium.Cartesian3.fromDegrees(cfg.center.lon + 0.02, cfg.center.lat - 0.024, 1000),
        orientation: { heading: Cesium.Math.toRadians(-40), pitch: Cesium.Math.toRadians(-20), roll: 0 }, duration: 3 }); }, w: 6500 },
    { t: "<b>Data live</b> — cuaca, angin, dan kualitas udara (Open-Meteo) serta gempa (USGS), diperbarui otomatis.",
      go: () => { $("ex").value = 1; $("ex").oninput({ target: $("ex") }); cam.flyTo({ destination: aoiRect, duration: 3 }); }, w: 5500 }];
  let tourT = null;
  function stopTour() { if (!tourT) return; clearTimeout(tourT); tourT = null; $("tourCap").classList.add("hidden"); $("btnTour").classList.remove("on"); }
  $("btnTour").onclick = () => {
    if (tourT) return stopTour();
    stopOrbit(); $("btnTour").classList.add("on"); let i = 0;
    const step = () => { if (i >= TOUR.length) return stopTour(); const s = TOUR[i++];
      $("tourCap").innerHTML = s.t + " <span class='muted'>(" + i + "/" + TOUR.length + ")</span>"; $("tourCap").classList.remove("hidden");
      s.go(); tourT = setTimeout(step, s.w); };
    tourT = setTimeout(step, 0);
  };

  // ---------- Analisis 1: genangan (bathtub) ----------
  let cells = null, cellA = 0, prefix = null;
  function buildCells() {
    if (cells || !dtm || !aoiRing.length) return;
    const W = dtm.width, H = dtm.height, sx = (dtm.east - dtm.west) / W, sy = (dtm.north - dtm.south) / H;
    cellA = sx * mLon * sy * mLat;
    const cv = document.createElement("canvas"); cv.width = W; cv.height = H;
    const ctx = cv.getContext("2d"); ctx.beginPath();
    aoiRing.forEach(([lon, lat], i) => ctx[i ? "lineTo" : "moveTo"]((lon - dtm.west) / sx, (dtm.north - lat) / sy));
    ctx.closePath(); ctx.fill();
    const m = ctx.getImageData(0, 0, W, H).data, z = [];
    for (let i = 0; i < W * H; i++) { const v = dtm.data[i]; if (m[i * 4 + 3] > 127 && isFinite(v) && v > -1000) z.push(v); }
    cells = Float64Array.from(z).sort();
    prefix = new Float64Array(cells.length + 1); for (let i = 0; i < cells.length; i++) prefix[i + 1] = prefix[i] + cells[i];
  }
  // muka air L sehingga Σ (L − z_i) × luas_sel = V untuk semua sel dengan z_i < L
  const levelForVolume = (V) => {
    const v = V / cellA; let k = 1;
    for (; k < cells.length; k++) { const L = (v + prefix[k]) / k; if (L <= cells[k]) return L; }
    return (v + prefix[k]) / k;
  };
  const water = viewer.entities.add({ show: false, polygon: { hierarchy: Cesium.Cartesian3.fromDegreesArray(aoiRing.flat()), height: 0,
    material: C("#38bdf8").withAlpha(0.55) } });
  let floodMode = "rain";
  const rainOf = (src) => src === "f24" ? env.rainNext(24) : src === "f48" ? env.rainNext(48) : src === "custom" ? +$("flCustom").value : +src;
  function updateFlood() {
    const on = $("flOn").checked;
    water.show = on && terrainOn;
    if (!on) { $("flOut").innerHTML = ""; scene.requestRender(); return; }
    buildCells();
    let L, info = "";
    if (floodMode === "rain") {
      const P = rainOf($("flSrc").value), Cc = +$("flC").value, A = cells.length * cellA, V = Cc * P / 1000 * A;
      L = V > 0 ? levelForVolume(V) : cells[0];
      info = "<tr><td>Curah hujan</td><td>" + fmt(P, 1) + " mm</td></tr><tr><td>Volume limpasan</td><td>" + fmt(V) + " m³</td></tr>";
    } else L = +$("flLv").value;
    let n = 0; for (let i = 0; i < cells.length && cells[i] < L; i++) n++;
    const hit = recs.filter((r) => r.p.z_dasar < L).sort((a, c) => a.p.z_dasar - c.p.z_dasar);
    water.polygon.height = (L + cfg.heightOffset) * (scene.verticalExaggeration || 1);
    $("flOut").innerHTML = "<table>" + info + "<tr><td>Elevasi muka air</td><td>" + fmt(L, 2) + " m</td></tr><tr><td>Luas tergenang</td><td>" +
      fmt(n * cellA / 1e4, 2) + " ha (" + fmt(100 * n / cells.length, 1) + "%)</td></tr><tr><td>Bangunan terdampak</td><td>" + hit.length + "</td></tr></table>" +
      (hit.length ? "<div class='chips'>" + hit.slice(0, 20).map((r) => "<span data-r='" + r.rid + "'>" + r.p.id + "</span>").join("") + "</div>" : "");
    scene.requestRender();
  }
  $("flOut").onclick = (e) => { const s = e.target.closest("[data-r]"); if (s) select(recs[+s.dataset.r], true); };
  document.querySelectorAll("#flSeg button").forEach((bt) => (bt.onclick = () => {
    document.querySelectorAll("#flSeg button").forEach((x) => x.classList.toggle("active", x === bt));
    floodMode = bt.dataset.fm; $("flRain").classList.toggle("hidden", floodMode !== "rain"); $("flManL").classList.toggle("hidden", floodMode !== "manual"); updateFlood();
  }));
  bind("flOn", updateFlood);
  $("flSrc").onchange = () => { $("flCustomL").classList.toggle("hidden", $("flSrc").value !== "custom"); updateFlood(); };
  $("flCustom").oninput = updateFlood;
  $("flC").oninput = (e) => { $("flCV").textContent = fmt(+e.target.value, 2); updateFlood(); };
  $("flLv").oninput = (e) => { $("flLvV").textContent = fmt(+e.target.value, 1) + " m"; updateFlood(); };

  // ---------- Analisis 2: lereng × hujan ----------
  const bmkg = (p) => p < 0.5 ? "Tidak hujan" : p < 20 ? "Ringan" : p < 50 ? "Sedang" : p < 100 ? "Lebat" : p < 150 ? "Sangat lebat" : "Ekstrem";
  function refreshRain() {
    rain24 = $("rkSrc").value === "f24" ? env.rainNext(24) : +$("rkSrc").value;
    $("rkP").textContent = fmt(rain24, 1) + " mm"; $("rkCat").textContent = bmkg(rain24);
    const cnt = { Aman: 0, Waspada: 0, Siaga: 0, Bahaya: 0 }; recs.forEach((r) => cnt[riskOf(r)]++);
    $("rkOut").innerHTML = "<div class='status'>" + Object.entries(cnt).map(([k, v]) => "<div style='background:" + RISK[k] + "26;color:" + RISK[k] +
      "'><b>" + v + "</b>" + k + "</div>").join("") + "</div>";
    if (riskOn) applyStyle();
    if ($("flOn").checked && floodMode === "rain") updateFlood();
    updateWarnings();
  }
  $("rkSrc").onchange = refreshRain;
  bind("rkOn", (on) => { riskOn = on; applyStyle(); });

  // ---------- Peringatan ----------
  function updateWarnings() {
    const w = [], f24 = env.rainNext(24), a = env.data && env.data.air && env.data.air.current;
    if (f24 >= 50) w.push("Prakiraan hujan 24 jam " + fmt(f24, 1) + " mm (kategori BMKG: " + bmkg(f24) + ").");
    if (a && a.us_aqi > 100) w.push("US AQI " + a.us_aqi + " — " + aqiCat(a.us_aqi).name + ".");
    const nq = env.nearestQuake();
    if (nq && nq.f.properties.mag >= 5 && nq.km <= 300) w.push("Gempa M" + nq.f.properties.mag.toFixed(1) + " berjarak " + Math.round(nq.km) + " km dari KIPP (USGS).");
    const qs0 = window.__quakeShake && window.__quakeShake();
    if (qs0 && qs0.I >= 5) w.push("Perkiraan guncangan di KIPP MMI " + qs0.I.toFixed(1) + " dari gempa M" + qs0.M.toFixed(1) + " (Donovan 1973; Wald dkk. 1999).");
    const keep = rain24; rain24 = f24;
    const risky = recs.filter((r) => ["Siaga", "Bahaya"].includes(riskOf(r))); rain24 = keep;
    if (risky.length) w.push(risky.length + " bangunan berstatus Siaga/Bahaya (lereng × prakiraan hujan 24 jam).");
    $("warnCount").textContent = w.length;
    $("btnWarn").className = "tbtn " + (w.length ? "bad" : "ok");
    $("btnWarn").onclick = () => modal("<h2>Peringatan</h2>" + (w.length ? "<ul><li>" + w.join("</li><li>") + "</li></ul>" :
      "<p>Tidak ada peringatan. Dicek: prakiraan hujan 24 jam ≥ 50 mm (lebat, BMKG), US AQI &gt; 100, bangunan berstatus Siaga/Bahaya, gempa M ≥ 5 dalam radius 300 km (USGS), dan perkiraan guncangan di KIPP MMI ≥ V.</p>"));
  }

  // ---------- Analisis 3: bayangan matahari ----------
  $("sunDate").value = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Makassar" });
  viewer.clock.shouldAnimate = false;
  const sunTime = () => { const h = +$("sunH").value, hh = Math.floor(h), mm = Math.round((h - hh) * 60), s = (x) => String(x).padStart(2, "0");
    $("sunHV").textContent = s(hh) + ":" + s(mm) + " WITA";
    const d = new Date($("sunDate").value + "T" + s(hh) + ":" + s(mm) + ":00+08:00");
    if ($("sunOn").checked && !isNaN(d)) viewer.clock.currentTime = Cesium.JulianDate.fromDate(d); scene.requestRender(); };
  bind("sunOn", (on) => { viewer.shadows = on; viewer.terrainShadows = on ? Cesium.ShadowMode.RECEIVE_ONLY : Cesium.ShadowMode.DISABLED;
    scene.globe.enableLighting = on; if (on) { viewer.shadowMap.softShadows = true; viewer.shadowMap.size = 2048; viewer.shadowMap.maximumDistance = 4000; }
    else viewer.clock.currentTime = Cesium.JulianDate.now(); sunTime(); });
  $("sunH").oninput = sunTime; $("sunDate").onchange = sunTime; sunTime();

  // ---------- Analisis 4: profil elevasi ----------
  let pfMode = false, picks = [], pfEnts = [], pfChart = null;
  $("pfBtn").onclick = () => { pfMode = !pfMode; picks = []; $("pfBtn").classList.toggle("on", pfMode);
    pfEnts.forEach((e) => viewer.entities.remove(e)); pfEnts = []; $("pfOut").textContent = pfMode ? "Klik titik awal di peta…" : ""; };
  new Cesium.ScreenSpaceEventHandler(scene.canvas).setInputAction((ev) => {
    if (!pfMode) return;
    const pos = scene.globe.pick(cam.getPickRay(ev.position), scene); if (!pos) return;
    const c = Cesium.Cartographic.fromCartesian(pos);
    picks.push([Cesium.Math.toDegrees(c.longitude), Cesium.Math.toDegrees(c.latitude)]);
    pfEnts.push(viewer.entities.add({ position: pos, point: { pixelSize: 11, color: C("#fbbf24"), disableDepthTestDistance: Infinity } }));
    if (picks.length === 1) { $("pfOut").textContent = "Klik titik akhir…"; return; }
    const [a, bb] = picks, N = 200, g = new Cesium.EllipsoidGeodesic(Cesium.Cartographic.fromDegrees(...a), Cesium.Cartographic.fromDegrees(...bb));
    const Ld = g.surfaceDistance, dist = [], el = [];
    for (let i = 0; i <= N; i++) { const p = g.interpolateUsingFraction(i / N); dist.push(fmt(Ld * i / N));
      el.push(elevAt(Cesium.Math.toDegrees(p.longitude), Cesium.Math.toDegrees(p.latitude))); }
    pfEnts.push(viewer.entities.add({ polyline: { positions: Cesium.Cartesian3.fromDegreesArray([...a, ...bb]), width: 3, material: C("#fbbf24"), clampToGround: true } }));
    $("pfOut").innerHTML = "<table><tr><td>Panjang</td><td>" + fmt(Ld) + " m</td></tr><tr><td>Elevasi</td><td>" + fmt(Math.min(...el), 1) + " – " +
      fmt(Math.max(...el), 1) + " m</td></tr><tr><td>Beda tinggi</td><td>" + fmt(el[N] - el[0], 1) + " m</td></tr></table><div class='chartbox h140'><canvas id='pfC'></canvas></div>";
    if (pfChart) pfChart.destroy();
    pfChart = new Chart($("pfC"), { type: "line", data: { labels: dist, datasets: [{ data: el, borderColor: "#fbbf24", backgroundColor: "#fbbf2433", fill: true, pointRadius: 0 }] },
      options: { animation: false, maintainAspectRatio: false, plugins: { legend: { display: false } },
        scales: { x: { ticks: { color: "#94a3b8", maxTicksLimit: 5 } }, y: { ticks: { color: "#94a3b8" } } } } });
    pfMode = false; $("pfBtn").classList.remove("on"); setTimeout(() => (viewer.selectedEntity = undefined), 0);
  }, Cesium.ScreenSpaceEventType.LEFT_CLICK);

  // ---------- Analisis 5: gempa terhadap KIPP ----------
  // PGA: Donovan (1973) a = 1080·e^(0,5M)·(R+25)^−1,32 [gal], R = jarak hiposenter (km).
  // MMI: Wald, Quitoriano, Heaton & Kanamori (1999): I = 3,66·log PGA − 1,66 (V–VIII); I = 2,20·log PGA + 1,00 (< V); PGA dalam cm/s².
  // Periode getar pendekatan Ta = 0,1·N (SNI 1726:2019 ps. 7.8.2.1, N ≤ 12 tingkat).
  const ROM = ["I", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"];
  const FELT = ["", "Tidak terasa", "Lemah", "Lemah", "Ringan", "Sedang", "Kuat", "Sangat kuat", "Merusak", "Hebat", "Ekstrem", "Ekstrem", "Ekstrem"];
  const MMI_COL = (i) => i < 3 ? "#94a3b8" : i < 4 ? "#38bdf8" : i < 5 ? "#a3e635" : i < 6 ? "#facc15" : i < 7 ? "#fb923c" : "#ef4444";
  const kmFrom = (lon, lat) => { const r = Math.PI / 180, c = cfg.center;
    const a = Math.sin((lat - c.lat) * r / 2) ** 2 + Math.cos(c.lat * r) * Math.cos(lat * r) * Math.sin((lon - c.lon) * r / 2) ** 2;
    return 2 * 6371 * Math.asin(Math.sqrt(a)); };
  const shake = (M, epi, dep) => {
    const R = Math.hypot(epi, dep), pga = 1080 * Math.exp(0.5 * M) * Math.pow(R + 25, -1.32);
    let I = 3.66 * Math.log10(pga) - 1.66; if (I < 5) I = 2.2 * Math.log10(pga) + 1.0;
    I = Math.max(1, Math.min(12, I)); return { R, pga, I, iR: Math.round(I) };
  };
  const qa = new Cesium.CustomDataSource("analisisGempa"); viewer.dataSources.add(qa);
  let qList = [], qSig = "";
  const quakeList = () => ((env.data && env.data.quakes) || []).map((f) => {
    const [lon, lat, dep] = f.geometry.coordinates, epi = kmFrom(lon, lat), M = f.properties.mag;
    return { f, lon, lat, dep: Math.max(0, dep), epi, M, ...shake(M, epi, Math.max(0, dep)) };
  }).sort((a, c) => c.pga - a.pga);
  function drawQuakeGeo(q) {
    qa.entities.removeAll();
    if (!$("qkRings").checked) { scene.requestRender(); return; }
    const c = cfg.center, rad = Math.PI / 180;
    [100, 300, 500, cfg.quakes.radiusKm].forEach((d) => {
      const pts = []; const dr = d / 6371;
      for (let k = 0; k <= 120; k++) { const br = k * 3 * rad, la1 = c.lat * rad;
        const la2 = Math.asin(Math.sin(la1) * Math.cos(dr) + Math.cos(la1) * Math.sin(dr) * Math.cos(br));
        const lo2 = c.lon * rad + Math.atan2(Math.sin(br) * Math.sin(dr) * Math.cos(la1), Math.cos(dr) - Math.sin(la1) * Math.sin(la2));
        pts.push(lo2 / rad, la2 / rad); }
      qa.entities.add({ polyline: { positions: Cesium.Cartesian3.fromDegreesArray(pts), width: 1.5,
        material: new Cesium.PolylineDashMaterialProperty({ color: C("#fbbf24").withAlpha(0.8), dashLength: 14 }) } });
      qa.entities.add({ position: Cesium.Cartesian3.fromDegrees(c.lon, c.lat - d / 111.2), label: { text: d + " km", font: "600 13px Plus Jakarta Sans, sans-serif",
        fillColor: C("#fbbf24"), showBackground: true, backgroundColor: C("#0b111dcc"), disableDepthTestDistance: Infinity } });
    });
    if (q) qa.entities.add({ polyline: { positions: Cesium.Cartesian3.fromDegreesArray([c.lon, c.lat, q.lon, q.lat]), width: 4, arcType: Cesium.ArcType.GEODESIC,
      material: new Cesium.PolylineGlowMaterialProperty({ color: C(MMI_COL(q.I)), glowPower: 0.25 }) } });
    scene.requestRender();
  }
  function refreshQuake() {
    const qs = (env.data && env.data.quakes) || [];
    const sig = qs.map((f) => f.id).join(",");
    if (sig !== qSig) {             // daftar gempa berubah → isi ulang pilihan
      qSig = sig; qList = quakeList(); const sel = $("qkSel"), keep = sel.value;
      const when = (t) => new Date(t).toLocaleDateString("id-ID", { day: "2-digit", month: "short", timeZone: "Asia/Makassar" });
      sel.innerHTML = "<option value='auto'>Guncangan terbesar di KIPP (otomatis)</option>" +
        qList.map((q, i) => "<option value='" + i + "'>M" + q.M.toFixed(1) + " · " + when(q.f.properties.time) + " · " + Math.round(q.epi) + " km</option>").join("") +
        "<option value='custom'>Skenario sendiri…</option>";
      sel.value = [...sel.options].some((o) => o.value === keep) ? keep : "auto";
    }
    const v = $("qkSel").value; $("qkCustom").classList.toggle("hidden", v !== "custom");
    let q = null;
    if (v === "custom") { const M = +$("qkM").value, epi = +$("qkD").value, dep = +$("qkZ").value; q = { M, epi, dep, ...shake(M, epi, dep) }; }
    else q = v === "auto" ? qList[0] : qList[+v];
    if (!q) { ["qkR", "qkPga", "qkMmi", "qkFelt"].forEach((id) => ($(id).textContent = "–"));
      $("qkOut").innerHTML = "<p class='muted'>" + (env.data ? "Tidak ada gempa dalam rentang data." : "Menunggu data USGS…") + "</p>"; drawQuakeGeo(null); return; }
    $("qkR").textContent = fmt(q.R) + " km";
    $("qkPga").innerHTML = fmt(q.pga, q.pga < 10 ? 2 : 1) + " gal <small>(" + fmt(q.pga / 980.665, 4) + " g)</small>";
    $("qkMmi").innerHTML = "<span style='color:" + MMI_COL(q.I) + "'>" + ROM[q.iR] + "</span> <small>(" + fmt(q.I, 1) + ")</small>";
    $("qkFelt").textContent = FELT[q.iR];
    // ringkasan seluruh kejadian
    const cls = (arr, f, labels) => labels.map((l, i) => [l, arr.filter((x) => f(x) === i).length]);
    const mag = cls(qList, (x) => x.M < 4 ? 0 : x.M < 5 ? 1 : x.M < 6 ? 2 : 3, ["M 3–4", "M 4–5", "M 5–6", "M ≥ 6"]);
    const dep = cls(qList, (x) => x.dep < 70 ? 0 : x.dep < 300 ? 1 : 2, ["Dangkal < 70 km", "Menengah 70–300 km", "Dalam > 300 km"]);
    const bars = (rows, cols) => rows.map(([k, n], i) => "<div class='kv'><span>" + k + "</span><b>" + n + "</b></div><div class='bar'><i style='width:" +
      (qList.length ? Math.max(2, n / qList.length * 100) : 0) + "%;background:" + cols[i] + "'></i></div>").join("");
    const N = recs.map(floors), ta = [N.filter((n) => n <= 5).length, N.filter((n) => n > 5 && n <= 12).length, N.filter((n) => n > 12).length];
    $("qkOut").innerHTML = (qList.length ? "<h3>5 kejadian berdampak terbesar di KIPP</h3><table><tr><td class='muted'>Kejadian</td><td class='muted'>PGA · MMI</td></tr>" +
      qList.slice(0, 5).map((x, i) => "<tr class='qrow' data-i='" + qList.indexOf(x) + "'><td>M" + x.M.toFixed(1) + " · " + Math.round(x.epi) + " km · " + Math.round(x.dep) +
        " km dlm</td><td>" + fmt(x.pga, 2) + " gal · <span style='color:" + MMI_COL(x.I) + "'>" + ROM[x.iR] + "</span></td></tr>").join("") + "</table>" +
      "<h3>Sebaran magnitudo (" + qList.length + " kejadian)</h3>" + bars(mag, ["#38bdf8", "#facc15", "#fb923c", "#ef4444"]) +
      "<h3>Sebaran kedalaman</h3>" + bars(dep, ["#ef4444", "#fb923c", "#facc15"]) : "") +
      "<h3>Periode getar bangunan KIPP (T<sub>a</sub> = 0,1·N)</h3><div class='status three'>" +
      "<div style='background:#38bdf822;color:#7dd3fc'><b>" + ta[0] + "</b>≤ 5 lantai<br>T<sub>a</sub> ≤ 0,5 s</div>" +
      "<div style='background:#fbbf2422;color:#fbbf24'><b>" + ta[1] + "</b>6–12 lantai<br>0,6–1,2 s</div>" +
      "<div style='background:#fb923c22;color:#fb923c'><b>" + ta[2] + "</b>&gt; 12 lantai<br>rumus tak berlaku</div></div>";
    document.querySelectorAll("#qkOut .qrow").forEach((tr) => (tr.onclick = () => { $("qkSel").value = tr.dataset.i; refreshQuake(); }));
    drawQuakeGeo(v === "custom" ? null : q);
  }
  $("qkSel").onchange = refreshQuake;
  ["qkM", "qkD", "qkZ"].forEach((id) => ($(id).oninput = refreshQuake));
  bind("qkRings", (on) => { refreshQuake(); if (on) $("qkView").click(); });
  window.__quakeShake = () => qList[0] || null;
  refreshQuake();

  // ---------- Tab Data: kualitas & metadata ----------
  try {
    const q = await (await fetch(cfg.data.quality)).json(), D = cfg.dataInfo;
    const row = (k, v) => "<tr><td>" + k + "</td><td>" + v + "</td></tr>";
    const cls = D.classes.map((c) => "<div class='kv'><span>" + c[0] + "</span><b>" + fmt(c[1], 2) + "%</b></div><div class='bar'><i style='width:" +
      Math.max(0.5, c[1]) + "%;background:" + c[2] + "'></i></div>").join("");
    const nM = recs.filter((r) => (r.p.asal || "").startsWith("digitasi")).length;
    $("dataBody").innerHTML =
      "<h3>Point cloud mentah (LiDAR 25 cm)</h3><table class='dtab'>" + row("Jumlah titik", fmt(D.points)) + row("Format", D.format) +
      row("CRS", "WGS 84 / UTM 50S (EPSG:32750)") + row("Kerapatan (header)", fmt(D.density, 2) + " titik/m²") + row("Spasi titik rata-rata", fmt(D.spacing, 3) + " m") +
      row("Rentang Z", D.zrange) + row("Luas AOI", fmt(q.aoi_ha, 1) + " ha") + row("Area tanpa data", fmt(q.gap_ha, 1) + " ha (" + fmt(q.gap_pct, 2) + "%)") +
      row("Blok 10 m cakupan &lt; 50%", fmt(q.cov_lt50_pct_area, 2) + "% AOI") + row("Referensi tinggi", "tidak ada di header → orthometrik (uji silang)") + "</table>" +
      "<h3>Klasifikasi (Global Mapper, v2)</h3>" + cls +
      "<h3>Model elevasi (dalam AOI)</h3><table class='dtab'>" + row("DTM 1 m (TIN, ground)", fmt(q.dtm[0], 1) + " … " + fmt(q.dtm[1], 1) + " m (μ " + fmt(q.dtm[2], 1) + ")") +
      row("DSM 0,5 m (maks, tanpa noise)", fmt(q.dsm[0], 1) + " … " + fmt(q.dsm[1], 1) + " m (μ " + fmt(q.dsm[2], 1) + ")") +
      row("nDSM (DSM − DTM)", fmt(q.ndsm[0], 1) + " … " + fmt(q.ndsm[1], 1) + " m (μ " + fmt(q.ndsm[2], 1) + ")") +
      row("Terrain di web", "DTM diresample ±5 m") + "</table>" +
      "<h3>Validasi</h3><table class='dtab'>" + D.validation.map((v) => row(v[0], v[1])).join("") +
      row("Bangunan", recs.length + " gedung (" + nM + " digitasi manual, " + (recs.length - nM) + " otomatis LiDAR), " +
        recs.reduce((a, r) => a + r.parts.length, 0) + " bagian") + "</table>";
  } catch (e) { $("dataBody").innerHTML = "<p class='note'>Data kualitas tidak dimuat.</p>"; console.warn(e); }

  status("DTM " + (dtm ? "aktif" : "–") + " · API live");
  window.DT = { viewer, env, recs, heightAt };
})();
