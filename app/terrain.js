// Terrain provider Cesium yang membaca DTM GeoTIFF (EPSG:4326) hasil olahan sendiri.
// Setiap tile diisi heightmap 65x65 hasil interpolasi bilinear dari DTM,
// sehingga tidak perlu server terrain atau akun Cesium ion.
(function () {
  const SIZE = 65;

  class DtmTerrainProvider {
    constructor(raster, opts) {
      this._r = raster; // {data, width, height, west, south, east, north, nodata}
      this._offset = opts.heightOffset || 0;
      this._tilingScheme = new Cesium.GeographicTilingScheme();
      this._errorEvent = new Cesium.Event();
      this._credit = new Cesium.Credit("DTM: olahan LiDAR KIPP IKN");
      this._levelZeroError = Cesium.TerrainProvider.getEstimatedLevelZeroGeometricErrorForAHeightmap(
        this._tilingScheme.ellipsoid, SIZE, this._tilingScheme.getNumberOfXTilesAtLevel(0));
      this._fill = raster.mean;
    }
    get tilingScheme() { return this._tilingScheme; }
    get errorEvent() { return this._errorEvent; }
    get credit() { return this._credit; }
    get hasWaterMask() { return false; }
    get hasVertexNormals() { return false; }
    get availability() { return undefined; }
    get ready() { return true; }
    get readyPromise() { return Promise.resolve(true); }

    getLevelMaximumGeometricError(level) { return this._levelZeroError / (1 << level); }
    getTileDataAvailable() { return true; }
    loadTileDataAvailability() { return undefined; }

    // Tinggi pada lon/lat (derajat), bilinear, koordinat di luar raster di-clamp ke tepi
    sample(lon, lat) {
      const r = this._r;
      let px = (lon - r.west) / (r.east - r.west) * r.width - 0.5;
      let py = (r.north - lat) / (r.north - r.south) * r.height - 0.5;
      px = Math.min(Math.max(px, 0), r.width - 1);
      py = Math.min(Math.max(py, 0), r.height - 1);
      const x0 = Math.floor(px), y0 = Math.floor(py);
      const x1 = Math.min(x0 + 1, r.width - 1), y1 = Math.min(y0 + 1, r.height - 1);
      const fx = px - x0, fy = py - y0;
      const v = (x, y) => {
        const z = r.data[y * r.width + x];
        return (z === r.nodata || !isFinite(z) || z < -1000) ? this._fill : z;
      };
      const z = v(x0, y0) * (1 - fx) * (1 - fy) + v(x1, y0) * fx * (1 - fy) +
                v(x0, y1) * (1 - fx) * fy + v(x1, y1) * fx * fy;
      return z + this._offset;
    }

    requestTileGeometry(x, y, level) {
      const rect = this._tilingScheme.tileXYToRectangle(x, y, level);
      const w = Cesium.Math.toDegrees(rect.west), e = Cesium.Math.toDegrees(rect.east);
      const n = Cesium.Math.toDegrees(rect.north), s = Cesium.Math.toDegrees(rect.south);
      const buf = new Float32Array(SIZE * SIZE);
      for (let j = 0; j < SIZE; j++) {
        const lat = n - (n - s) * j / (SIZE - 1);
        for (let i = 0; i < SIZE; i++) {
          buf[j * SIZE + i] = this.sample(w + (e - w) * i / (SIZE - 1), lat);
        }
      }
      return Promise.resolve(new Cesium.HeightmapTerrainData({
        buffer: buf, width: SIZE, height: SIZE,
        childTileMask: level < 22 ? 15 : 0
      }));
    }
  }

  // Muat GeoTIFF dan kembalikan provider beserta raster (raster dipakai juga untuk analisis)
  window.loadDtmTerrain = async function (url, opts) {
    // Baca utuh (fetch + ArrayBuffer): server statis sederhana (python -m http.server)
    // tidak mendukung HTTP Range yang dipakai GeoTIFF.fromUrl.
    const resp = await fetch(url);
    if (!resp.ok) throw new Error("DTM tidak ditemukan: HTTP " + resp.status);
    const tiff = await GeoTIFF.fromArrayBuffer(await resp.arrayBuffer());
    const img = await tiff.getImage();
    const [west, south, east, north] = img.getBoundingBox();
    const data = (await img.readRasters({ interleave: true }));
    const nodata = img.getGDALNoData();
    let sum = 0, cnt = 0, min = Infinity, max = -Infinity;
    for (let k = 0; k < data.length; k++) {
      const z = data[k];
      if (z === nodata || !isFinite(z) || z < -1000) continue;
      sum += z; cnt++; if (z < min) min = z; if (z > max) max = z;
    }
    const raster = { data, width: img.getWidth(), height: img.getHeight(),
      west, south, east, north, nodata, mean: sum / cnt, min, max };
    return { provider: new DtmTerrainProvider(raster, opts), raster };
  };
})();
