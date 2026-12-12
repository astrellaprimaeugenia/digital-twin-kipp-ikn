"""Overlay & statistik kualitas data untuk web (tab Data).

- Area tanpa data: blok 2 m x 2 m (4x4 sel DSM 0,5 m) tanpa satu pun sel DSM terisi = tidak ada
  titik LiDAR non-noise di blok itu (DSM dibuat dari binning maksimum semua titik kecuali noise).
- Cakupan titik: persentase sel DSM 0,5 m yang terisi per blok 10 m x 10 m. Ini proksi kerapatan
  (bukan jumlah titik per m2, karena jumlah titik per sel tidak tersimpan di DSM).
- Statistik DSM & nDSM di dalam AOI.
Overlay ditulis sebagai PNG RGBA pada grid lon/lat batas AOI (sama seperti hillshade/slope).

Pemakaian: python data_quality.py DSM_50cm.tif DTM_aoi_utm.tif aoi_crop.shp outdir
"""
import json, os, sys
import numpy as np
from PIL import Image
from geo import read_geotiff, polygon_mask, utm_to_wgs84
from web_layers import read_aoi, fit_affine

dsm_p, dtm_p, aoi_p, out = sys.argv[1:5]
os.makedirs(out, exist_ok=True)
dsm, t = read_geotiff(dsm_p)
aoi = read_aoi(aoi_p)
m, (r0, r1, c0, c1) = polygon_mask(aoi, t)
inside = np.zeros(dsm.shape, bool); inside[r0:r1, c0:c1] = m
valid = np.isfinite(dsm) & (dsm > -1000)

def block(a, k):
    h, w = a.shape[0] // k * k, a.shape[1] // k * k
    return a[:h, :w].reshape(h // k, k, w // k, k)

ins2 = block(inside, 4).mean((1, 3)) > 0.5
gap2 = (block(valid, 4).sum((1, 3)) == 0) & ins2
ins10 = block(inside, 20).mean((1, 3)) > 0.5
cov10 = block(valid & inside, 20).sum((1, 3)) / np.maximum(block(inside, 20).sum((1, 3)), 1) * 100

aoi_ha = inside.sum() * 0.25 / 1e4
gap_ha = gap2.sum() * 4 / 1e4
dtm, tt = read_geotiff(dtm_p)
# nDSM pada grid 0,5 m
ys = t["y0"] - (np.arange(t["h"]) + .5) * .5; xs = t["x0"] + (np.arange(t["w"]) + .5) * .5
rr = np.clip(((tt["y0"] - ys) / tt["dy"]).astype(int), 0, tt["h"] - 1); cc = np.clip(((xs - tt["x0"]) / tt["dx"]).astype(int), 0, tt["w"] - 1)
g = dtm[rr][:, cc].astype("float32"); g[g < -1000] = np.nan
sel = valid & inside & np.isfinite(g)
z = dsm[sel]; nd = np.clip(z - g[sel], 0, None)
gd = dtm[(dtm > -1000) & np.isfinite(dtm)]
stats = {
    "aoi_ha": round(float(aoi_ha), 1),
    "gap_ha": round(float(gap_ha), 1), "gap_pct": round(float(100 * gap_ha / aoi_ha), 2),
    "cov_median_pct": round(float(np.median(cov10[ins10])), 1),
    "cov_lt50_pct_area": round(float(100 * (cov10[ins10] < 50).mean()), 2),
    "dtm": [round(float(gd.min()), 1), round(float(gd.max()), 1), round(float(gd.mean()), 1)],
    "dsm": [round(float(z.min()), 1), round(float(z.max()), 1), round(float(z.mean()), 1)],
    "ndsm": [round(float(nd.min()), 1), round(float(nd.max()), 1), round(float(nd.mean()), 1)],
    "ndsm_gt3_pct": round(float(100 * (nd > 3).mean()), 1)
}
json.dump(stats, open(os.path.join(out, "kualitas_data.json"), "w"), indent=1)
print(stats)

# --- overlay PNG pada grid lon/lat
X0, Y1 = t["x0"], t["y0"]; X1, Y0 = X0 + t["w"] * .5, Y1 - t["h"] * .5
to_ll, to_utm = fit_affine(X0, Y0, X1, Y1)
ll = [utm_to_wgs84(x, y) for x, y in aoi]
W, S, E, N = min(p[0] for p in ll), min(p[1] for p in ll), max(p[0] for p in ll), max(p[1] for p in ll)
print("bounds", W, S, E, N)
NX = 2048; NY = int(NX * (N - S) / (E - W))
LON, LAT = np.meshgrid(W + (np.arange(NX) + .5) * (E - W) / NX, N - (np.arange(NY) + .5) * (N - S) / NY)
XY = to_utm(LON.ravel(), LAT.ravel())

def sample(a, cell):
    r = ((Y1 - XY[:, 1]) / cell).astype(int); c = ((XY[:, 0] - X0) / cell).astype(int)
    ok = (r >= 0) & (r < a.shape[0]) & (c >= 0) & (c < a.shape[1])
    v = np.zeros(len(r), a.dtype); v[ok] = a[r[ok], c[ok]]
    return v.reshape(NY, NX), ok.reshape(NY, NX)

gv, ok = sample(gap2, 2.0)
img = np.zeros((NY, NX, 4), np.uint8); img[gv & ok] = (239, 68, 68, 210)
Image.fromarray(img).save(os.path.join(out, "area_tanpa_data.png"))
cv, ok = sample(np.where(ins10, cov10, -1).astype("float32"), 10.0)
img = np.zeros((NY, NX, 4), np.uint8)
v = np.clip(cv / 100, 0, 1); good = ok & (cv >= 0)
# skala warna merah (jarang) -> kuning -> hijau (rapat)
img[..., 0] = np.where(v < .5, 230, (230 * (1 - (v - .5) * 2)).astype(int))
img[..., 1] = np.where(v < .5, (60 + 340 * v).astype(int), 200)
img[..., 2] = 60; img[..., 3] = np.where(good, 170, 0)
Image.fromarray(img).save(os.path.join(out, "cakupan_titik.png"))
