"""Deteksi footprint bangunan dari nDSM (DSM tanpa vegetasi - DTM).

Langkah (usulan sendiri, dirangkai dari teknik standar segmentasi nDSM):
 1. nDSM = DSM_noveg - DTM; kandidat objek tinggi: nDSM >= h_min (default 3 m).
 2. Median filter 3x3 untuk meredam noise binning, lalu morfologi: opening (disk r=3 px,
    memutus sambungan tipis bangunan-pohon) dan closing (disk r=2 px), isi lubang.
 3. Komponen terhubung (8-tetangga); syarat luas >= a_min m² dan solidity >= s_min
    (luas / luas convex hull).
 1b. (opsional) Piksel bervegetasi dibuang memakai indeks Excess Green dari orthophoto:
    ExG = 2g - r - b, dengan r,g,b koordinat kromatik ternormalisasi (Woebbecke dkk., 1995);
    piksel dengan ExG (median 5x5) > exg_max dianggap vegetasi.
    - Woebbecke, D.M., Meyer, G.E., Von Bargen, K., Mortensen, D.A. (1995). Color indices for
      weed identification under various soil, residue, and lighting conditions.
      Transactions of the ASAE 38(1), 259-269.
 4. Kekasaran = simpangan baku nDSM dalam jendela 5x5 piksel (2,5 m). Atap bangunan halus,
    tajuk pohon kasar -> komponen dipertahankan bila MEDIAN kekasarannya <= r_max.
 5. Batas tiap komponen ditelusuri dengan marching squares (skimage.measure.find_contours)
    lalu disederhanakan dengan Douglas-Peucker (skimage.measure.approximate_polygon).

Referensi teknik:
- Douglas, D.H., Peucker, T.K. (1973). Algorithms for the reduction of the number of points
  required to represent a digitized line or its caricature. Cartographica 10(2), 112-122.
- Lorensen, W.E., Cline, H.E. (1987). Marching cubes: A high resolution 3D surface construction
  algorithm. SIGGRAPH Comput. Graph. 21(4) (versi 2D = marching squares, dipakai skimage).
Nilai ambang (h_min, r_max, a_min, s_min) adalah pilihan empiris untuk data ini, bukan dari literatur.

Output: footprints_utm.geojson (EPSG:32750) untuk build_lod1.py.
"""
import argparse
import json
import numpy as np
from scipy import ndimage as ndi
from skimage import measure, morphology


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ndsm_npy"); ap.add_argument("out")
    ap.add_argument("--x0", type=float, required=True); ap.add_argument("--y0", type=float, required=True)
    ap.add_argument("--res", type=float, default=0.5)
    ap.add_argument("--h-min", type=float, default=3.0)
    ap.add_argument("--r-max", type=float, default=1.5)
    ap.add_argument("--a-min", type=float, default=150.0)
    ap.add_argument("--s-min", type=float, default=0.70)
    ap.add_argument("--min-ndsm", type=float, default=5.0, help="median nDSM minimum per footprint (m)")
    ap.add_argument("--exg", help="grid ExG .npy (sejajar nDSM) dari orthophoto")
    ap.add_argument("--exg-max", type=float, default=0.05)
    ap.add_argument("--tol", type=float, default=1.0, help="toleransi Douglas-Peucker (m)")
    a = ap.parse_args()

    nd = np.load(a.ndsm_npy).astype("float64")
    valid = np.isfinite(nd)
    z = np.where(valid, nd, 0)
    zr = ndi.median_filter(z, 3)
    mean = ndi.uniform_filter(zr, 5)
    sq = ndi.uniform_filter(zr * zr, 5)
    rough = np.sqrt(np.maximum(sq - mean * mean, 0))

    zm = ndi.median_filter(z, 3)
    cand = valid & (zm >= a.h_min)
    if a.exg:
        exg = np.load(a.exg)
        cand &= ndi.median_filter(exg, 5) <= a.exg_max  # buang piksel hijau (vegetasi)
    cand = morphology.opening(cand, morphology.disk(3))
    cand = morphology.closing(cand, morphology.disk(2))
    cand = ndi.binary_fill_holes(cand)
    lab, n = ndi.label(cand, structure=np.ones((3, 3)))
    px_area = a.res * a.res
    feats = []
    for rp in measure.regionprops(lab):
        area = rp.area * px_area
        if area < a.a_min or rp.solidity < a.s_min:
            continue
        r0, c0, r1, c1 = rp.bbox
        rough_med = float(np.median(rough[r0:r1, c0:c1][rp.image]))
        if rough_med > a.r_max:
            continue
        sub = np.pad(rp.image, 1)
        cs = measure.find_contours(sub.astype(float), 0.5)
        if not cs:
            continue
        c = max(cs, key=len)
        c = measure.approximate_polygon(c, tolerance=a.tol / a.res)
        if len(c) < 4:
            continue
        med = float(np.nanmedian(nd[r0:r1, c0:c1][rp.image]))
        if round(med, 2) < a.min_ndsm:
            continue
        ring = [[round(a.x0 + (c0 + col - 1 + 0.5) * a.res, 3),
                 round(a.y0 - (r0 + row - 1 + 0.5) * a.res, 3)] for row, col in c]
        if ring[0] != ring[-1]:
            ring.append(ring[0])
        feats.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]},
                      "properties": {"luas_px_m2": round(area, 1), "solidity": round(float(rp.solidity), 3),
                                     "kekasaran_med": round(rough_med, 3), "ndsm_med": round(med, 2)}})
    feats.sort(key=lambda f: -f["properties"]["luas_px_m2"])
    json.dump({"type": "FeatureCollection", "name": "footprints_utm",
               "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::32750"}},
               "features": feats}, open(a.out, "w"))
    print("komponen kandidat:", n, "-> footprint lolos:", len(feats))


if __name__ == "__main__":
    main()
