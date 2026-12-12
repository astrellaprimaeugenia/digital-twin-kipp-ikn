"""Digitasi semi-otomatis bagian bangunan bertingkat (podium/menara) dari LiDAR.

Masukan : footprint terpilih (hasil Tahap B, 58 bangunan, sudah dicek manual),
          DSM tanpa vegetasi 0,5 m dan DTM 1 m (v2).
Keluaran: bagian-bagian bangunan (BuildingPart) dengan tinggi sendiri-sendiri,
          bentuk diluruskan agar rapi seperti hasil digitasi manual.

Langkah per bangunan (usulan penyusun, bukan metode baku dari satu rujukan):
 1. nDSM = DSM_noveg - DTM, dihaluskan median 5x5 piksel (2,5 m).
 2. Tingkat ketinggian (tier) dicari dari histogram nDSM di dalam tapak: puncak-puncak
    histogram (bin 0,5 m) yang berjarak >= GAP m dan bermassa >= MIN_AREA m2 dianggap tier.
 3. Tiap piksel diberi tier terdekat. Bagian tier-k = semua piksel dengan tier >= k
    (bagian atas selalu berdiri di atas bagian bawah, seperti menara di atas podium).
 4. Mask dibersihkan (opening/closing morfologi), komponen < MIN_AREA dibuang.
 5. Pelurusan bentuk: bila luas komponen >= RECT_FILL x luas persegi panjang minimum
    (cv2.minAreaRect) -> pakai persegi panjang; selain itu Douglas-Peucker (1973) toleransi 1,5 m.
 6. Tinggi atap tiap bagian = persentil-70 nDSM pada piksel milik tier itu saja
    (sama dengan definisi tinggi Tahap B, mengikuti 3D BAG b3_h_dak_70p, Peters dkk. 2022).
    Elevasi dasar = median DTM di dalam tapak bangunan.

Pemakaian:
  python digitasi_bertingkat.py footprints_utm_terpilih.geojson DSM_noveg_50cm_utm50s.tif dtm_aoi_utm.tif outdir
"""
import argparse
import json
import os
import numpy as np
import cv2
from scipy.ndimage import median_filter
from geo import read_geotiff, polygon_mask, utm_to_wgs84

GAP = 4.0        # beda tinggi minimum antar tier (m)
MIN_AREA = 120.0  # luas minimum bagian (m2)
RECT_FILL = 0.85
H_MIN = 2.5      # nDSM minimum agar dianggap bangunan (m)
BASE_BUF = 15.0  # jarak maksimum tepi podium dari bagian atasnya (m)
LOW = 4.5        # bagian lebih rendah dari ini pada gedung bertingkat dibuang (m)


def find_tiers(h, px_area):
    """Puncak histogram tinggi -> daftar tinggi tier (naik)."""
    bins = np.arange(0, h.max() + 1.0, 0.5)
    hist, edges = np.histogram(h, bins)
    hist = np.convolve(hist, np.ones(5) / 5, mode="same")
    centers = (edges[:-1] + edges[1:]) / 2
    peaks = [i for i in range(len(hist)) if hist[i] > 0 and hist[i] == hist[max(0, i - 6):i + 7].max()]
    peaks.sort(key=lambda i: -hist[i])
    tiers = []
    for i in peaks:
        mass = ((h > centers[i] - GAP / 2) & (h < centers[i] + GAP / 2)).sum() * px_area
        if mass < MIN_AREA:
            continue
        if all(abs(centers[i] - t) >= GAP for t in tiers):
            tiers.append(centers[i])
    return sorted(tiers) or [float(np.median(h))]


def regularize(cnt, px):
    """Kontur piksel -> poligon rapi (koordinat piksel)."""
    area = cv2.contourArea(cnt)
    rect = cv2.minAreaRect(cnt)
    rw, rh = rect[1]
    if rw * rh > 0 and area / (rw * rh) >= RECT_FILL:
        return cv2.boxPoints(rect), "persegi"
    eps = 1.5 / px           # 1,5 m
    ap = cv2.approxPolyDP(cnt, eps, True).reshape(-1, 2).astype(float)
    return ap, "poligon"


def main():
    a = argparse.ArgumentParser()
    a.add_argument("footprints"); a.add_argument("dsm"); a.add_argument("dtm"); a.add_argument("outdir")
    a.add_argument("--keep-base", action="store_true",
                   help="footprint masukan = digitasi manual: dipakai apa adanya sebagai bagian dasar")
    a.add_argument("--prefix", default="BAGIAN_BANGUNAN")
    args = a.parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    dsm, td = read_geotiff(args.dsm)
    dtm, tt = read_geotiff(args.dtm)
    px = td["dx"]; px_area = px * px
    fc = json.load(open(args.footprints))
    parts, stats = [], []
    k1 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    k2 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))

    for n, f in enumerate(fc["features"]):
        p = f["properties"]
        ring = f["geometry"]["coordinates"][0]
        m, (r0, r1, c0, c1) = polygon_mask(ring, td)
        if m is None:
            continue
        sub = dsm[r0:r1, c0:c1].astype("float64")
        ys = td["y0"] - (np.arange(r0, r1) + 0.5) * px
        xs = td["x0"] + (np.arange(c0, c1) + 0.5) * px
        rr = np.clip(((tt["y0"] - ys) / tt["dy"]).astype(int), 0, tt["h"] - 1)
        cc = np.clip(((xs - tt["x0"]) / tt["dx"]).astype(int), 0, tt["w"] - 1)
        g = dtm[rr][:, cc].astype("float64")
        g[(g < -1000) | ~np.isfinite(g)] = np.nan
        z_dasar = float(np.nanmedian(g[m]))
        nd = median_filter(np.nan_to_num(sub - g, nan=0.0), size=5)
        bm = m & (nd > H_MIN)
        if bm.sum() * px_area < MIN_AREA:
            continue
        tiers = find_tiers(nd[bm], px_area)
        # tier terdekat untuk tiap piksel bangunan
        lab = np.full(nd.shape, -1, int)
        lab[bm] = np.argmin(np.abs(nd[bm][:, None] - np.array(tiers)[None, :]), axis=1)
        bid = p.get("id") or "BGN-%03d" % (n + 1)   # urutan sama dengan build_lod1.py
        nparts = 0
        for k, tk in enumerate(tiers):
            mk = ((lab >= k) & bm).astype(np.uint8)
            if k == 0:   # dasar bangunan: hanya bagian > H_MIN, celah kecil ditutup
                mk = cv2.morphologyEx(bm.astype(np.uint8), cv2.MORPH_CLOSE, k2) & m.astype(np.uint8)
                if len(tiers) > 1:   # podium dibatasi <= BASE_BUF m dari bagian atas (buang plaza/jalan memanjang)
                    up = ((lab >= 1) & bm).astype(np.uint8)
                    kb = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(2 * BASE_BUF / px) + 1,) * 2)
                    mk &= cv2.dilate(up, kb)
            mk = cv2.morphologyEx(mk, cv2.MORPH_OPEN, k1)
            mk = cv2.morphologyEx(mk, cv2.MORPH_CLOSE, k1)
            cnts, _ = cv2.findContours(mk, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
            if k == 0 and args.keep_base:
                # bagian dasar = poligon digitasi manual apa adanya; tinggi dari piksel tier dasar
                own = m & ((lab == 0) if len(tiers) > 1 else bm)
                sel = own if own.sum() >= 50 else bm
                h = float(np.percentile(nd[sel], 70))
                coords = [[round(float(x), 3), round(float(y), 3)] for x, y in ring]
                parts.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [coords]},
                              "properties": {"id_gedung": bid, "tier": 0, "tinggi_m": round(h, 2),
                                             "z_dasar": round(z_dasar, 2), "z_atap": round(z_dasar + h, 2),
                                             "luas_m2": round(float(m.sum() * px_area), 1), "bentuk": "digitasi manual"}})
                continue
            for cnt in cnts:
                if cv2.contourArea(cnt) * px_area < MIN_AREA:
                    continue
                comp = np.zeros_like(mk); cv2.drawContours(comp, [cnt], -1, 1, -1)
                own = comp.astype(bool) & (lab == k)
                sel = own if own.sum() >= 50 else comp.astype(bool) & bm
                if sel.sum() < 20:
                    continue
                h = float(np.percentile(nd[sel], 70))
                poly, shape = regularize(cnt, px)
                X = td["x0"] + (c0 + poly[:, 0]) * px
                Y = td["y0"] - (r0 + poly[:, 1]) * px
                coords = [[round(float(x), 3), round(float(y), 3)] for x, y in zip(X, Y)]
                coords.append(coords[0])
                area = abs(cv2.contourArea(poly.astype(np.float32))) * px_area
                nparts += 1
                parts.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [coords]},
                              "properties": {"id_gedung": bid, "id_asal": p.get("id"), "tier": k,
                                             "tinggi_m": round(h, 2), "z_dasar": round(z_dasar, 2),
                                             "z_atap": round(z_dasar + h, 2), "luas_m2": round(float(area), 1),
                                             "bentuk": shape}})
                stats.append({"id_gedung": bid})
        # bagian dasar yang sangat rendah (< LOW m) pada gedung bertingkat biasanya plaza,
        # dinding penahan, atau taman di sekeliling gedung -> dibuang
        mine = [q for q in parts if q["properties"]["id_gedung"] == bid]
        if any(q["properties"]["tinggi_m"] >= LOW for q in mine):
            for q in [q for q in mine if q["properties"]["tinggi_m"] < LOW and not
                      (args.keep_base and q["properties"]["tier"] == 0)]:
                parts.remove(q)
        mine = [q for q in parts if q["properties"]["id_gedung"] == bid]
        ks = sorted({q["properties"]["tier"] for q in mine})
        for q in mine:
            q["properties"]["tier"] = ks.index(q["properties"]["tier"])
        # beri nama bagian
        maxk = max(q["properties"]["tier"] for q in mine) if mine else 0
        for q in mine:
            t = q["properties"]["tier"]
            q["properties"]["bagian"] = "utama" if maxk == 0 else ("podium" if t == 0 else
                                         ("menara" if t == maxk else "tingkat-%d" % (t + 1)))

    # buang bagian tunggal yang berupa jalur sempit/tak beraturan (biasanya jalan, tanggul, atau dinding),
    # yaitu lebar < 20 m, kepadatan terhadap persegi minimum < 0,6, dan tinggi < 8 m
    def strip(q):
        c = np.array(q["geometry"]["coordinates"][0], dtype=np.float32)
        (_, _), (w, h), _ = cv2.minAreaRect(c)
        return min(w, h) < 20 and q["properties"]["luas_m2"] / (w * h + 1e-6) < 0.6 and q["properties"]["tinggi_m"] < 8
    solo = {}
    for q in parts:
        solo[q["properties"]["id_gedung"]] = solo.get(q["properties"]["id_gedung"], 0) + 1
    parts = [q for q in parts if args.keep_base or not (solo[q["properties"]["id_gedung"]] == 1 and strip(q))]
    # beri ID bagian unik
    cnt = {}
    for q in parts:
        b = q["properties"]["id_gedung"]; cnt[b] = cnt.get(b, 0) + 1
        q["properties"]["id"] = "%s-%d" % (b, cnt[b])
    crs = {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::32750"}}
    json.dump({"type": "FeatureCollection", "name": "bagian_bangunan_utm", "crs": crs, "features": parts},
              open(os.path.join(args.outdir, args.prefix + "_utm50s.geojson"), "w"))
    wgs = []
    for q in parts:
        ring = [list(map(lambda v: round(v, 8), utm_to_wgs84(x, y))) for x, y in q["geometry"]["coordinates"][0]]
        wgs.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]}, "properties": q["properties"]})
    json.dump({"type": "FeatureCollection", "name": "bagian_bangunan_wgs84", "features": wgs},
              open(os.path.join(args.outdir, args.prefix + "_wgs84.geojson"), "w"))
    nb = len({q["properties"]["id_gedung"] for q in parts})
    multi = sum(1 for b in {q["properties"]["id_gedung"] for q in parts}
                if len({q["properties"]["tier"] for q in parts if q["properties"]["id_gedung"] == b}) > 1)
    print("gedung:", nb, "bagian:", len(parts), "gedung bertingkat:", multi,
          "persegi:", sum(q["properties"]["bentuk"] == "persegi" for q in parts))


if __name__ == "__main__":
    main()
