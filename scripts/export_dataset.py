"""Ekspor layer analisis Tahap A sebagai GeoTIFF UTM 50S (DEFLATE) untuk deliverable dataset:
DTM ter-mask AOI & cakupan LiDAR, hillshade (Horn 1981; az 315°, alt 45°), slope (derajat, Horn 1981).
Pemakaian: python export_dataset.py work/dtm_aoi_cov_utm.tif outdir
"""
import sys, os
import numpy as np
from geo import read_geotiff
from web_layers import write_geotiff
from terrain_layers import horn, hillshade

src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
z, t = read_geotiff(src)
v = np.isfinite(z)
gx, gy = horn(np.where(v, z, np.nanmean(z)), t["dx"], t["dy"])
layers = {"DTM_1m_v2_AOI_utm50s.tif": z,
          "HILLSHADE_1m_utm50s.tif": np.where(v, hillshade(gx, gy), np.nan),
          "SLOPE_deg_1m_utm50s.tif": np.where(v, np.degrees(np.arctan(np.hypot(gx, gy))), np.nan)}
for name, arr in layers.items():
    write_geotiff(os.path.join(out, name), np.nan_to_num(arr, nan=-9999), t["x0"], t["y0"], t["dx"], t["dy"],
                  32750, -9999, compress=True)
    print(name, os.path.getsize(os.path.join(out, name)) // 1e6, "MB")

# Versi citra 8-bit hillshade (abu-abu, 0 = nodata) agar tampil langsung sebagai gambar di GIS
import tifffile
hs = layers["HILLSHADE_1m_utm50s.tif"]
u8 = np.where(np.isfinite(hs), np.clip(np.round(hs), 1, 255), 0).astype("uint8")
keys = [1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 32750]
tifffile.imwrite(os.path.join(out, "HILLSHADE_1m_utm50s_8bit.tif"), u8, photometric="minisblack",
                 compression="zlib", rowsperstrip=64,
                 extratags=[(33550, "d", 3, (t["dx"], t["dy"], 0.0)), (33922, "d", 6, (0, 0, 0, t["x0"], t["y0"], 0)),
                            (34735, "H", len(keys), keys), (42113, "s", 0, "0\x00")])

# Versi citra RGB kelas lereng Van Zuidam (1985) untuk tampilan langsung di GIS (0,0,0 = nodata)
from terrain_layers import VZ
pct = np.hypot(gx, gy) * 100
rgb = np.zeros(z.shape + (3,), np.uint8)
lo = -1.0
for hi, col in VZ:
    sel = v & (pct > lo) & (pct <= hi)
    rgb[sel] = col
    lo = hi
tifffile.imwrite(os.path.join(out, "SLOPE_kelas_VanZuidam_rgb.tif"), rgb, photometric="rgb",
                 compression="zlib", rowsperstrip=64,
                 extratags=[(33550, "d", 3, (t["dx"], t["dy"], 0.0)), (33922, "d", 6, (0, 0, 0, t["x0"], t["y0"], 0)),
                            (34735, "H", len(keys), keys)])
print("SLOPE_kelas_VanZuidam_rgb.tif selesai")
