import math, os, struct, subprocess, sys

IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
sys.path.insert(0, IMP)
import zdr, rsc8

DONOR_DR = os.path.join(IMP, "donor", "Prop_Am_Camera_Action_01a.#dr")
CUSTOM_ZDR = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream\addon\cs2_dust2_custom.zdr"
OR_EXE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\tools\openrage\openrage-v0.9.0-windows-x86_64\openrage.exe"
GAME = r"C:\Users\USER\Downloads\GTA6.Xbox.v1.0.2.1-CYBERLEEK"

cus_raw = open(CUSTOM_ZDR, "rb").read()
_, _, sf, _ = struct.unpack_from("<4I", cus_raw, 0)
ss = sf & rsc8.SYSTEM_SIZE_MASK
res_c = zdr.Resource(cus_raw[16:], ss)
dr_c = zdr.Drawable(res_c)

print("=== 1. ALL 4 LODs MODEL BOXES ===")
for li, lod in enumerate(dr_c.lods):
    if lod:
        mdl = lod[0]
        ball = res_c.sp(mdl.at + 24)
        print(f"  LOD {li} model.at=0x{mdl.at:x} ball={hex(ball) if ball is not None else 'None'}:")
        if ball is not None:
            for gi in range(len(mdl.geometries) + 1):
                vals = [round(x, 2) for x in struct.unpack_from("<8f", res_c.sys, ball + gi * 32)]
                print(f"    box[{gi}]: {vals}")

print("\n=== 2. INSPECT +0xB0 TABLE (0x3E30) & +0xC8 (0x36A0) & +0xA8 (0x5900) ===")
for name, off in [("+0x08 (phBound?)", res_c.sp(0x08)), ("+0x18 (skel?)", res_c.sp(0x18)), ("+0xA8", res_c.sp(0xA8)), ("+0xB0", res_c.sp(0xB0)), ("+0xC8", res_c.sp(0xC8))]:
    print(f"  {name} -> {hex(off) if off is not None else 'None'}")
    if off is not None:
        words = struct.unpack_from("<12I", res_c.sys, off)
        floats = struct.unpack_from("<12f", res_c.sys, off)
        print("    u32:", [hex(w) for w in words])
        print("    f32:", [round(f, 4) if abs(f) < 1e5 else "big" for f in floats])

print("\n=== 3. OPENRAGE LIST PROPS FOLDERS ===")
r = subprocess.run([OR_EXE, "--game", GAME, "list", "levels.rpf/levels/americas/props"], capture_output=True, text=True)
print((r.stdout + r.stderr)[:1000])

print("\n=== 4. CHECK de_dust2_gta6.obj NORMAL FACING AROUND LANDMARKS ===")
obj = os.path.join(IMP, "de_dust2_gta6.obj")
vs, tris = [], []
for line in open(obj):
    if line.startswith("v "):
        vs.append(tuple(map(float, line.split()[1:4])))
    elif line.startswith("f "):
        pts = [int(p.split("/")[0]) - 1 for p in line.split()[1:]]
        tris.append((pts[0], pts[1], pts[2]))

for label, (px, py, pz) in [("T-Spawn", (-26, -45, 4.2)), ("Mid", (1, -5, 0.5)), ("Site A", (32, 28, 1.0))]:
    toward, away = 0, 0
    for a, b, c in tris:
        p0, p1, p2 = vs[a], vs[b], vs[c]
        cx, cy, cz = (p0[0]+p1[0]+p2[0])/3, (p0[1]+p1[1]+p2[1])/3, (p0[2]+p1[2]+p2[2])/3
        if math.dist((cx, cy, cz), (px, py, pz)) > 18.0:
            continue
        ux, uy, uz = p1[0]-p0[0], p1[1]-p0[1], p1[2]-p0[2]
        wx, wy, wz = p2[0]-p0[0], p2[1]-p0[1], p2[2]-p0[2]
        nx, ny, nz = uy*wz-uz*wy, uz*wx-ux*wz, ux*wy-uy*wx
        vx, vy, vz = px-cx, py-cy, pz-cz
        if nx*vx + ny*vy + nz*vz > 0:
            toward += 1
        else:
            away += 1
    print(f"  Near {label} (r<18m): facing_player={toward}, facing_away={away}")
