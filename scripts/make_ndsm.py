"""Buat grid nDSM (DSM_noveg - DTM) dan indeks Excess Green (ExG) pada grid DSM 0,5 m.

nDSM  = DSM_noveg - DTM (DTM 1 m di-resample nearest ke grid 0,5 m), di luar AOI = NaN
ExG   = (2G - R - B) / (R + G + B)   (Woebbecke dkk., 1995) dari orthophoto JPG
Keduanya disimpan sebagai .npy dan dipakai detect_buildings.py.

Pemakaian:
  python make_ndsm.py DTM_1m_utm50s.tif DSM_noveg_50cm_utm50s.tif ORTHO_30cm_utm50s.jpg aoi_crop.shp outdir \
      --ortho-x0 466169.720045 --ortho-y0 9894207.982837
"""
import argparse
import os
import numpy as np
from PIL import Image
from geo import read_geotiff, polygon_mask
from web_layers import read_aoi

Image.MAX_IMAGE_PIXELS = None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dtm"); ap.add_argument("dsm"); ap.add_argument("ortho"); ap.add_argument("aoi"); ap.add_argument("outdir")
    ap.add_argument("--ortho-x0", type=float, required=True); ap.add_argument("--ortho-y0", type=float, required=True)
    ap.add_argument("--ortho-res", type=float, default=0.3)
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)

    dtm, t = read_geotiff(a.dtm)
    dsm, t2 = read_geotiff(a.dsm)
    ys = t2["y0"] - (np.arange(t2["h"]) + 0.5) * t2["dy"]
    xs = t2["x0"] + (np.arange(t2["w"]) + 0.5) * t2["dx"]
    rows = np.clip(((t["y0"] - ys) / t["dy"]).astype(int), 0, t["h"] - 1)
    cols = np.clip(((xs - t["x0"]) / t["dx"]).astype(int), 0, t["w"] - 1)
    ndsm = dsm - dtm[rows][:, cols]
    m, (r0, r1, c0, c1) = polygon_mask(read_aoi(a.aoi), t2)
    inside = np.zeros(ndsm.shape, bool); inside[r0:r1, c0:c1] = m
    ndsm[~inside] = np.nan
    np.save(os.path.join(a.outdir, "ndsm.npy"), ndsm.astype("float32"))

    im = np.asarray(Image.open(a.ortho).convert("RGB")).astype("float32")
    orow = np.clip(((a.ortho_y0 - ys) / a.ortho_res).astype(int), 0, im.shape[0] - 1)
    ocol = np.clip(((xs - a.ortho_x0) / a.ortho_res).astype(int), 0, im.shape[1] - 1)
    s = im[orow][:, ocol]
    exg = (2 * s[..., 1] - s[..., 0] - s[..., 2]) / (s.sum(-1) + 1e-6)
    np.save(os.path.join(a.outdir, "exg.npy"), exg.astype("float32"))
    print("nDSM", ndsm.shape, "x0/y0:", t2["x0"], t2["y0"], "persentil 50/90/99:",
          np.nanpercentile(ndsm, [50, 90, 99]).round(2))


if __name__ == "__main__":
    main()
