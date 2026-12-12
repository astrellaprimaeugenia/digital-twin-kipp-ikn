"""Utilitas geospasial ringan (tanpa GDAL/pyproj).

- read_geotiff : baca GeoTIFF north-up (tifffile) + transform affine
- utm_to_wgs84 : inverse Transverse Mercator (UTM) -> lon/lat, rumus deret dari
  Snyder, J.P. (1987). Map Projections: A Working Manual. USGS Professional Paper 1395,
  hlm. 63-64 (pers. 8-17 s.d. 8-25 dan 3-24/3-26 untuk footpoint latitude).
- polygon_mask : rasterisasi poligon ke grid (pusat piksel di dalam poligon)
"""
import math
import numpy as np
import tifffile
from matplotlib.path import Path

WGS84_A = 6378137.0
WGS84_F = 1 / 298.257223563


def read_geotiff(path):
    """Kembalikan (array float64, dict transform) untuk GeoTIFF north-up."""
    with tifffile.TiffFile(path) as tf:
        page = tf.pages[0]
        arr = page.asarray().astype("float64")
        if arr.ndim == 3:
            arr = arr[..., 0] if arr.shape[-1] < arr.shape[0] else arr[0]
        tags = page.tags
        scale = tags["ModelPixelScaleTag"].value
        tie = tags["ModelTiepointTag"].value
        nodata = None
        if "GDAL_NODATA" in tags:
            try:
                nodata = float(str(tags["GDAL_NODATA"].value).strip("\x00 "))
            except ValueError:
                nodata = None
        # PixelIsArea (default) -> tiepoint = pojok kiri atas piksel (0,0)
        gkd = tags["GeoKeyDirectoryTag"].value if "GeoKeyDirectoryTag" in tags else ()
        is_point = False
        for k in range(4, len(gkd), 4):
            if gkd[k] == 1025 and gkd[k + 3] == 2:  # GTRasterTypeGeoKey = RasterPixelIsPoint
                is_point = True
    x0 = tie[3] - tie[0] * scale[0]
    y0 = tie[4] + tie[1] * scale[1]
    if is_point:
        x0 -= scale[0] / 2
        y0 += scale[1] / 2
    if nodata is not None:
        arr[arr == nodata] = np.nan
    arr[arr < -1e5] = np.nan
    return arr, {"x0": x0, "y0": y0, "dx": scale[0], "dy": scale[1],
                 "w": arr.shape[1], "h": arr.shape[0]}


def polygon_mask(ring_xy, tr):
    """Boolean mask piksel yang pusatnya berada di dalam poligon (koordinat peta)."""
    ring = np.asarray(ring_xy)
    c0 = max(int((ring[:, 0].min() - tr["x0"]) / tr["dx"]) - 1, 0)
    c1 = min(int((ring[:, 0].max() - tr["x0"]) / tr["dx"]) + 2, tr["w"])
    r0 = max(int((tr["y0"] - ring[:, 1].max()) / tr["dy"]) - 1, 0)
    r1 = min(int((tr["y0"] - ring[:, 1].min()) / tr["dy"]) + 2, tr["h"])
    if c1 <= c0 or r1 <= r0:
        return None, (0, 0, 0, 0)
    cols = np.arange(c0, c1)
    rows = np.arange(r0, r1)
    xx, yy = np.meshgrid(tr["x0"] + (cols + 0.5) * tr["dx"], tr["y0"] - (rows + 0.5) * tr["dy"])
    inside = Path(ring).contains_points(np.c_[xx.ravel(), yy.ravel()]).reshape(xx.shape)
    return inside, (r0, r1, c0, c1)


def utm_to_wgs84(x, y, zone=50, south=True):
    """Inverse UTM (Snyder 1987) -> (lon, lat) dalam derajat. Akurasi sub-mm di dalam zona."""
    a, f = WGS84_A, WGS84_F
    k0 = 0.9996
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    x = x - 500000.0
    if south:
        y = y - 10000000.0
    lon0 = math.radians((zone - 1) * 6 - 180 + 3)
    M = y / k0
    mu = M / (a * (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    phi1 = (mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * math.sin(2 * mu)
            + (21 * e1 ** 2 / 16 - 55 * e1 ** 4 / 32) * math.sin(4 * mu)
            + (151 * e1 ** 3 / 96) * math.sin(6 * mu)
            + (1097 * e1 ** 4 / 512) * math.sin(8 * mu))
    C1 = ep2 * math.cos(phi1) ** 2
    T1 = math.tan(phi1) ** 2
    N1 = a / math.sqrt(1 - e2 * math.sin(phi1) ** 2)
    R1 = a * (1 - e2) / (1 - e2 * math.sin(phi1) ** 2) ** 1.5
    D = x / (N1 * k0)
    lat = phi1 - (N1 * math.tan(phi1) / R1) * (
        D ** 2 / 2 - (5 + 3 * T1 + 10 * C1 - 4 * C1 ** 2 - 9 * ep2) * D ** 4 / 24
        + (61 + 90 * T1 + 298 * C1 + 45 * T1 ** 2 - 252 * ep2 - 3 * C1 ** 2) * D ** 6 / 720)
    lon = lon0 + (D - (1 + 2 * T1 + C1) * D ** 3 / 6
                  + (5 - 2 * C1 + 28 * T1 - 3 * C1 ** 2 + 8 * ep2 + 24 * T1 ** 2) * D ** 5 / 120
                  ) / math.cos(phi1)
    return math.degrees(lon), math.degrees(lat)
