import os
import sys
import subprocess
import struct
import collections

sys.path.insert(0, r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import")
import zdr
import rsc8
import map_types

donor_dr_path = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import\donor\Prop_Am_Camera_Action_01a.#dr"
donor_typ_path = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import\donor\am_electronics.#typ"
obj_path = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import\de_dust2_embree.obj"
or_exe = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\tools\openrage\openrage-v0.9.0-windows-x86_64\openrage.exe"
game_dir = r"C:\Users\USER\Downloads\GTA6.Xbox.v1.0.2.1-CYBERLEEK"

donor_dr = open(donor_dr_path, "rb").read()
donor_typ = open(donor_typ_path, "rb").read()
print("=== DONOR SIZES ===")
print("donor_dr:", len(donor_dr), "donor_typ:", len(donor_typ))

print("\n=== OPENRAGE INFO ===")
for rel in [
    "levels.rpf/levels/americas/props/electronics/am_electronics.rpf/Prop_Am_Camera_Action_01a.#dr",
    "levels.rpf/levels/americas/props/electronics/am_electronics_metadata.rpf/am_electronics.#typ",
]:
    r = subprocess.run([or_exe, "--game", game_dir, "info", rel], capture_output=True, text=True)
    print(f"[{rel.split('/')[-1]}] rc={r.returncode}")
    print((r.stdout + r.stderr).strip()[:500])

print("\n=== CBaseArchetypeDef IN am_electronics.#typ ===")
m = map_types.Meta(donor_typ)
arr, ptrs = map_types._archetypes(m)
p = map_types._find(m, ptrs, "prop_am_camera_action_01a")
at = m.where(p)
size, fields = m.structs[map_types.meta_hash("CBaseArchetypeDef")]
print("CBaseArchetypeDef size:", size, "fields:", len(fields))
for fname in [
    "name", "assetName", "lodDist", "hdTextureDist", "bbMin", "bbMax",
    "bsCentre", "bsRadius", "physicsDictionary", "textureDictionary",
    "drawableDictionary", "clipDictionary", "flags", "specialAttribute",
    "assetType", "guid", "id",
]:
    h = map_types.meta_hash(fname)
    if h in fields:
        off, ftype = fields[h]
        extra = ""
        if fname in ("lodDist", "hdTextureDist", "bsRadius"):
            extra = f" f32={struct.unpack_from('<f', m.s, at+off)[0]:.4f}"
        elif fname in ("bbMin", "bbMax", "bsCentre"):
            extra = f" v3={tuple(round(x, 4) for x in struct.unpack_from('<3f', m.s, at+off))}"
        elif fname in ("flags", "specialAttribute", "assetType", "name", "assetName", "physicsDictionary", "textureDictionary"):
            extra = f" u32=0x{struct.unpack_from('<I', m.s, at+off)[0]:08X}"
        elif fname in ("guid", "id"):
            extra = f" u64=0x{struct.unpack_from('<Q', m.s, at+off)[0]:016X}"
        print(f"  {fname:20s} off=0x{off:03x} ({off:3d}) type={ftype}{extra}")

print("\n=== DONOR DRAWABLE SHADERS & LODS ===")
res = zdr.Resource(donor_dr, 0x00005DAB & rsc8.SYSTEM_SIZE_MASK)
dr = zdr.Drawable(res)
print("shader_count:", dr.shader_count, "shader_names:", [hex(x) for x in dr.shader_names])
for li, lod in enumerate(dr.lods):
    if lod:
        print(f"  LOD {li}:", [(len(mdl.geometries), mdl.shaders) for mdl in lod])

print("\n=== DE_DUST2 EMBREE OBJ MATERIALS ===")
vs = []
vns = []
mats = collections.defaultdict(lambda: {"tris": 0, "horiz": 0, "vert": 0, "ys": [], "xs": [], "zs": []})
cur = "default"
for line in open(obj_path, "r", errors="ignore"):
    if line.startswith("v "):
        a = line.split()
        vs.append((float(a[1]), float(a[2]), float(a[3])))
    elif line.startswith("vn "):
        a = line.split()
        vns.append((float(a[1]), float(a[2]), float(a[3])))
    elif line.startswith("usemtl "):
        cur = line[7:].strip()
    elif line.startswith("f "):
        parts = line.split()[1:]
        v_ids = [int(pt.split("/")[0]) - 1 for pt in parts]
        for k in range(1, len(v_ids) - 1):
            p0, p1, p2 = vs[v_ids[0]], vs[v_ids[k]], vs[v_ids[k + 1]]
            ux, uy, uz = p1[0]-p0[0], p1[1]-p0[1], p1[2]-p0[2]
            wx, wy, wz = p2[0]-p0[0], p2[1]-p0[1], p2[2]-p0[2]
            nx, ny, nz = uy*wz-uz*wy, uz*wx-ux*wz, ux*wy-uy*wx
            mag = (nx*nx + ny*ny + nz*nz) ** 0.5
            if mag > 1e-9:
                ny_abs = abs(ny) / mag
            else:
                ny_abs = 0.0
            d = mats[cur]
            d["tris"] += 1
            if ny_abs > 0.7:
                d["horiz"] += 1
            else:
                d["vert"] += 1
            cy = (p0[1] + p1[1] + p2[1]) / 3.0
            cx = (p0[0] + p1[0] + p2[0]) / 3.0
            cz = (p0[2] + p1[2] + p2[2]) / 3.0
            d["ys"].append(cy)
            d["xs"].append(cx)
            d["zs"].append(cz)

xs = [v[0] for v in vs]
ys = [v[1] for v in vs]
zs = [v[2] for v in vs]
print(f"Total verts={len(vs)} vns={len(vns)} total_tris={sum(d['tris'] for d in mats.values())}")
print(f"Raw bounds (Y-up): X=[{min(xs):.2f}, {max(xs):.2f}], Y=[{min(ys):.2f}, {max(ys):.2f}], Z=[{min(zs):.2f}, {max(zs):.2f}]")
for name, d in sorted(mats.items(), key=lambda kv: -kv[1]["tris"]):
    t = d["tris"]
    avg_y = sum(d["ys"]) / t
    print(f"  {name:22s} tris={t:4d} horiz={100*d['horiz']/t:5.1f}% y=[{min(d['ys']):5.1f},{max(d['ys']):5.1f}] avgY={avg_y:5.1f}")

print("\n=== CHECK IF OBJ HAS UVs ===")
has_vt = sum(1 for line in open(obj_path, "r", errors="ignore") if line.startswith("vt "))
print("vt lines:", has_vt)
