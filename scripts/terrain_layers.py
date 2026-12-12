"""Turunkan layer analisis dari DTM (UTM 50S): hillshade, slope, statistik.

Rumus
- Gradien dz/dx, dz/dy: operator 3x3 Horn (1981), sama seperti GDAL gdaldem.
    dz/dx = ((c + 2f + i) - (a + 2d + g)) / (8 * dx)
    dz/dy = ((g + 2h + i) - (a + 2b + c)) / (8 * dy)
- Slope (derajat) = atan( sqrt((dz/dx)^2 + (dz/dy)^2) )
- Hillshade = 255 * [cos(zenith)cos(slope) + sin(zenith)sin(slope)cos(azimuth_math - aspect)]
  dengan azimuth matahari 315°, altitude 45° (Burrough & McDonnell, 1998; dokumentasi
  "How Hillshade works", Esri ArcGIS Pro).

Referensi
- Horn, B.K.P. (1981). Hill shading and the reflectance map. Proceedings of the IEEE 69(1), 14-47.
- Burrough, P.A., McDonnell, R.A. (1998). Principles of Geographical Information Systems.
  Oxford University Press, hlm. 190.

Output PNG di-resample ke grid lon/lat (batas AOI) agar bisa dipasang sebagai
SingleTileImageryProvider di Cesium. Kelas slope mengikuti klasifikasi kemiringan
lereng Van Zuidam (1985): 0-2, 2-7, 7-15, 15-30, 30-70, >70 persen.
- Van Zuidam, R.A. (1985). Aerial Photo-Interpretation in Terrain Analysis and
  Geomorphologic Mapping. Smits Publishers, The Hague.

Pemakaian: python terrain_layers.py dtm_utm.tif outdir --bounds W S E N [--size 2048]
"""
import argparse
import json
import os
import numpy as np
from PIL import Image
from geo import read_geotiff, utm_to_wgs84


def horn(z, dx, dy):
    p = np.pad(z, 1, mode="edge")
    a, b, c = p[:-2, :-2], p[:-2, 1:-1], p[:-2, 2:]
    d, f = p[1:-1, :-2], p[1:-1, 2:]
    g, h, i = p[2:, :-2], p[2:, 1:-1], p[2:, 2:]
    dzdx = ((c + 2 * f + i) - (a + 2 * d + g)) / (8 * dx)
    dzdy = ((g + 2 * h + i) - (a + 2 * b + c)) / (8 * dy)  # baris bertambah ke selatan
    return dzdx, dzdy


def hillshade(dzdx, dzdy, az=315.0, alt=45.0):
    zen = np.radians(90 - alt)
    azm = np.radians((360.0 - az + 90.0) % 360.0)
    slope = np.arctan(np.hypot(dzdx, dzdy))
    # aspek dalam konvensi Burrough & McDonnell (dzdy positif = utara)
    aspect = np.arctan2(-dzdy, -dzdx)
    hs = np.cos(zen) * np.cos(slope) + np.sin(zen) * np.sin(slope) * np.cos(azm - aspect)
    return np.clip(hs, 0, 1) * 255


VZ = [(2, (69, 117, 180)), (7, (145, 191, 219)), (15, (224, 243, 248)),
      (30, (254, 224, 144)), (70, (252, 141, 89)), (1e9, (215, 48, 39))]
VZ_LABEL = ["0–2% datar", "2–7% landai", "7–15% miring", "15–30% agak curam",
            "30–70% curam", ">70% sangat curam"]


def to_lonlat_grid(arr, tr, bounds, size):
    """Resample raster UTM ke grid lon/lat reguler (nearest) memakai affine hasil fit."""
    W, S, E, N = bounds
    # fit affine UTM -> lon/lat dari grid titik sampel (TM hampir linear dalam 3 km)
    xs = np.linspace(tr["x0"], tr["x0"] + tr["w"] * tr["dx"], 5)
    ys = np.linspace(tr["y0"] - tr["h"] * tr["dy"], tr["y0"], 5)
    P, L = [], []
    for x in xs:
        for y in ys:
            P.append([x, y, 1]); L.append(utm_to_wgs84(x, y))
    A, *_ = np.linalg.lstsq(np.array(P), np.array(L), rcond=None)  # lonlat = P @ A
    # invers affine: [x,y] = inv(A2) @ ([lon,lat] - t)
    A2, t = A[:2, :].T, A[2, :]
    inv = np.linalg.inv(A2)
    hgt = int(size * (N - S) / (E - W))
    lon = np.linspace(W, E, size, endpoint=False) + (E - W) / size / 2
    lat = np.linspace(N, S, hgt, endpoint=False) - (N - S) / hgt / 2
    LL = np.stack(np.meshgrid(lon, lat), -1) - t
    XY = LL @ inv.T
    col = ((XY[..., 0] - tr["x0"]) / tr["dx"]).astype(int)
    row = ((tr["y0"] - XY[..., 1]) / tr["dy"]).astype(int)
    ok = (col >= 0) & (col < tr["w"]) & (row >= 0) & (row < tr["h"])
    out = np.full(col.shape + arr.shape[2:], np.nan if arr.dtype.kind == "f" else 0, dtype=arr.dtype)
    out[ok] = arr[row[ok], col[ok]]
    return out, ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dtm"); ap.add_argument("outdir")
    ap.add_argument("--bounds", nargs=4, type=float, required=True)
    ap.add_argument("--size", type=int, default=2048)
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)

    z, tr = read_geotiff(a.dtm)
    valid = np.isfinite(z)
    zf = np.where(valid, z, np.nanmean(z))
    dzdx, dzdy = horn(zf, tr["dx"], tr["dy"])
    slope_deg = np.degrees(np.arctan(np.hypot(dzdx, dzdy)))
    slope_pct = np.hypot(dzdx, dzdy) * 100
    hs = hillshade(dzdx, dzdy)

    # Hillshade PNG (abu-abu, alpha di luar data)
    hs_ll, ok = to_lonlat_grid(np.where(valid, hs, np.nan), tr, a.bounds, a.size)
    m = ok & np.isfinite(hs_ll)
    rgba = np.zeros(hs_ll.shape + (4,), np.uint8)
    g = np.nan_to_num(hs_ll).astype(np.uint8)
    rgba[..., 0] = rgba[..., 1] = rgba[..., 2] = g; rgba[..., 3] = np.where(m, 255, 0)
    Image.fromarray(rgba).save(os.path.join(a.outdir, "hillshade.png"), optimize=True)

    # Slope PNG (kelas Van Zuidam)
    cls = np.zeros(slope_pct.shape, np.uint8)
    lo = -1
    for k, (hi, _) in enumerate(VZ):
        cls[(slope_pct > lo) & (slope_pct <= hi)] = k + 1; lo = hi
    cls[~valid] = 0
    cls_ll, ok = to_lonlat_grid(cls, tr, a.bounds, a.size)
    rgba = np.zeros(cls_ll.shape + (4,), np.uint8)
    for k, (_, col) in enumerate(VZ):
        sel = cls_ll == k + 1
        rgba[sel, :3] = col; rgba[sel, 3] = 255
    Image.fromarray(rgba).save(os.path.join(a.outdir, "slope.png"), optimize=True)

    # Statistik untuk laporan
    px_area = tr["dx"] * tr["dy"]
    stats = {
        "dtm_min": float(np.nanmin(z)), "dtm_max": float(np.nanmax(z)), "dtm_mean": float(np.nanmean(z)),
        "slope_mean_deg": float(slope_deg[valid].mean()),
        "slope_classes_vanzuidam": {VZ_LABEL[k]: round(float((cls == k + 1).sum() * px_area / 1e4), 2)
                                    for k in range(len(VZ))},
        "unit_slope_classes": "hektar",
        "pixel_size_m": [tr["dx"], tr["dy"]], "valid_pixels": int(valid.sum())}
    json.dump(stats, open(os.path.join(a.outdir, "terrain_stats.json"), "w"), indent=2, ensure_ascii=False)
    print(json.dumps(stats, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
