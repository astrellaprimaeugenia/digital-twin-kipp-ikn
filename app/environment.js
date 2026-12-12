// Data lingkungan dinamis (Tahap D)
// Sumber 1: Open-Meteo Forecast API     -> cuaca di pusat AOI
// Sumber 2: Open-Meteo Air Quality API  -> PM2.5, PM10, CO, NO2, O3, US AQI
// Sumber 3: USGS Earthquake Catalog (FDSN Event API) -> gempa di sekitar IKN (magnitudo, kedalaman, lokasi)
(function () {
  const TZ = "Asia/Makassar"; // WITA (UTC+8)

  // Kategori US AQI (U.S. EPA, AirNow "AQI Basics")
  const AQI = [
    { max: 50, name: "Baik", color: "#22c55e" }, { max: 100, name: "Sedang", color: "#eab308" },
    { max: 150, name: "Tidak sehat (sensitif)", color: "#f97316" }, { max: 200, name: "Tidak sehat", color: "#ef4444" },
    { max: 300, name: "Sangat tidak sehat", color: "#a855f7" }, { max: Infinity, name: "Berbahaya", color: "#7f1d1d" }];
  const aqiCat = (v) => AQI.find((c) => v <= c.max) || AQI[0];
  // Kode cuaca WMO (dipakai Open-Meteo)
  const WMO = { 0: ["Cerah", "☀️"], 1: ["Cerah berawan", "🌤️"], 2: ["Berawan sebagian", "⛅"], 3: ["Berawan", "☁️"],
    45: ["Kabut", "🌫️"], 48: ["Kabut", "🌫️"], 51: ["Gerimis ringan", "🌦️"], 53: ["Gerimis", "🌦️"], 55: ["Gerimis lebat", "🌧️"],
    61: ["Hujan ringan", "🌦️"], 63: ["Hujan sedang", "🌧️"], 65: ["Hujan lebat", "🌧️"], 80: ["Hujan lokal ringan", "🌦️"],
    81: ["Hujan lokal sedang", "🌧️"], 82: ["Hujan lokal lebat", "⛈️"], 95: ["Badai petir", "⛈️"], 96: ["Badai petir", "⛈️"], 99: ["Badai petir", "⛈️"] };
  const wmo = (c) => WMO[c] || ["–", "🌡️"];
  const compass = (deg) => ["U", "TL", "T", "TG", "S", "BD", "B", "BL"][Math.round(deg / 45) % 8];

  async function getJson(url) {
    const r = await fetch(url);
    if (!r.ok) throw new Error(url.split("?")[0] + " → HTTP " + r.status);
    return r.json();
  }

  const BACK = 24, LEN = 72;   // 24 jam lalu s.d. 48 jam ke depan

  class EnvironmentLayer {
    constructor(viewer, cfg, heightAt) {
      this.v = viewer; this.cfg = cfg; this.heightAt = heightAt;
      this.ds = new Cesium.CustomDataSource("environment"); viewer.dataSources.add(this.ds);
      this.rows = []; this.nowIdx = BACK; this.idx = BACK; this.count = 0;
      this.show = { stations: true, quakes: true };
      this.onUpdate = null; this.nextAt = null;
    }

    async fetchAll() {
      const st = this.cfg.stations, tz = "&timezone=" + encodeURIComponent(TZ);
      const lat = st.map((s) => s.lat).join(","), lon = st.map((s) => s.lon).join(",");
      const w = "https://api.open-meteo.com/v1/forecast?latitude=" + lat + "&longitude=" + lon +
        "&current=temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,cloud_cover," +
        "wind_speed_10m,wind_direction_10m,wind_gusts_10m" +
        "&hourly=temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m,wind_direction_10m" +
        "&wind_speed_unit=kmh&past_days=1&forecast_days=3" + tz;
      const c = this.cfg.center;
      const a = "https://air-quality-api.open-meteo.com/v1/air-quality?latitude=" + c.lat + "&longitude=" + c.lon +
        "&current=us_aqi,pm2_5,pm10,carbon_monoxide,nitrogen_dioxide,ozone&hourly=pm2_5,us_aqi&past_days=1&forecast_days=3" + tz;
      const q = this.cfg.quakes, since = new Date(Date.now() - q.days * 864e5).toISOString().slice(0, 10);
      const g = "https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson&latitude=" + c.lat + "&longitude=" + c.lon +
        "&maxradiuskm=" + q.radiusKm + "&minmagnitude=" + q.minMag + "&starttime=" + since + "&orderby=time";
      const jobs = [getJson(w), getJson(a), getJson(g)];
      const r = await Promise.allSettled(jobs);
      const wx = r[0].status === "fulfilled" ? r[0].value : null;
      return { stations: wx ? (Array.isArray(wx) ? wx : [wx]) : null,
        air: r[1].status === "fulfilled" ? r[1].value : null,
        quakes: r[2].status === "fulfilled" ? r[2].value.features : null,
        errors: r.filter((x) => x.status === "rejected").map((x) => String(x.reason.message)) };
    }

    async refresh() {
      const d = await this.fetchAll();
      this.data = d; this.count++;
      this.rows = [];
      if (d.stations) {
        const w0 = d.stations[0], h = w0.hourly, ah = d.air ? d.air.hourly : null;
        const now = w0.current.time.slice(0, 13);
        const i0 = Math.max(0, h.time.findIndex((t) => t.slice(0, 13) === now) - BACK);
        for (let i = i0; i < Math.min(i0 + LEN, h.time.length); i++) {
          const j = ah ? ah.time.indexOf(h.time[i]) : -1;
          this.rows.push({ time: h.time[i], temperature_2m: h.temperature_2m[i], relative_humidity_2m: h.relative_humidity_2m[i],
            precipitation: h.precipitation[i], weather_code: h.weather_code[i], wind_speed_10m: h.wind_speed_10m[i],
            wind_direction_10m: h.wind_direction_10m[i], pm2_5: j >= 0 ? ah.pm2_5[j] : null, us_aqi: j >= 0 ? ah.us_aqi[j] : null,
            st: d.stations.map((s) => ({ t: s.hourly.temperature_2m[i], ws: s.hourly.wind_speed_10m[i], wd: s.hourly.wind_direction_10m[i],
              p: s.hourly.precipitation[i] })) });
        }
        this.nowIdx = Math.max(0, this.rows.findIndex((r) => r.time.slice(0, 13) === now));
      }
      if (this.count === 1) this.idx = this.nowIdx;
      this.nextAt = Date.now() + this.cfg.api.refreshMinutes * 60000;
      this.renderPanel(); this.renderChart(); this.setHour(this.idx);
      if (d.errors.length) console.warn("API:", d.errors);
      return d;
    }

    start() {
      const run = () => this.refresh().catch((e) => console.error(e));
      run(); setInterval(run, this.cfg.api.refreshMinutes * 60000);
      setInterval(() => {     // hitung mundur pembaruan berikutnya
        if (!this.nextAt) return;
        const s = Math.max(0, Math.round((this.nextAt - Date.now()) / 1000));
        document.getElementById("envNext").textContent = Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
      }, 1000);
    }

    // Gempa terdekat dari pusat AOI; jarak lingkaran besar (rumus haversine, R bumi 6371 km)
    nearestQuake() {
      const qs = this.data && this.data.quakes; if (!qs || !qs.length) return null;
      const c = this.cfg.center, rad = Math.PI / 180;
      const km = (lon, lat) => { const a = Math.sin((lat - c.lat) * rad / 2) ** 2 + Math.cos(c.lat * rad) * Math.cos(lat * rad) * Math.sin((lon - c.lon) * rad / 2) ** 2;
        return 2 * 6371 * Math.asin(Math.sqrt(a)); };
      return qs.map((f) => ({ f, km: km(f.geometry.coordinates[0], f.geometry.coordinates[1]) })).sort((x, y) => x.km - y.km)[0];
    }

    // Akumulasi hujan prakiraan n jam ke depan (mm) dari stasiun pusat
    rainNext(n) {
      return this.rows.slice(this.nowIdx, this.nowIdx + n).reduce((a, r) => a + (r.precipitation || 0), 0);
    }

    renderPanel() {
      const d = this.data, $ = (id) => document.getElementById(id);
      const row = (k, v) => "<div class='kv'><span>" + k + "</span><b>" + v + "</b></div>";
      const w = d.stations && d.stations[0].current;
      $("wxCard").innerHTML = w ? "<div class='big'><span class='ico'>" + wmo(w.weather_code)[1] + "</span>" +
        w.temperature_2m.toFixed(1) + "°<small>" + wmo(w.weather_code)[0] + "</small></div>" +
        row("Terasa seperti", w.apparent_temperature.toFixed(1) + " °C") + row("Kelembapan", w.relative_humidity_2m + " %") +
        row("Curah hujan", w.precipitation.toFixed(1) + " mm") +
        row("Angin", w.wind_speed_10m.toFixed(1) + " km/j dari " + compass(w.wind_direction_10m)) +
        row("Hembusan maks.", w.wind_gusts_10m.toFixed(1) + " km/j") + row("Tutupan awan", w.cloud_cover + " %") +
        row("Hujan 24 jam ke depan", this.rainNext(24).toFixed(1) + " mm")
        : "<p class='muted'>API cuaca tidak merespons.</p>";
      const a = d.air && d.air.current;
      if (a) {
        const c = aqiCat(a.us_aqi), pos = Math.min(100, a.us_aqi / 3);
        $("aqCard").innerHTML = "<div class='big'>" + a.us_aqi + "<small>US AQI</small><em style='background:" + c.color + "'>" + c.name + "</em></div>" +
          "<div class='aqibar'><i style='left:" + pos + "%'></i></div>" +
          row("PM2.5", a.pm2_5.toFixed(1) + " µg/m³") + row("PM10", a.pm10.toFixed(1) + " µg/m³") +
          row("CO", Math.round(a.carbon_monoxide) + " µg/m³") + row("NO₂", a.nitrogen_dioxide.toFixed(1) + " µg/m³") +
          row("O₃", a.ozone.toFixed(1) + " µg/m³");
      } else $("aqCard").innerHTML = "<p class='muted'>API kualitas udara tidak merespons.</p>";
      const qs = d.quakes, qc = this.cfg.quakes;
      if (qs) {
        const near = this.nearestQuake(), big = qs.reduce((m, f) => (!m || f.properties.mag > m.properties.mag ? f : m), null);
        const when = (t) => new Date(t).toLocaleDateString("id-ID", { day: "2-digit", month: "short", timeZone: TZ });
        $("qkCard").innerHTML = "<div class='big'>" + qs.length + "<small>gempa M ≥ " + qc.minMag + " · " + qc.days + " hari · radius " + qc.radiusKm + " km</small></div>" +
          (qs.length ? row("Terbesar", "M" + big.properties.mag.toFixed(1) + " · " + when(big.properties.time)) +
            row("Terdekat", "M" + near.f.properties.mag.toFixed(1) + " · " + Math.round(near.km) + " km") +
            qs.slice(0, 3).map((f) => "<div class='kv'><span>" + when(f.properties.time) + " · M" + f.properties.mag.toFixed(1) + "</span><b>" +
              f.properties.place.replace(", Indonesia", "") + "</b></div>").join("")
            : "<p class='muted'>Tidak ada gempa tercatat pada rentang ini.</p>");
      } else $("qkCard").innerHTML = "<p class='muted'>API gempa USGS tidak merespons.</p>";
      $("envUpdated").textContent = new Date().toLocaleTimeString("id-ID", { timeZone: TZ }) + " WITA";
      $("envCount").textContent = this.count;
    }

    // Indikator 3D untuk jam terpilih
    render3D() {
      const E = this.ds.entities; E.removeAll();
      const r = this.rows[this.idx]; if (!r) return;
      const ex = this.v.scene.verticalExaggeration || 1, b = this.cfg.bounds;
      if (this.show.stations) this.cfg.stations.forEach((s, k) => {
        const v = r.st[k]; if (!v) return;
        const g = this.heightAt(s.lon, s.lat) * ex;
        E.add({ position: Cesium.Cartesian3.fromDegrees(s.lon, s.lat, g + 95),
          point: { pixelSize: 11, color: Cesium.Color.fromCssColorString("#22c55e"), outlineColor: Cesium.Color.WHITE, outlineWidth: 2,
            disableDepthTestDistance: Number.POSITIVE_INFINITY },
          label: { text: s.nama + "\n" + v.t.toFixed(1) + "°C · " + v.ws.toFixed(1) + " km/j " + compass(v.wd) + (v.p > 0 ? " · hujan " + v.p.toFixed(1) + " mm" : "") +
              (k === 0 && r.pm2_5 != null ? "\nPM2.5 " + r.pm2_5.toFixed(1) + " µg/m³ · AQI " + r.us_aqi + " (" + aqiCat(r.us_aqi).name + ")" : "") +
              (k === 0 && this.nearestQuake() ? "\nGempa terdekat: M" + this.nearestQuake().f.properties.mag.toFixed(1) + ", " + Math.round(this.nearestQuake().km) + " km" : ""),
            font: "600 14px Plus Jakarta Sans, Segoe UI, sans-serif", fillColor: Cesium.Color.WHITE, showBackground: true,
            backgroundColor: Cesium.Color.fromCssColorString("#0b111de6"), backgroundPadding: new Cesium.Cartesian2(9, 6),
            pixelOffset: new Cesium.Cartesian2(0, -16), verticalOrigin: Cesium.VerticalOrigin.BOTTOM,
            disableDepthTestDistance: Number.POSITIVE_INFINITY, scaleByDistance: new Cesium.NearFarScalar(800, 1, 9000, 0.6) } });
        E.add({ polyline: { positions: Cesium.Cartesian3.fromDegreesArrayHeights([s.lon, s.lat, g, s.lon, s.lat, g + 90]),
          width: 2, material: Cesium.Color.WHITE.withAlpha(0.8) } });
        // panah angin: menuju arah angin bertiup (arah datang + 180°), panjang ∝ kecepatan
        const rad = Cesium.Math.toRadians((v.wd + 180) % 360), L = 120 + v.ws * 35;
        const dLat = L * Math.cos(rad) / 111320, dLon = L * Math.sin(rad) / (111320 * Math.cos(Cesium.Math.toRadians(s.lat)));
        E.add({ polyline: { positions: Cesium.Cartesian3.fromDegreesArrayHeights([s.lon, s.lat, g + 90, s.lon + dLon, s.lat + dLat, g + 90]),
          width: 16, material: new Cesium.PolylineArrowMaterialProperty(Cesium.Color.fromCssColorString("#38bdf8")) } });
      });
      // Episentrum gempa USGS: ukuran ∝ magnitudo, warna menurut kedalaman (dangkal < 70 km merah, menengah < 300 km oranye, dalam kuning)
      if (this.show.quakes && this.data.quakes) this.data.quakes.forEach((f) => {
        const [lon, lat, dep] = f.geometry.coordinates, m = f.properties.mag;
        const col = dep < 70 ? "#ef4444" : dep < 300 ? "#f97316" : "#facc15";
        E.add({ name: "Gempa M" + m.toFixed(1), position: Cesium.Cartesian3.fromDegrees(lon, lat, 0),
          point: { pixelSize: 8 + (m - 3) * 6, color: Cesium.Color.fromCssColorString(col).withAlpha(0.85), outlineColor: Cesium.Color.WHITE,
            outlineWidth: 1.5, disableDepthTestDistance: Number.POSITIVE_INFINITY },
          label: { text: "M" + m.toFixed(1) + " · " + Math.round(dep) + " km", font: "600 13px Plus Jakarta Sans, Segoe UI, sans-serif", fillColor: Cesium.Color.WHITE,
            showBackground: true, backgroundColor: Cesium.Color.fromCssColorString("#0b111dcc"), pixelOffset: new Cesium.Cartesian2(0, -18),
            disableDepthTestDistance: Number.POSITIVE_INFINITY, distanceDisplayCondition: new Cesium.DistanceDisplayCondition(0, 4.0e6) } });
      });
      this.v.scene.requestRender();
    }

    setHour(i) {
      if (!this.rows.length) return;
      this.idx = Math.max(0, Math.min(this.rows.length - 1, i));
      const r = this.rows[this.idx], rel = this.idx - this.nowIdx;
      document.getElementById("timeSlider").max = this.rows.length - 1;
      document.getElementById("timeSlider").value = this.idx;
      document.getElementById("timeInfo").innerHTML = "<b>" + r.time.replace("T", " ") + " WITA</b> " +
        (rel === 0 ? "(sekarang)" : "(" + (rel > 0 ? "+" : "") + rel + " jam)") + "<br>" + r.temperature_2m.toFixed(1) + " °C · hujan " +
        r.precipitation.toFixed(1) + " mm" + (r.pm2_5 != null ? " · PM2.5 " + r.pm2_5.toFixed(1) : "");
      this.render3D();
      if (this.chart) this.chart.update("none");
      if (this.onUpdate) this.onUpdate(r);
    }

    renderChart() {
      if (!this.rows.length) return;
      const self = this, R = this.rows, key = document.getElementById("trendParam").value;
      const cursor = { id: "cursor", afterDatasetsDraw(c) {
        const x = c.scales.x.getPixelForValue(self.idx), y = c.chartArea, ctx = c.ctx;
        ctx.save(); ctx.strokeStyle = "#fbbf24"; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(x, y.top); ctx.lineTo(x, y.bottom); ctx.stroke(); ctx.restore(); } };
      if (this.chart) this.chart.destroy();
      this.chart = new Chart(document.getElementById("trendChart"), {
        type: key === "precipitation" ? "bar" : "line",
        data: { labels: R.map((r) => r.time.slice(8, 10) + "/" + r.time.slice(5, 7) + " " + r.time.slice(11, 13) + "h"),
          datasets: [{ data: R.map((r) => r[key]), borderColor: "#38bdf8", backgroundColor: "#38bdf855", fill: key !== "precipitation",
            pointRadius: 0, tension: 0.35 }] },
        options: { animation: false, maintainAspectRatio: false, plugins: { legend: { display: false } },
          onClick: (e, els, c) => { const i = c.scales.x.getValueForPixel(e.x); if (i >= 0) self.setHour(Math.round(i)); },
          scales: { x: { ticks: { color: "#94a3b8", maxTicksLimit: 4, maxRotation: 0, font: { size: 12 } }, grid: { color: "#ffffff0d" } },
                    y: { ticks: { color: "#94a3b8", font: { size: 12 } }, grid: { color: "#ffffff0d" } } } },
        plugins: [cursor] });
    }
  }

  window.EnvironmentLayer = EnvironmentLayer;
  window.aqiCat = aqiCat;
})();
