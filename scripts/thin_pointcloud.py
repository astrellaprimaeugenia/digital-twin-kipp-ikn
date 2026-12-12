# Jalankan di QGIS Python Console:
# exec(open(r"D:\Semester 5\KEMBARAN DIGITAL\FINPRO\thin_pointcloud.py", encoding="utf-8").read())
#
# Menipiskan point cloud terklasifikasi (ambil 1 dari tiap N titik) untuk ditampilkan di web.
# Kelas dan warna RGB asli tetap tersimpan. Hasil: OLAHAN\pointcloud_thin.las (tidak terkompresi).
import os, time, processing
from qgis.core import QgsApplication

FOLDER = r"D:\Semester 5\KEMBARAN DIGITAL\FINPRO\OLAHAN"
INP = os.path.join(FOLDER, "KIPP_IKN_25CM_classified_ground_v2.laz")
OUT = os.path.join(FOLDER, "pointcloud_thin.las")
N = 250   # 364,7 juta / 250 ≈ 1,46 juta titik

alg = "pdal:thinbydecimate"
if QgsApplication.processingRegistry().algorithmById(alg) is None:
    print("Algoritma", alg, "tidak ada. Algoritma PDAL yang tersedia:")
    print([a.id() for a in QgsApplication.processingRegistry().algorithms() if a.id().startswith("pdal:")])
else:
    t0 = time.time()
    print("Menipiskan", INP, "... (bisa beberapa menit, QGIS terlihat diam itu normal)")
    res = processing.run(alg, {"INPUT": INP, "POINTS_NUMBER": N, "OUTPUT": OUT})
    print("SELESAI dalam %.0f detik ->" % (time.time() - t0), res["OUTPUT"],
          "%.1f MB" % (os.path.getsize(OUT) / 1e6))
