"""Bangun model bangunan LOD1 dari footprint + DTM + DSM.

Metode
------
Untuk setiap footprint bangunan:
  z_dasar = median nilai DTM di dalam footprint          (usulan sendiri: median tahan
                                                           terhadap sel tepi/lereng)
  z_atap  = persentil ke-70 nilai DSM di dalam footprint (mengikuti atribut
                                                           b3_h_dak_70p pada 3D BAG,
                                                           Peters dkk., 2022)
  tinggi  = z_atap - z_dasar
LOD1 = prisma (footprint diekstrusi dari z_dasar ke z_atap), sesuai definisi LOD1
pada Biljecki, Ledoux & Stoter (2016).

Referensi
- Peters, R., Dukai, B., Vitalis, S., van Liempt, J., Stoter, J. (2022). Automated 3D
  reconstruction of LoD2 and LoD1 models for all 10 million buildings of the Netherlands.
  Photogrammetric Engineering & Remote Sensing 88(3), 165-170.
- Biljecki, F., Ledoux, H., Stoter, J. (2016). An improved LOD specification for 3D
  building models. Computers, Environment and Urban Systems 59, 25-37.

Input  : footprint GeoJSON dalam UTM 50S (EPSG:32750), DTM & DSM GeoTIFF UTM 50S
Output : GeoJSON WGS84 (lon/lat) dengan atribut id, nama, jenis, tinggi_m, z_dasar,
         z_atap, luas_m2, n_piksel, sumber  -> dipakai langsung oleh aplikasi Cesium

Pemakaian:
  python build_lod1.py footprints_utm.geojson dtm_utm.tif dsm_utm.tif out.geojson \
      [--min-area 30] [--min-height 2.5] [--names names.csv]
"""
import argparse
import csv
import json
import numpy as np
from geo import read_geotiff, polygon_mask, utm_to_wgs84


def ring_area(r):
    x, y = np.asarray(r)[:, 0], np.asarray(r)[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1)))


def classify(area, h):
    """Kelas bangunan dari ukuran/tinggi (aturan sederhana usulan sendiri; bisa ditimpa names.csv).
    Fungsi sebenarnya (kantor, hunian, dll.) tidak bisa dipastikan dari LiDAR saja."""
    if h >= 40:
        return "Gedung tinggi (>=40 m)"
    if area >= 3000:
        return "Gedung/kompleks besar"
    if area >= 600:
        return "Gedung menengah"
    return "Bangunan rendah"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("footprints"); ap.add_argument("dtm"); ap.add_argument("dsm"); ap.add_argument("out")
    ap.add_argument("--min-area", type=float, default=30.0)
    ap.add_argument("--min-height", type=float, default=2.5)
    ap.add_argument("--names", help="CSV: id,nama,jenis (opsional, untuk nama gedung)")
    a = ap.parse_args()

    dtm, tdtm = read_geotiff(a.dtm)
    dsm, tdsm = read_geotiff(a.dsm)
    names = {}
    if a.names:
        with open(a.names, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                names[row["id"]] = row

    fc = json.load(open(a.footprints, encoding="utf-8"))
    feats, skipped = [], []
    for i, f in enumerate(fc["features"]):
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        outer = max((p[0] for p in polys), key=ring_area)
        area = sum(ring_area(p[0]) - sum(ring_area(h) for h in p[1:]) for p in polys)
        if area < a.min_area:
            skipped.append((i, "luas < min")); continue

        m1, (r0, r1, c0, c1) = polygon_mask(outer, tdtm)
        m2, (s0, s1, d0, d1) = polygon_mask(outer, tdsm)
        if m1 is None or m2 is None:
            skipped.append((i, "di luar raster")); continue
        zg = dtm[r0:r1, c0:c1][m1]; zg = zg[np.isfinite(zg)]
        zs = dsm[s0:s1, d0:d1][m2]; zs = zs[np.isfinite(zs)]
        if zg.size == 0 or zs.size < 4:
            skipped.append((i, "tanpa piksel valid")); continue
        z_dasar = float(np.median(zg))
        z_atap = float(np.percentile(zs, 70))
        h = z_atap - z_dasar
        if h < a.min_height:
            skipped.append((i, "tinggi < min")); continue

        bid = "BGN-%03d" % (len(feats) + 1)
        info = names.get(bid, {})
        ll = [[list(map(lambda v: round(v, 8), utm_to_wgs84(x, y))) for x, y in ring]
              for ring in polys[0]] if g["type"] == "Polygon" else None
        geom = ({"type": "Polygon", "coordinates": ll} if ll else
                {"type": "MultiPolygon", "coordinates": [[[list(map(lambda v: round(v, 8), utm_to_wgs84(x, y)))
                  for x, y in ring] for ring in p] for p in polys]})
        feats.append({"type": "Feature", "geometry": geom, "properties": {
            "id": bid,
            "nama": info.get("nama") or "Bangunan " + bid[4:],
            "jenis": info.get("jenis") or classify(area, h),
            "tinggi_m": round(h, 2), "z_dasar": round(z_dasar, 2), "z_atap": round(z_atap, 2),
            "luas_m2": round(area, 1), "n_piksel": int(zs.size),
            "sumber": "LiDAR 25 cm, DTM/DSM Global Mapper"}})

    json.dump({"type": "FeatureCollection", "name": "buildings_lod1", "features": feats},
              open(a.out, "w", encoding="utf-8"), ensure_ascii=False)
    hs = [x["properties"]["tinggi_m"] for x in feats]
    print("Bangunan LOD1: %d (dilewati %d)" % (len(feats), len(skipped)))
    if hs:
        print("Tinggi min/median/maks: %.1f / %.1f / %.1f m" % (min(hs), float(np.median(hs)), max(hs)))
    for i, why in skipped[:20]:
        print("  lewati fitur #%d: %s" % (i, why))


if __name__ == "__main__":
    main()
