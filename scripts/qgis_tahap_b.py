# -*- coding: utf-8 -*-
"""TAHAP B di QGIS (Python Console) — ekstraksi footprint & tinggi bangunan LOD1.

Jalankan di QGIS: Plugins > Python Console > ketik
    exec(open(r"D:\\Semester 5\\KEMBARAN DIGITAL\\FINPRO\\QGIS_TAHAP_B\\qgis_tahap_b.py", encoding="utf-8").read())

Hanya memakai pustaka bawaan QGIS (numpy, GDAL/OGR, PyQGIS). Metode sama dengan
scripts/make_ndsm.py, detect_buildings.py, dan build_lod1.py:
  1. nDSM = DSM_noveg - DTM (grid 0,5 m), dibatasi AOI.
  2. ExG = (2G - R - B)/(R + G + B) dari orthophoto (Woebbecke dkk., 1995).
  3. Kandidat: median3x3(nDSM) >= 3 m, median5x5(ExG) <= 0,08, opening disk r=3 px,
     closing disk r=2 px; poligonisasi 8-tetangga; luas >= 200 m2; solidity >= 0,6;
     median kekasaran (std 5x5) <= 2 m; median nDSM >= 5 m; Douglas-Peucker 1 m.
     (nilai ambang = pilihan empiris untuk data ini, usulan sendiri)
  4. Footprint final = hasil QA manual (FOOTPRINT_utm50s.geojson, 58 bangunan).
  5. Tinggi: z_dasar = median DTM, z_atap = persentil-70 DSM_noveg (atribut b3_h_dak_70p
     3D BAG, Peters dkk., 2022); tinggi = z_atap - z_dasar.
Hasil disimpan di folder QGIS_TAHAP_B dan langsung ditampilkan sebagai layer.
"""
import os
import time
import numpy as np
from osgeo import gdal, ogr, osr
from qgis.core import (QgsProject, QgsRasterLayer, QgsVectorLayer, QgsGeometry,
                       QgsFillSymbol, QgsSingleBandPseudoColorRenderer)

gdal.UseExceptions()
# bila dijalankan ulang: lepas layer hasil run sebelumnya agar berkasnya bisa ditimpa
for _nm in ["Orthophoto 30 cm", "nDSM (DSM_noveg - DTM)", "Kandidat footprint (QGIS)", "Bangunan LOD1 (QGIS)"]:
    for _old in QgsProject.instance().mapLayersByName(_nm):
        QgsProject.instance().removeMapLayer(_old.id())
T0 = time.time()
ROOT = r"D:\Semester 5\KEMBARAN DIGITAL\FINPRO"
OLAH = os.path.join(ROOT, "OLAHAN")
OUT = os.path.join(ROOT, "QGIS_TAHAP_B")
os.makedirs(OUT, exist_ok=True)
DTM = os.path.join(OLAH, "DTM_1m_utm50s_v2.tif")
DSM = os.path.join(OLAH, "DSM_noveg_50cm_utm50s.tif")
ORTHO = os.path.join(OLAH, "ORTHO_30cm_utm50s.jpg")
AOI = os.path.join(ROOT, "DATA", "Shapefile AOI", "aoi_crop.shp")
FINAL = os.path.join(OLAH, "FOOTPRINT_utm50s.geojson")


def log(msg):
    print("[%5.0f s] %s" % (time.time() - T0, msg))


# ---------------------------------------------------------------- 1. grid & nDSM
ds = gdal.Open(DSM)
gt = ds.GetGeoTransform()
W, H = ds.RasterXSize, ds.RasterYSize
bounds = (gt[0], gt[3] + H * gt[5], gt[0] + W * gt[1], gt[3])
srs = ds.GetProjection()


def nodata_to_nan(a, band):
    nd = band.GetNoDataValue()
    if nd is not None:
        a[a == nd] = np.nan
    a[(a < -1e4) | (a > 1e4)] = np.nan   # nilai nodata GM (-32767) dan sejenisnya
    return a


def read(path, alg="near"):
    src = gdal.Open(path)
    v = gdal.Warp("", src, format="MEM", outputBounds=bounds, xRes=gt[1], yRes=-gt[5],
                  dstSRS=srs, resampleAlg=alg, dstNodata=-32767)
    return nodata_to_nan(v.ReadAsArray().astype("float32"), v.GetRasterBand(1))


dsm = nodata_to_nan(ds.GetRasterBand(1).ReadAsArray().astype("float32"), ds.GetRasterBand(1))
dtm05 = read(DTM)
ndsm = dsm - dtm05

mem = gdal.GetDriverByName("MEM").Create("", W, H, 1, gdal.GDT_Byte)
mem.SetGeoTransform(gt); mem.SetProjection(srs)
aoi_ds = ogr.Open(AOI)
gdal.RasterizeLayer(mem, [1], aoi_ds.GetLayer(), burn_values=[1])
inside = mem.ReadAsArray() == 1
ndsm[~inside] = np.nan
log("nDSM %dx%d, persentil 50/90/99: %s" % (W, H, np.round(np.nanpercentile(ndsm, [50, 90, 99]), 2)))

drv = gdal.GetDriverByName("GTiff")
o = drv.Create(os.path.join(OUT, "nDSM_50cm.tif"), W, H, 1, gdal.GDT_Float32, ["COMPRESS=DEFLATE"])
o.SetGeoTransform(gt); o.SetProjection(srs)
b = o.GetRasterBand(1); b.SetNoDataValue(-9999); b.WriteArray(np.nan_to_num(ndsm, nan=-9999)); o = None

# ---------------------------------------------------------------- 2. ExG
rgb = gdal.Warp("", ORTHO, format="MEM", outputBounds=bounds, xRes=gt[1], yRes=-gt[5],
                srcSRS="EPSG:32750", dstSRS=srs, resampleAlg="near").ReadAsArray().astype("float32")
exg = (2 * rgb[1] - rgb[0] - rgb[2]) / (rgb.sum(0) + 1e-6)
del rgb
log("ExG selesai")


# ---------------------------------------------------------------- 3. filter (numpy murni, per blok baris)
def window_stat(a, k, fn, block=400):
    """Statistik jendela k x k (median/mean) dengan tepi direplikasi, diproses per blok."""
    r = k // 2
    p = np.pad(a, r, mode="edge")
    out = np.empty_like(a)
    for y0 in range(0, a.shape[0], block):
        y1 = min(y0 + block, a.shape[0])
        st = np.stack([p[y0 + dy:y1 + dy, dx:dx + a.shape[1]] for dy in range(k) for dx in range(k)])
        out[y0:y1] = fn(st, axis=0)
    return out


def disk(r):
    return [(dy, dx) for dy in range(-r, r + 1) for dx in range(-r, r + 1) if dy * dy + dx * dx <= r * r]


def morph(m, r, erode):
    p = np.pad(m, r, constant_values=not erode)
    out = np.ones_like(m) if erode else np.zeros_like(m)
    for dy, dx in disk(r):
        s = p[r + dy:r + dy + m.shape[0], r + dx:r + dx + m.shape[1]]
        out = (out & s) if erode else (out | s)
    return out


valid = np.isfinite(ndsm)
z = np.where(valid, ndsm, 0).astype("float32")
zm = window_stat(z, 3, np.median)
log("median 3x3 selesai")
mean5 = window_stat(zm, 5, np.mean)
sq5 = window_stat(zm * zm, 5, np.mean)
rough = np.sqrt(np.maximum(sq5 - mean5 * mean5, 0))
del mean5, sq5
exg_m = window_stat(exg, 5, np.median)
log("kekasaran & median ExG selesai")

cand = valid & (zm >= 3.0) & (exg_m <= 0.08)
cand = morph(morph(cand, 3, True), 3, False)    # opening disk r=3
cand = morph(morph(cand, 2, False), 2, True)    # closing disk r=2
log("mask kandidat: %.2f%% piksel" % (100 * cand.mean()))

# ---------------------------------------------------------------- 4. poligonisasi + filter bentuk
mk = gdal.GetDriverByName("MEM").Create("", W, H, 1, gdal.GDT_Byte)
mk.SetGeoTransform(gt); mk.SetProjection(srs)
mk.GetRasterBand(1).WriteArray(cand.astype("uint8"))
sr = osr.SpatialReference(); sr.ImportFromWkt(srs)
vdrv = ogr.GetDriverByName("MEM") or ogr.GetDriverByName("Memory")
vds = vdrv.CreateDataSource("")
vl = vds.CreateLayer("p", sr, ogr.wkbPolygon)
vl.CreateField(ogr.FieldDefn("v", ogr.OFTInteger))
gdal.Polygonize(mk.GetRasterBand(1), mk.GetRasterBand(1), vl, 0, ["8CONNECTED=8"])

polys = []
vl.ResetReading()
for f in vl:
    if f.GetField("v") != 1:      # hanya poligon piksel kandidat (bukan latar 0)
        continue
    g = QgsGeometry.fromWkt(f.GetGeometryRef().ExportToWkt())
    ext = QgsGeometry.fromPolygonXY([g.asPolygon()[0]])  # isi lubang (ambil ring luar)
    a = ext.area()
    if a < 200 or a > 100000:     # >10 ha bukan bangunan (sisa latar/batas data)
        continue
    if a / ext.convexHull().area() < 0.6:
        continue
    polys.append(ext)
log("poligon lolos luas & solidity: %d (luas maks %.0f m2)" % (len(polys), max(g.area() for g in polys)))

# rasterisasi ID poligon untuk statistik median per poligon
lab = gdal.GetDriverByName("MEM").Create("", W, H, 1, gdal.GDT_Int32)
lab.SetGeoTransform(gt); lab.SetProjection(srs)
pl = vds.CreateLayer("ids", sr, ogr.wkbPolygon)
pl.CreateField(ogr.FieldDefn("id", ogr.OFTInteger))
for i, g in enumerate(polys):
    ft = ogr.Feature(pl.GetLayerDefn()); ft.SetField("id", i + 1)
    ft.SetGeometry(ogr.CreateGeometryFromWkt(g.asWkt())); pl.CreateFeature(ft)
gdal.RasterizeLayer(lab, [1], pl, options=["ATTRIBUTE=id"])
L = lab.ReadAsArray()


def group_median(labels, values, n):
    m = (labels > 0) & np.isfinite(values)
    lv, vv = labels[m], values[m]
    order = np.lexsort((vv, lv)); lv, vv = lv[order], vv[order]
    starts = np.searchsorted(lv, np.arange(1, n + 1)); ends = np.searchsorted(lv, np.arange(1, n + 1), "right")
    return [np.median(vv[s:e]) if e > s else np.nan for s, e in zip(starts, ends)]


rmed = group_median(L, rough, len(polys))
nmed = group_median(L, ndsm, len(polys))

cl = QgsVectorLayer("Polygon?crs=EPSG:32750&field=id:integer&field=luas_m2:double&field=kekasaran:double"
                    "&field=ndsm_med:double", "Kandidat footprint (QGIS)", "memory")
pr = cl.dataProvider()
from qgis.core import QgsFeature
feats = []
for i, g in enumerate(polys):
    if not (rmed[i] <= 2.0 and round(float(nmed[i]), 2) >= 5.0):
        continue
    f = QgsFeature(cl.fields())
    f.setGeometry(g.simplify(1.0))
    f.setAttributes([len(feats) + 1, round(g.area(), 1), round(float(rmed[i]), 3), round(float(nmed[i]), 2)])
    feats.append(f)
pr.addFeatures(feats); cl.updateExtents()
log("KANDIDAT FOOTPRINT: %d" % len(feats))

# ---------------------------------------------------------------- 5. tinggi bangunan final (58 hasil QA)
fin = ogr.Open(FINAL)
fl = fin.GetLayer()
dtm_ds = gdal.Open(DTM)


def zonal(rds, layer, field_vals):
    r = gdal.GetDriverByName("MEM").Create("", rds.RasterXSize, rds.RasterYSize, 1, gdal.GDT_Int32)
    r.SetGeoTransform(rds.GetGeoTransform()); r.SetProjection(rds.GetProjection())
    gdal.RasterizeLayer(r, [1], layer, options=["ATTRIBUTE=_idx"])
    return r.ReadAsArray()


# layer sementara berisi indeks 1..n
tmp = vds.CreateLayer("fin", fl.GetSpatialRef(), ogr.wkbPolygon)
tmp.CreateField(ogr.FieldDefn("_idx", ogr.OFTInteger))
geoms = []
for i, f in enumerate(fl):
    ft = ogr.Feature(tmp.GetLayerDefn()); ft.SetField("_idx", i + 1)
    ft.SetGeometry(f.GetGeometryRef().Clone()); tmp.CreateFeature(ft)
    geoms.append(f.GetGeometryRef().ExportToWkt())
n = len(geoms)
Ld = zonal(dtm_ds, tmp, None)
dtm1 = nodata_to_nan(dtm_ds.GetRasterBand(1).ReadAsArray().astype("float32"), dtm_ds.GetRasterBand(1))
Ls = zonal(ds, tmp, None)
zb = group_median(Ld, dtm1, n)
p70 = []
for i in range(1, n + 1):
    v = dsm[Ls == i]; v = v[np.isfinite(v)]
    p70.append(np.percentile(v, 70) if v.size else np.nan)


def jenis(area, h):  # aturan sederhana usulan sendiri (sama dengan build_lod1.py)
    if h >= 40: return "Gedung tinggi (>=40 m)"
    if area >= 3000: return "Gedung/kompleks besar"
    if area >= 600: return "Gedung menengah"
    return "Bangunan rendah"


bl = QgsVectorLayer("Polygon?crs=EPSG:32750&field=id:string&field=nama:string&field=jenis:string"
                    "&field=tinggi_m:double&field=z_dasar:double&field=z_atap:double&field=luas_m2:double",
                    "Bangunan LOD1 (QGIS)", "memory")
bp = bl.dataProvider(); bf = []
for i in range(n):
    g = QgsGeometry.fromWkt(geoms[i]); h = p70[i] - zb[i]
    f = QgsFeature(bl.fields()); f.setGeometry(g)
    f.setAttributes(["BGN-%03d" % (i + 1), "Bangunan %03d" % (i + 1), jenis(g.area(), h),
                     round(float(h), 2), round(float(zb[i]), 2), round(float(p70[i]), 2), round(g.area(), 1)])
    bf.append(f)
bp.addFeatures(bf); bl.updateExtents()
hs = [f["tinggi_m"] for f in bf]
log("BANGUNAN LOD1: %d, tinggi min/median/maks %.1f / %.1f / %.1f m" % (n, min(hs), float(np.median(hs)), max(hs)))

# simpan ke GeoPackage
from qgis.core import QgsVectorFileWriter, QgsCoordinateTransformContext
for lyr, name in [(cl, "kandidat_footprint_qgis"), (bl, "bangunan_lod1_qgis")]:
    opt = QgsVectorFileWriter.SaveVectorOptions(); opt.driverName = "GPKG"
    QgsVectorFileWriter.writeAsVectorFormatV3(lyr, os.path.join(OUT, name + ".gpkg"),
                                              QgsCoordinateTransformContext(), opt)

# ---------------------------------------------------------------- 6. tampilkan di peta
prj = QgsProject.instance()
prj.addMapLayer(QgsRasterLayer(ORTHO, "Orthophoto 30 cm"))
nl = QgsRasterLayer(os.path.join(OUT, "nDSM_50cm.tif"), "nDSM (DSM_noveg - DTM)")
prj.addMapLayer(nl); prj.layerTreeRoot().findLayer(nl.id()).setItemVisibilityChecked(False)
cl2 = QgsVectorLayer(os.path.join(OUT, "kandidat_footprint_qgis.gpkg"), "Kandidat footprint (QGIS)", "ogr")
cl2.renderer().setSymbol(QgsFillSymbol.createSimple(
    {"color": "0,0,0,0", "outline_color": "255,40,40", "outline_width": "0.5"}))
prj.addMapLayer(cl2)
bl2 = QgsVectorLayer(os.path.join(OUT, "bangunan_lod1_qgis.gpkg"), "Bangunan LOD1 (QGIS)", "ogr")
bl2.renderer().setSymbol(QgsFillSymbol.createSimple(
    {"color": "255,220,0,60", "outline_color": "255,220,0", "outline_width": "0.8"}))
prj.addMapLayer(bl2)
iface.mapCanvas().setExtent(bl2.extent()); iface.mapCanvas().refresh()
log("SELESAI. Hasil di: " + OUT)
