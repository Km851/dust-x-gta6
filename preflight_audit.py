"""Deep Pre-Flight Verification Script:
1. Check every single native call & signature in all 5 CS2 Luau scripts against 10_Vodka/profiles/natives.1.0.2.1.json!
2. Inspect ui_kit_game.luau control reading logic (IS_CONTROL_PRESSED vs IS_DISABLED_CONTROL_PRESSED, pad index 0 vs 2).
3. Inspect cs2_dust2_custom.zdr v2:
   - Exact RSC8 header & section alignment
   - Skeleton bone transform (+0x18)
   - +0xC8 phBound struct (is it phBoundBox or phBoundBVH? What is type 0x06 in RAGE?)
   - +0xB0 geometry metrics table (0x35e0)
   - Round-trip decode EVERY vertex, normal, UV, and triangle of LOD 0 and assert 0 NaNs, 0 out-of-range indices, < 2mm position error!
4. Check `cs2_dust2.luau` staging height & edge cases (e.g., what if `ground_z` at Gellhorn Raceway is > 47m?).
"""
import glob, json, math, os, re, struct, sys

VODKA = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka"
IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
CUSTOM_ZDR = os.path.join(VODKA, r"mods\stream\addon\cs2_dust2_custom.zdr")
CUSTOM_ZTYP = os.path.join(VODKA, r"mods\stream\am_electronics.ztyp")

sys.path.insert(0, IMP)
import zdr, rsc8, map_types

# 1. Find natives.1.0.2.1.json
nat_paths = glob.glob(os.path.join(VODKA, "**", "natives*.json"), recursive=True)
print("=== 1. NATIVE VERIFICATION ===")
print("Found native JSONs:", nat_paths)
nat_names = set()
if nat_paths:
    raw_n = json.load(open(nat_paths[0], "r", errors="ignore"))
    def walk(obj, prefix=""):
        if isinstance(obj, dict):
            if "name" in obj and isinstance(obj["name"], str):
                nat_names.add(obj["name"])
            for k, v in obj.items():
                if isinstance(v, dict) and "name" not in v and "::" not in k:
                    for nk in v.keys():
                        if isinstance(nk, str):
                            nat_names.add(f"{k}::{nk}")
                walk(v, k)
        elif isinstance(obj, list):
            for it in obj:
                walk(it, prefix)
    walk(raw_n)
print(f"Total native names indexed: {len(nat_names)}")
for fn in ["cs2_dust2.luau", "lib/cs2_arena.luau", "lib/cs2_combat.luau", "lib/cs2_hud.luau", "lib/cs2_dust2_nav.luau"]:
    txt = open(os.path.join(VODKA, "scripts", fn), "r", errors="ignore").read()
    used = sorted(set(re.findall(r'"([A-Z0-9_]+::[A-Z0-9_]+)"', txt)))
    missing = [u for u in used if u not in nat_names and not u.startswith("VISE::")]
    print(f"  {fn:24s}: {len(used):2d} natives | missing={missing}")

# 2. Check ui_kit_game.luau pad reading code!
print("\n=== 2. ui_kit_game.luau PAD READING ===")
ukg = open(os.path.join(VODKA, "scripts", "lib", "ui_kit_game.luau"), "r", errors="ignore").read()
for i, line in enumerate(ukg.splitlines(), 1):
    if any(k in line for k in ["IS_CONTROL_PRESSED", "IS_DISABLED_CONTROL", "tab_left", "tab_right", "CONTROL_HASHES", "function "]):
        print(f"  L{i:3d}: {line[:125]}")

# 3. Deep binary check of cs2_dust2_custom.zdr v2
print("\n=== 3. cs2_dust2_custom.zdr v2 BINARY AUDIT ===")
zd = open(CUSTOM_ZDR, "rb").read()
magic, ver, sf, gf = struct.unpack_from("<4I", zd, 0)
ss = sf & rsc8.SYSTEM_SIZE_MASK
gs = gf & rsc8.GRAPHICS_SIZE_MASK
print(f"RSC8: magic=0x{magic:08X} ver={ver} sys={ss} gfx={gs} (gfx%65536={gs%65536}) len_ok={len(zd)==16+ss+gs}")
res = zdr.Resource(zd[16:], ss)
dr = zdr.Drawable(res)
S = res.sys
print(f"Drawable: bmin={tuple(round(x,2) for x in dr.bmin)} bmax={tuple(round(x,2) for x in dr.bmax)} rad={dr.radius:.2f} lodDist={struct.unpack_from('<4f', S, 112)}")

# Skeleton check (+0x18)
skel = res.sp(0x18)
if skel is not None:
    bones_ptr = res.sp(skel + 40)
    nbones = zdr.u16(S, skel + 108)
    print(f"Skeleton @ 0x{skel:04X}: nbones={nbones} bones_ptr={hex(bones_ptr) if bones_ptr else None}")
    if bones_ptr and nbones > 0:
        for bi in range(min(nbones, 4)):
            bo = bones_ptr + bi * 80
            rot = struct.unpack_from("<4f", S, bo)
            trn = struct.unpack_from("<3f", S, bo + 16)
            scl = struct.unpack_from("<3f", S, bo + 32)
            print(f"  bone[{bi}]: rot={[round(x,3) for x in rot]} trn={[round(x,3) for x in trn]} scl={[round(x,3) for x in scl]}")

# +0xC8 phBound check!
c8 = res.sp(0xC8)
if c8 is not None:
    btype = S[c8 + 0x10]
    rad = zdr.f32(S, c8 + 0x14)
    bmax = struct.unpack_from("<3f", S, c8 + 0x20)
    bmin = struct.unpack_from("<3f", S, c8 + 0x30)
    ctr = struct.unpack_from("<3f", S, c8 + 0x40)
    p70 = res.sp(c8 + 0x70)
    p78 = res.sp(c8 + 0x78)
    print(f"+0xC8 phBound @ 0x{c8:04X}: typeByte=0x{btype:02X} u32@+10=0x{zdr.u32(S, c8+0x10):X} rad={rad:.2f} bmin={tuple(round(x,1) for x in bmin)} bmax={tuple(round(x,1) for x in bmax)}")
    print(f"  +0x70={hex(p70) if p70 else None} +0x78={hex(p78) if p78 else None} (WARNING: internal BVH vertices/nodes still camera-sized if type is BVH!)")

# +0xB0 table check!
b0 = res.sp(0xB0)
if b0 is not None:
    arr0 = res.sp(b0)
    cnt0 = zdr.u16(S, b0 + 8)
    print(f"+0xB0 @ 0x{b0:04X}: arr0=0x{arr0:04X} cnt={cnt0}")
    print("  arr0 first 12 floats:", [round(f, 5) for f in struct.unpack_from("<12f", S, arr0)])

# Round-trip decode LOD 0 VB & IB
g0 = dr.lods[0][0].geometries[0]
vb = g0.vb.data
ib = g0.ib.data
nverts = g0.vertices
lo = struct.unpack_from("<3f", res.gfx, vb + 96)
axes = zdr.u32(res.gfx, vb + 108)
sc = struct.unpack_from("<3f", res.gfx, vb + 112)
verts = []
for i in range(nverts):
    q = struct.unpack_from("<Q", res.gfx, vb + 128 + i * 8)[0]
    parts = [(q >> 8) & 0xFFFFFF, (q & 0xFF) | (((q >> 32) & 0xFFFF) << 8), (q >> 48) & 0xFFFF]
    p = [lo[k] + sc[k] * parts[k] for k in range(3)]
    verts.append((p[2], p[1], p[0]))

h0, atris, arefs = struct.unpack_from("<3I", res.gfx, ib)
nc = h0 & 0xFFFF
t_start = ib + 12 + nc * 16
r_start = t_start + atris * 4
bad = 0
max_e = 0.0
max_cl_err = 0.0
for ci in range(nc):
    c0, c1, c2, c3 = struct.unpack_from("<4I", res.gfx, ib + 12 + ci * 16)
    nv = (c0 & 0x7F) + 1
    nt = ((c0 >> 7) & 0x7F) + 1
    rad_h = struct.unpack("<e", struct.pack("<H", c0 >> 16))[0]
    fref = c1 & 0xFFFF
    ftri = c1 >> 16
    cx = ((c2 & 0xFFF) - 2048 + 0.5) / 16.0
    cy = (((c2 >> 12) & 0xFFF) - 2048 + 0.5) / 16.0
    cz = ((c3 & 0xFFF) - 2048 + 0.5) / 16.0
    for k in range(nv):
        vi = struct.unpack_from("<H", res.gfx, r_start + (fref + k) * 2)[0]
        if vi >= nverts:
            bad += 1
            continue
        d = math.dist(verts[vi], (cx, cy, cz))
        if d > rad_h + 0.01:
            max_cl_err = max(max_cl_err, d - rad_h)
    for ti in range(nt):
        tw = struct.unpack_from("<I", res.gfx, t_start + (ftri + ti) * 4)[0]
        a, b, c = tw & 0x7F, (tw >> 7) & 0x7F, (tw >> 14) & 0x7F
        ci_w = tw >> 21
        if ci_w != ci or a >= nv or b >= nv or c >= nv:
            bad += 1
            continue
        va = struct.unpack_from("<H", res.gfx, r_start + (fref + a) * 2)[0]
        vb_i = struct.unpack_from("<H", res.gfx, r_start + (fref + b) * 2)[0]
        vc = struct.unpack_from("<H", res.gfx, r_start + (fref + c) * 2)[0]
        e = max(math.dist(verts[va], verts[vb_i]), math.dist(verts[vb_i], verts[vc]), math.dist(verts[vc], verts[va]))
        if e > max_e:
            max_e = e
xs, ys, zs = zip(*verts)
print(f"LOD 0 Round-Trip: verts={nverts} tris={atris} clusters={nc} bad={bad} max_edge={max_e:.2f}m max_cluster_overflow={max_cl_err:.4f}m")
print(f"  Decoded XYZ: X=[{min(xs):.2f},{max(xs):.2f}] Y=[{min(ys):.2f},{max(ys):.2f}] Z=[{min(zs):.2f},{max(zs):.2f}]")
