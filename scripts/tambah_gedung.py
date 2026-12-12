"""Tambah gedung yang terlewat di Tahap B ke daftar footprint, lalu jalankan ulang digitasi bertingkat.

Gedung dipilih secara visual (overlay kandidat nDSM di atas orthophoto, 11/12/2026):
- KAND: nomor komponen nDSM>3 m (cari_baru) yang jelas berupa gedung pada orthophoto
- ROI : kotak area (UTM) untuk gedung yang tidak muncul sebagai kandidat
Tapak = piksel nDSM > 3 m dengan ExG < 0,10 (bukan vegetasi; Woebbecke dkk. 1995), dibersihkan morfologi.
"""
import json, numpy as np, cv2, sys
KAND = [82, 128, 211, 221, 291, 294, 337, 350, 356, 362, 418, 430, 431, 442, 500, 501, 503, 260, 269, 280]
q3 = lambda ix, iy: (466169.72 + (4919 + ix * 3.784) * 0.3, 9894207.98 - (5705 + iy * 3.784) * 0.3)
nw = lambda ix, iy, e=None: (466169.72 + ix * 3.784 * 0.3, 9894207.98 - iy * 3.784 * 0.3) + ((e,) if e else ())
se = lambda ix, iy: (466169.72 + (4919 + ix * 4.099) * 0.3, 9894207.98 - (5705 + iy * 4.099) * 0.3)
ROI = [q3(880, 700) + q3(1110, 890),          # kompleks gedung memanjang di selatan gedung spiral
       se(0, 70) + se(130, 240),               # kompleks bundar di barat laut area tenggara
       se(45, 350) + se(150, 450),             # gedung memanjang beratap merah muda
       se(0, 390) + se(62, 470),               # gedung di tepi barat
       nw(5, 95) + nw(140, 215),               # gedung bersayap (barat laut)
       nw(125, 215) + nw(255, 345),            # gedung di dalam jalan lingkar oval
       nw(735, 525) + nw(905, 640, 0.25),      # gedung bersayap beratap hijau (ExG longgar)
       nw(365, 1290) + nw(425, 1358),          # gedung beratap merah
       nw(318, 1342) + nw(368, 1402),          # gedung bundar
       nw(478, 1288) + nw(562, 1362)]          # kelompok gedung abu-abu
X0, Y0, PX = 466169.7310446374, 9894206.753876807, 0.5

nd = np.load("../work/ndsm_v2.npy"); exg = np.load("../work/exg.npy", mmap_mode="r")
lab = np.load("../work/kandidat_lab.npy", mmap_mode="r")
O = {o["i"]: o for o in json.load(open("../work/kandidat_baru.json"))}
k5 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)); k9 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))

def footprints(mask, r0, c0):
    mask = cv2.morphologyEx(cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, k5), cv2.MORPH_CLOSE, k9)
    cs, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in cs:
        if cv2.contourArea(c) * PX * PX < 150: continue
        c = cv2.approxPolyDP(c, 1.0, True).reshape(-1, 2)
        ring = [[round(X0 + (c0 + x + .5) * PX, 3), round(Y0 - (r0 + y + .5) * PX, 3)] for x, y in c]
        out.append(ring + [ring[0]])
    return out

new = []
for i in KAND:
    o = O[i]; x, y, w, h = o["bbox"]
    m = (np.asarray(lab[y:y+h, x:x+w]) == o["lab"]) & (np.asarray(exg[y:y+h, x:x+w]) < 0.10)
    new += [(r, "kandidat %d" % i) for r in footprints(m, y, x)]
for roi in ROI:
    (xa, ya, xb, yb), ex = roi[:4], (roi[4] if len(roi) > 4 else 0.10)
    c0, c1 = int((xa - X0) / PX), int((xb - X0) / PX); r0, r1 = int((Y0 - ya) / PX), int((Y0 - yb) / PX)
    m = (nd[r0:r1, c0:c1] > 3) & (np.asarray(exg[r0:r1, c0:c1]) < ex)
    new += [(r, "ROI manual") for r in footprints(m, r0, c0)]

fc = json.load(open("../data/footprints_utm_terpilih.geojson"))
n0 = len(fc["features"])
for k, (ring, src) in enumerate(new):
    fc["features"].append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]},
                           "properties": {"id": "BGN-%03d" % (n0 + k + 1), "catatan": "tambahan 11/12: " + src}})
for k, f in enumerate(fc["features"][:n0]):
    f["properties"]["id"] = "BGN-%03d" % (k + 1)
json.dump(fc, open("../data/footprints_utm_lengkap.geojson", "w"))
print("footprint lama", n0, "tambahan", len(new), "total", len(fc["features"]))
