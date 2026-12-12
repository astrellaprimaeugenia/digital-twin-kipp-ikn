"""Ekspor bangunan LOD1 sebagai model 3D (solid prisma) ke dua format standar:

1. CityJSON 1.1 (OGC Community Standard) -- model kota 3D, tiap bangunan = CityObject "Building"
   dengan geometri Solid LOD1 dan atribut. Koordinat UTM 50S (EPSG:32750), tinggi orthometrik (m).
   - Ledoux, H. dkk. (2019). CityJSON: a compact and easy-to-use encoding of the CityGML data
     model. Open Geospatial Data, Software and Standards 4:4.
2. glTF 2.0 biner (.glb, Khronos Group) -- format model 3D web yang dibaca langsung oleh CesiumJS.
   Koordinat lokal ENU (x = timur, y = atas, z = -utara; konvensi Y-up glTF) terhadap titik asal
   (lon0, lat0, h0 elipsoid). Tinggi elipsoid = tinggi orthometrik + N (EGM2008, 53,14 m).
   Tiap bangunan = satu node bernama ID, atribut disimpan di "extras".

LOD1 mengikuti Biljecki, Ledoux & Stoter (2016): prisma dari footprint, alas di z_dasar, atap
datar di z_atap. Poligon alas/atap ditriangulasi dengan ear clipping.

Pemakaian:
  python export_3d.py data/footprints_utm_terpilih.geojson app/data/buildings_lod1.geojson outdir
"""
import json
import math
import os
import struct
import sys
import numpy as np
from geo import utm_to_wgs84

N_GEOID = 53.14  # m, EGM2008 di pusat AOI (GeographicLib GeoidEval)
A, F = 6378137.0, 1 / 298.257223563
E2 = F * (2 - F)


def ring_area(r):
    x, y = r[:, 0], r[:, 1]
    return 0.5 * (np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def clean_ring(coords):
    r = np.array(coords, float)
    if np.allclose(r[0], r[-1]):
        r = r[:-1]
    keep = [0]
    for i in range(1, len(r)):  # buang titik duplikat berurutan
        if np.hypot(*(r[i] - r[keep[-1]])) > 1e-3:
            keep.append(i)
    r = r[keep]
    if ring_area(r) < 0:  # paksa berlawanan arah jarum jam (CCW) dilihat dari atas
        r = r[::-1]
    return r


def ear_clip(r):
    """Triangulasi poligon sederhana CCW (ear clipping). Kembalikan list (i, j, k)."""
    idx = list(range(len(r)))
    tris = []

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    def inside(p, a, b, c):
        return cross(a, b, p) >= 0 and cross(b, c, p) >= 0 and cross(c, a, p) >= 0

    guard = 0
    while len(idx) > 3 and guard < 10000:
        guard += 1
        n = len(idx)
        for k in range(n):
            i0, i1, i2 = idx[(k - 1) % n], idx[k], idx[(k + 1) % n]
            a, b, c = r[i0], r[i1], r[i2]
            if cross(a, b, c) <= 1e-9:
                continue  # sudut cekung/lurus
            if any(inside(r[j], a, b, c) for j in idx if j not in (i0, i1, i2)):
                continue
            tris.append((i0, i1, i2))
            idx.pop(k)
            break
        else:
            break  # tidak ada telinga (poligon tidak sederhana)
    if len(idx) == 3:
        tris.append(tuple(idx))
    return tris


def geodetic_to_ecef(lon, lat, h):
    lo, la = math.radians(lon), math.radians(lat)
    n = A / math.sqrt(1 - E2 * math.sin(la) ** 2)
    return np.array([(n + h) * math.cos(la) * math.cos(lo), (n + h) * math.cos(la) * math.sin(lo),
                     (n * (1 - E2) + h) * math.sin(la)])


def enu_matrix(lon0, lat0):
    lo, la = math.radians(lon0), math.radians(lat0)
    return np.array([[-math.sin(lo), math.cos(lo), 0],
                     [-math.sin(la) * math.cos(lo), -math.sin(la) * math.sin(lo), math.cos(la)],
                     [math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)]])


def build_solid(r, z0, z1):
    """Kembalikan (verts3d, faces) solid tertutup; tiap face = list indeks, normal ke luar."""
    n = len(r)
    v = [(x, y, z0) for x, y in r] + [(x, y, z1) for x, y in r]
    faces = [[i for i in range(n)][::-1]]          # alas, menghadap ke bawah
    faces.append([n + i for i in range(n)])        # atap, menghadap ke atas
    for i in range(n):
        j = (i + 1) % n
        faces.append([i, j, n + j, n + i])         # dinding, normal ke luar (ring CCW)
    return v, faces


def main():
    fp_path, attr_path, out = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(out, exist_ok=True)
    fps = json.load(open(fp_path))["features"]
    attrs = [f["properties"] for f in json.load(open(attr_path))["features"]]
    assert len(fps) == len(attrs), "jumlah footprint dan atribut harus sama"

    # ---------------- CityJSON ----------------
    verts, cobjs = [], {}
    solids = []
    for f, p in zip(fps, attrs):
        g = f["geometry"]
        coords = g["coordinates"][0] if g["type"] == "Polygon" else max(
            (pp[0] for pp in g["coordinates"]), key=lambda c: abs(ring_area(np.array(c))))
        r = clean_ring(coords)
        v, faces = build_solid(r, p["z_dasar"], p["z_atap"])
        base = len(verts)
        verts.extend(v)
        solids.append((p, r, v, faces))
        cobjs[p["id"]] = {
            "type": "Building",
            "attributes": {"nama": p["nama"], "jenis": p["jenis"], "tinggi_m": p["tinggi_m"],
                           "z_dasar": p["z_dasar"], "z_atap": p["z_atap"], "luas_m2": p["luas_m2"],
                           "sumber": p.get("sumber", "")},
            "geometry": [{"type": "Solid", "lod": "1",
                          "boundaries": [[[[base + i for i in fc]] for fc in faces]]}]}
    V = np.array(verts)
    tr = V.min(axis=0)
    Vi = np.round((V - tr) / 0.001).astype(int)
    cj = {"type": "CityJSON", "version": "1.1",
          "transform": {"scale": [0.001, 0.001, 0.001], "translate": tr.round(3).tolist()},
          "metadata": {"referenceSystem": "https://www.opengis.net/def/crs/EPSG/0/32750",
                       "title": "Bangunan LOD1 KIPP IKN (tinggi orthometrik, m)",
                       "geographicalExtent": V.min(0).round(3).tolist() + V.max(0).round(3).tolist()},
          "CityObjects": cobjs, "vertices": Vi.tolist()}
    json.dump(cj, open(os.path.join(out, "bangunan_lod1.city.json"), "w"), ensure_ascii=False)

    # ---------------- glTF (.glb) ----------------
    allx = V[:, 0].mean(); ally = V[:, 1].mean()
    lon0, lat0 = utm_to_wgs84(allx, ally)
    h0 = float(V[:, 2].min()) + N_GEOID
    o = geodetic_to_ecef(lon0, lat0, h0)
    R = enu_matrix(lon0, lat0)
    bin_parts, accessors, views, meshes, nodes = [], [], [], [], []
    offset = 0

    def add_view(data, target):
        nonlocal offset
        pad = (-len(data)) % 4
        bin_parts.append(data + b"\x00" * pad)
        views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(data), "target": target})
        offset += len(data) + pad
        return len(views) - 1

    for p, r, v, faces in solids:
        # vertex per face (flat shading): posisi + normal
        pos, nor, ind = [], [], []
        enu = []
        for x, y, z in v:
            lon, lat = utm_to_wgs84(x, y)
            e = R @ (geodetic_to_ecef(lon, lat, z + N_GEOID) - o)
            enu.append((e[0], e[2], -e[1]))  # glTF Y-up: (timur, atas, -utara)
        enu = np.array(enu)
        nb = len(r)
        for fi, fc in enumerate(faces):
            if fi < 2:  # alas/atap: triangulasi poligon 2D
                tris = ear_clip(r)
                if fi == 0:
                    tris = [(c, b, a) for a, b, c in tris]  # alas dibalik (normal ke bawah)
                    ids = [[t[0], t[1], t[2]] for t in tris]
                else:
                    ids = [[nb + t[0], nb + t[1], nb + t[2]] for t in tris]
            else:
                a, b, c, d = fc
                ids = [[a, b, c], [a, c, d]]
            for t in ids:
                p0, p1, p2 = enu[t[0]], enu[t[1]], enu[t[2]]
                nrm = np.cross(p1 - p0, p2 - p0)
                ln = np.linalg.norm(nrm)
                if ln < 1e-9:
                    continue
                nrm /= ln
                for q in (p0, p1, p2):
                    ind.append(len(pos)); pos.append(q); nor.append(nrm)
        pos = np.array(pos, np.float32); nor = np.array(nor, np.float32); ind = np.array(ind, np.uint32)
        vp = add_view(pos.tobytes(), 34962); vn = add_view(nor.tobytes(), 34962); vi = add_view(ind.tobytes(), 34963)
        accessors += [
            {"bufferView": vp, "componentType": 5126, "count": len(pos), "type": "VEC3",
             "min": pos.min(0).tolist(), "max": pos.max(0).tolist()},
            {"bufferView": vn, "componentType": 5126, "count": len(nor), "type": "VEC3"},
            {"bufferView": vi, "componentType": 5125, "count": len(ind), "type": "SCALAR"}]
        k = len(accessors)
        meshes.append({"name": p["id"], "primitives": [{"attributes": {"POSITION": k - 3, "NORMAL": k - 2},
                                                        "indices": k - 1, "material": 0}]})
        nodes.append({"name": p["id"], "mesh": len(meshes) - 1, "extras": p})

    gltf = {"asset": {"version": "2.0", "generator": "KIPP IKN export_3d.py"},
            "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes,
            "materials": [{"name": "bangunan", "pbrMetallicRoughness": {
                "baseColorFactor": [0.82, 0.84, 0.88, 1.0], "metallicFactor": 0.0, "roughnessFactor": 0.9}}],
            "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": offset}],
            "extras": {"origin_lon": lon0, "origin_lat": lat0, "origin_h_ellipsoid": h0,
                       "catatan": "ENU lokal, Y-up; tempatkan dengan eastNorthUpToFixedFrame(origin)"}}
    js = json.dumps(gltf, ensure_ascii=False).encode("utf-8")
    js += b" " * ((-len(js)) % 4)
    binb = b"".join(bin_parts)
    glb = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(binb))
    glb += struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(binb), 0x004E4942) + binb
    open(os.path.join(out, "bangunan_lod1.glb"), "wb").write(glb)
    json.dump({"lon": lon0, "lat": lat0, "h": h0}, open(os.path.join(out, "bangunan_lod1_origin.json"), "w"))
    print("CityJSON & GLB:", len(solids), "bangunan; origin", round(lon0, 7), round(lat0, 7), round(h0, 2))


if __name__ == "__main__":
    main()
