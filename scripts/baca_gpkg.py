"""Baca poligon dari GeoPackage (tanpa GDAL): header GPKG + WKB Polygon/MultiPolygon (2D/Z)."""
import sqlite3, struct, json, sys

def wkb_polys(b, o=0):
    bo = "<" if b[o] == 1 else ">"
    t = struct.unpack_from(bo + "I", b, o + 1)[0]; o += 5
    base, dim = t % 1000, 2 + (1 if (t // 1000) in (1, 2) else 0) + (1 if t // 1000 == 3 else 0)
    if t & 0x80000000: base, dim = t & 0xFF, 3
    if base == 3:
        nr = struct.unpack_from(bo + "I", b, o)[0]; o += 4; rings = []
        for _ in range(nr):
            n = struct.unpack_from(bo + "I", b, o)[0]; o += 4
            pts = [struct.unpack_from(bo + "d" * dim, b, o + i * 8 * dim)[:2] for i in range(n)]
            o += n * 8 * dim; rings.append([list(p) for p in pts])
        return [rings], o
    if base == 6:
        n = struct.unpack_from(bo + "I", b, o)[0]; o += 4; out = []
        for _ in range(n):
            p, o = wkb_polys(b, o); out += p
        return out, o
    raise ValueError("tipe WKB %d belum didukung" % t)

def read(path, table=None):
    c = sqlite3.connect(path)
    table = table or c.execute("select table_name from gpkg_contents where data_type='features'").fetchone()[0]
    gcol = c.execute("select column_name from gpkg_geometry_columns where table_name=?", (table,)).fetchone()[0]
    cols = [r[1] for r in c.execute(f"pragma table_info('{table}')")]
    feats = []
    for row in c.execute(f"select * from '{table}'"):
        d = dict(zip(cols, row)); g = d.pop(gcol)
        if not g: continue
        flags = g[3]; empty = (flags >> 4) & 1; env = (flags >> 1) & 7
        if empty: continue
        o = 8 + {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[env]
        polys, _ = wkb_polys(g, o)
        for p in polys:
            feats.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": p}, "properties": d})
    return feats

if __name__ == "__main__":
    f = read(sys.argv[1])
    json.dump({"type": "FeatureCollection", "features": f}, open(sys.argv[2], "w"))
    print(len(f), "poligon")
