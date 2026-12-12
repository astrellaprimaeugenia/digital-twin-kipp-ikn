"""Siapkan data web untuk aplikasi Cesium dari hasil olahan Global Mapper.

Output ke folder app/data:
- dtm_wgs84.tif       : DTM (tinggi orthometrik, m) di grid lon/lat EPSG:4326, nodata -9999
- dtm_aoi_utm.tif     : DTM UTM yang di-mask ke poligon AOI (input terrain_layers.py)
- aoi.geojson         : batas AOI (lon/lat)
- contours.geojson    : kontur interval 5 m (indeks tiap 25 m), dari DTM ter-mask AOI
- ortho/{z}/{x}/{y}.webp : tile XYZ Web Mercator (EPSG:3857) orthophoto, latar transparan

Proyeksi: UTM -> lon/lat memakai geo.utm_to_wgs84 (Snyder, 1987). Untuk resampling grid,
dipakai transformasi affine yang di-fit dari 25 titik UTM->lon/lat; dalam area ±3 km
galatnya < 1 cm sehingga cukup untuk resampling nearest/bilinear.
Rumus tile Web Mercator mengikuti skema "slippy map" OpenStreetMap:
  n = 2^z; x = floor((lon + 180) / 360 * n); y = floor((1 - asinh(tan(lat)) / pi) / 2 * n)
"""
import argparse
import json
import math
import os
import struct
import numpy as np
import tifffile
from PIL import Image
from scipy import ndimage as ndi
from skimage import measure
from geo import read_geotiff, polygon_mask, utm_to_wgs84

Image.MAX_IMAGE_PIXELS = None


def read_aoi(shp):
    b = open(shp, "rb").read()
    rl = struct.unpack(">i", b[104:108])[0] * 2
    rec = b[108:108 + rl]
    nparts, npts = struct.unpack("<2i", rec[36:44])
    return [struct.unpack("<2d", rec[44 + 4 * nparts + 16 * i:60 + 4 * nparts + 16 * i]) for i in range(npts)]


def fit_affine(x0, y0, x1, y1):
    """Affine UTM->lon/lat dan inversnya, di-fit pada grid 5x5 titik."""
    P, L = [], []
    for x in np.linspace(x0, x1, 5):
        for y in np.linspace(y0, y1, 5):
            P.append([x, y, 1]); L.append(utm_to_wgs84(x, y))
    A, *_ = np.linalg.lstsq(np.array(P), np.array(L), rcond=None)
    M, t = A[:2, :].T, A[2, :]
    inv = np.linalg.inv(M)
    to_ll = lambda x, y: (M @ np.vstack([x, y])).T + t
    to_utm = lambda lon, lat: (inv @ (np.vstack([lon, lat]) - t[:, None])).T
    return to_ll, to_utm


def write_geotiff(path, arr, x0, y0, dx, dy, epsg, nodata, compress=False):
    geographic = epsg == 4326
    keys = [1, 1, 0, 3,                      # versi 1.1.0, 3 GeoKey
            1024, 0, 1, 2 if geographic else 1,     # GTModelType
            1025, 0, 1, 1,                          # RasterPixelIsArea
            2048 if geographic else 3072, 0, 1, epsg]
    kw = {"compression": "zlib", "rowsperstrip": 64} if compress else {}
    tifffile.imwrite(path, arr.astype("float32"), **kw, extratags=[
        (33550, "d", 3, (dx, dy, 0.0)),
        (33922, "d", 6, (0.0, 0.0, 0.0, x0, y0, 0.0)),
        (34735, "H", len(keys), keys),
        (42113, "s", 0, str(nodata) + "\x00")])


def bilinear(arr, fr, fc):
    h, w = arr.shape
    r0 = np.clip(np.floor(fr).astype(int), 0, h - 1); c0 = np.clip(np.floor(fc).astype(int), 0, w - 1)
    r1 = np.clip(r0 + 1, 0, h - 1); c1 = np.clip(c0 + 1, 0, w - 1)
    ar, ac = np.clip(fr - r0, 0, 1), np.clip(fc - c0, 0, 1)
    return (arr[r0, c0] * (1 - ar) * (1 - ac) + arr[r0, c1] * (1 - ar) * ac +
            arr[r1, c0] * ar * (1 - ac) + arr[r1, c1] * ar * ac)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dtm"); ap.add_argument("ortho_jpg"); ap.add_argument("aoi_shp"); ap.add_argument("outdir")
    ap.add_argument("--ortho-x0", type=float, required=True, help="pojok kiri atas ortho (bukan pusat piksel)")
    ap.add_argument("--ortho-y0", type=float, required=True)
    ap.add_argument("--ortho-res", type=float, default=0.3)
    ap.add_argument("--zmin", type=int, default=14); ap.add_argument("--zmax", type=int, default=19)
    ap.add_argument("--interval", type=float, default=5.0)
    ap.add_argument("--dsm", help="DSM GeoTIFF; bila diberikan, ditulis juga work/dtm_aoi_cov_utm.tif "
                                  "(DTM dalam AOI yang tercakup titik LiDAR) untuk terrain_layers.py")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)

    aoi = read_aoi(a.aoi_shp)
    dtm, tr = read_geotiff(a.dtm)
    X0, Y1 = tr["x0"], tr["y0"]; X1, Y0 = X0 + tr["w"] * tr["dx"], Y1 - tr["h"] * tr["dy"]
    to_ll, to_utm = fit_affine(X0, Y0, X1, Y1)

    # AOI (lon/lat)
    ll = [[round(v, 8) for v in utm_to_wgs84(x, y)] for x, y in aoi]
    json.dump({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"nama": "AOI KIPP IKN"},
               "geometry": {"type": "Polygon", "coordinates": [ll]}}]}, open(os.path.join(a.outdir, "aoi.geojson"), "w"))
    W, S = min(p[0] for p in ll), min(p[1] for p in ll)
    E, N = max(p[0] for p in ll), max(p[1] for p in ll)
    print("AOI bounds (W S E N):", W, S, E, N)

    # DTM ter-mask AOI (UTM)
    m, (r0, r1, c0, c1) = polygon_mask(aoi, tr)
    inside = np.zeros(dtm.shape, bool); inside[r0:r1, c0:c1] = m
    dtm_aoi = np.where(inside, dtm, np.nan)
    os.makedirs(os.path.join(a.outdir, "..", "..", "work"), exist_ok=True)
    write_geotiff(os.path.join(a.outdir, "..", "..", "work", "dtm_aoi_utm.tif"), np.nan_to_num(dtm_aoi, nan=-9999),
                  X0, Y1, tr["dx"], tr["dy"], 32750, -9999)

    if a.dsm:
        dsm, t2 = read_geotiff(a.dsm)
        cov = ndi.binary_closing(np.isfinite(dsm), np.ones((9, 9)))  # tutup celah < 4,5 m
        ys = Y1 - (np.arange(tr["h"]) + 0.5) * tr["dy"]; xs = X0 + (np.arange(tr["w"]) + 0.5) * tr["dx"]
        rr = np.clip(((t2["y0"] - ys) / t2["dy"]).astype(int), 0, cov.shape[0] - 1)
        cc = np.clip(((xs - t2["x0"]) / t2["dx"]).astype(int), 0, cov.shape[1] - 1)
        c1 = cov[rr][:, cc]
        write_geotiff(os.path.join(a.outdir, "..", "..", "work", "dtm_aoi_cov_utm.tif"),
                      np.nan_to_num(np.where(c1, dtm_aoi, np.nan), nan=-9999), X0, Y1, tr["dx"], tr["dy"], 32750, -9999)

    # DTM lon/lat (~2 m) untuk terrain Cesium: seluruh bbox (TIN di luar AOI dibiarkan agar tepi mulus)
    step = 1.8e-5
    pad = 30 * step
    lons = np.arange(W - pad, E + pad, step) + step / 2
    lats = np.arange(N + pad, S - pad, -step) - step / 2
    LON, LAT = np.meshgrid(lons, lats)
    XY = to_utm(LON.ravel(), LAT.ravel())
    fc_ = (XY[:, 0] - X0) / tr["dx"] - 0.5; fr_ = (Y1 - XY[:, 1]) / tr["dy"] - 0.5
    z = bilinear(np.nan_to_num(dtm, nan=np.nan), fr_, fc_).reshape(LON.shape)
    # Isi celah di luar cakupan TIN dengan nilai tetangga terdekat agar terrain tidak bertebing
    bad = ~np.isfinite(z)
    if bad.any():
        idx = ndi.distance_transform_edt(bad, return_distances=False, return_indices=True)
        z = z[tuple(idx)]
    write_geotiff(os.path.join(a.outdir, "dtm_wgs84.tif"), z, W - pad, N + pad, step, step, 4326, -9999)
    print("dtm_wgs84:", z.shape, "valid", float((z > -9000).mean()))

    # Kontur (UTM -> lon/lat)
    zf = np.where(np.isfinite(dtm_aoi), dtm_aoi, -9999.0)
    lo = math.ceil(np.nanmin(dtm_aoi) / a.interval) * a.interval
    hi = math.floor(np.nanmax(dtm_aoi) / a.interval) * a.interval
    feats = []
    for lev in np.arange(lo, hi + a.interval / 2, a.interval):
        for c in measure.find_contours(zf, lev):
            if len(c) < 8:
                continue
            c = measure.approximate_polygon(c, 0.7)
            x = X0 + (c[:, 1] + 0.5) * tr["dx"]; y = Y1 - (c[:, 0] + 0.5) * tr["dy"]
            pts = to_ll(x, y)
            feats.append({"type": "Feature", "properties": {"elevasi": float(lev), "indeks": bool(lev % 25 == 0)},
                          "geometry": {"type": "LineString", "coordinates": np.round(pts, 7).tolist()}})
    json.dump({"type": "FeatureCollection", "features": feats}, open(os.path.join(a.outdir, "contours.geojson"), "w"))
    print("kontur:", len(feats), "garis, level", lo, "-", hi)

    # Tile orthophoto XYZ
    im = np.asarray(Image.open(a.ortho_jpg).convert("RGB"))
    H, Wd = im.shape[:2]
    white = (im.min(-1) > 245)
    n_tiles = 0
    for zl in range(a.zmin, a.zmax + 1):
        n = 2 ** zl
        tx0 = int((W + 180) / 360 * n); tx1 = int((E + 180) / 360 * n)
        ty0 = int((1 - math.asinh(math.tan(math.radians(N))) / math.pi) / 2 * n)
        ty1 = int((1 - math.asinh(math.tan(math.radians(S))) / math.pi) / 2 * n)
        for tx in range(tx0, tx1 + 1):
            for ty in range(ty0, ty1 + 1):
                px = (tx + (np.arange(256) + 0.5) / 256) / n * 360 - 180
                py = np.degrees(np.arctan(np.sinh(math.pi * (1 - 2 * (ty + (np.arange(256) + 0.5) / 256) / n))))
                PX, PY = np.meshgrid(px, py)
                XY = to_utm(PX.ravel(), PY.ravel())
                cc = ((XY[:, 0] - a.ortho_x0) / a.ortho_res).astype(int)
                rr = ((a.ortho_y0 - XY[:, 1]) / a.ortho_res).astype(int)
                ok = (cc >= 0) & (cc < Wd) & (rr >= 0) & (rr < H)
                if not ok.any():
                    continue
                rgba = np.zeros((256 * 256, 4), np.uint8)
                rgba[ok, :3] = im[rr[ok], cc[ok]]
                rgba[ok, 3] = np.where(white[rr[ok], cc[ok]], 0, 255)
                if rgba[:, 3].max() == 0:
                    continue
                d = os.path.join(a.outdir, "ortho", str(zl), str(tx)); os.makedirs(d, exist_ok=True)
                Image.fromarray(rgba.reshape(256, 256, 4)).save(os.path.join(d, "%d.webp" % ty), quality=82)
                n_tiles += 1
        print("zoom", zl, "selesai, total tile", n_tiles)


if __name__ == "__main__":
    main()
