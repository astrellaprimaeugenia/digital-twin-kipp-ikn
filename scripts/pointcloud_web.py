"""Ubah point cloud tipis (LAS tak terkompresi, hasil QGIS pdal:thinbydecimate) menjadi berkas biner ringan
untuk web (app/data/pointcloud/).

Per titik (18 byte, little-endian): float32 E, N, U (m) dalam kerangka ENU lokal terhadap titik asal
(lon0, lat0, h0 elipsoid), uint8 kelas, uint8 R, G, B, uint16 elevasi orthometrik x 10.
Tinggi elipsoid = tinggi orthometrik + N (EGM2008 53,14 m). Titik noise (kelas 7 dan 18) dibuang.
Mendukung LAS 1.2–1.4, point format 0–3 dan 6–8 (pembaca header LAS sendiri, tanpa laspy).

Pemakaian:
  python pointcloud_web.py OLAHAN/pointcloud_thin.las app/data/pointcloud --aoi app/data/aoi.geojson [--max 600000]
"""
import argparse, json, math, os, struct
import numpy as np
from geo import utm_to_wgs84

N_GEOID = 53.14
A, F = 6378137.0, 1 / 298.257223563
E2 = F * (2 - F)


def read_las(path):
    b = open(path, "rb")
    h = b.read(375)
    assert h[:4] == b"LASF", "bukan berkas LAS (LAZ terkompresi tidak didukung)"
    vmin = h[25]
    off_pts = struct.unpack_from("<I", h, 96)[0]
    fmt = h[104] & 0x3F
    rec_len = struct.unpack_from("<H", h, 105)[0]
    n = struct.unpack_from("<I", h, 107)[0]
    if n == 0 and vmin >= 4:
        n = struct.unpack_from("<Q", h, 247)[0]
    sx, sy, sz, ox, oy, oz = struct.unpack_from("<6d", h, 131)
    raw = np.fromfile(path, dtype=np.uint8, count=n * rec_len, offset=off_pts).reshape(n, rec_len)
    xyz = raw[:, :12].copy().view("<i4").reshape(n, 3).astype("float64")
    x, y, z = xyz[:, 0] * sx + ox, xyz[:, 1] * sy + oy, xyz[:, 2] * sz + oz
    if fmt <= 5:
        cls = raw[:, 15] & 0x1F
        rgb_off = {2: 20, 3: 28, 5: 28}.get(fmt)
    else:
        cls = raw[:, 16]
        rgb_off = {7: 30, 8: 30}.get(fmt)
    if rgb_off is not None:
        rgb = raw[:, rgb_off:rgb_off + 6].copy().view("<u2").reshape(n, 3).astype("float64")
        rgb = (rgb / (256.0 if rgb.max() > 255 else 1.0)).clip(0, 255).astype(np.uint8)
    else:
        rgb = np.full((n, 3), 180, np.uint8)
    return x, y, z, cls.astype(np.uint8), rgb, fmt


def geodetic_to_ecef(lon, lat, h):
    lo, la = np.radians(lon), np.radians(lat)
    Nn = A / np.sqrt(1 - E2 * np.sin(la) ** 2)
    return np.stack([(Nn + h) * np.cos(la) * np.cos(lo), (Nn + h) * np.cos(la) * np.sin(lo), (Nn * (1 - E2) + h) * np.sin(la)], -1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("las"); ap.add_argument("outdir"); ap.add_argument("--max", type=int, default=600000)
    ap.add_argument("--aoi", help="GeoJSON batas AOI (WGS84) untuk memotong titik")
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    x, y, z, cls, rgb, fmt = read_las(a.las)
    thin_total = len(x)
    keep = (cls != 7) & (cls != 18)
    x, y, z, cls, rgb = x[keep], y[keep], z[keep], cls[keep], rgb[keep]
    if a.aoi:   # hanya titik di dalam AOI
        from matplotlib.path import Path
        ring = json.load(open(a.aoi))["features"][0]["geometry"]["coordinates"][0]
        ll0 = np.array([utm_to_wgs84(xx, yy) for xx, yy in zip(x, y)])
        inside = Path(ring).contains_points(ll0)
        x, y, z, cls, rgb = x[inside], y[inside], z[inside], cls[inside], rgb[inside]
    if len(x) > a.max:
        idx = np.random.default_rng(0).choice(len(x), a.max, replace=False); idx.sort()
        x, y, z, cls, rgb = x[idx], y[idx], z[idx], cls[idx], rgb[idx]
    # UTM -> lon/lat (rumus Snyder di geo.py, divektorkan per titik)
    ll = np.array([utm_to_wgs84(xx, yy) for xx, yy in zip(x, y)])
    lon0, lat0, h0 = float(ll[:, 0].mean()), float(ll[:, 1].mean()), 0.0
    P = geodetic_to_ecef(ll[:, 0], ll[:, 1], z + N_GEOID)
    O = geodetic_to_ecef(np.array([lon0]), np.array([lat0]), np.array([h0]))[0]
    lo, la = math.radians(lon0), math.radians(lat0)
    R = np.array([[-math.sin(lo), math.cos(lo), 0],
                  [-math.sin(la) * math.cos(lo), -math.sin(la) * math.sin(lo), math.cos(la)],
                  [math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)]])
    enu = (P - O) @ R.T
    rec = np.zeros(len(x), dtype=[("e", "<f4"), ("n", "<f4"), ("u", "<f4"), ("c", "u1"), ("r", "u1"), ("g", "u1"), ("b", "u1"), ("z", "<u2")])
    rec["e"], rec["n"], rec["u"] = enu[:, 0], enu[:, 1], enu[:, 2]
    rec["c"] = cls; rec["r"], rec["g"], rec["b"] = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    rec["z"] = np.clip(np.round(z * 10), 0, 65535).astype("<u2")
    rec.tofile(os.path.join(a.outdir, "pointcloud.bin"))
    vals, cnt = np.unique(cls, return_counts=True)
    meta = {"count": int(len(x)), "lon0": lon0, "lat0": lat0, "h0": h0, "thin": 250, "las_point_format": int(fmt),
            "titik_tipis_awal": int(thin_total), "dipotong_aoi": bool(a.aoi), "zmin": round(float(np.percentile(z, 1)), 1), "zmax": round(float(np.percentile(z, 99)), 1),
            "kelas": {str(int(v)): int(c) for v, c in zip(vals, cnt)}}
    json.dump(meta, open(os.path.join(a.outdir, "pointcloud.json"), "w"), indent=1)
    print(meta, os.path.getsize(os.path.join(a.outdir, "pointcloud.bin")) // 1024, "KB")


if __name__ == "__main__":
    main()
