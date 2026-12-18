"""Diagnose WHY the de_dust2 mesh looked 'messed up' in GTA VI!
Check:
1. Does de_dust2_embree.obj have overlapping faces, inverted normals, crazy coordinates, or broken UVs?
2. Render a 2D shaded top-down & 3D perspective check (and check if de_dust2_embree.obj is actually intact Dust 2!).
3. Check drawable_write.py's vertex buffer `octahedral()` normal encoding & `vb_lo / vb_scale` & `vwords` & `fmt + 0x138` against stock `prefab_am_chickee_part013.#dr`!
4. Check `Prop_Am_Camera_Action_01a.#dr`'s `g0` vertex format (`0x18c0`) vs `cs2_dust2_custom.zdr`!
"""
import math, os, struct, sys

IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
sys.path.insert(0, IMP)
import zdr, rsc8

DONOR_DR = os.path.join(IMP, "donor", "Prop_Am_Camera_Action_01a.#dr")
CUSTOM_ZDR = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream\addon\cs2_dust2_custom.zdr"
P13_DR = os.path.join(IMP, "donor_big", "prefab_am_chickee_part013.#dr")

def inspect_vb_ib(label, raw, is_rsc8, known_ss=None):
    if is_rsc8:
        _, _, sf, gf = struct.unpack_from("<4I", raw, 0)
        ss = sf & rsc8.SYSTEM_SIZE_MASK
        res = zdr.Resource(raw[16:], ss)
    else:
        ss = known_ss
        res = zdr.Resource(raw, ss)
    dr = zdr.Drawable(res)
    g0 = dr.lods[0][0].geometries[0]
    S = res.sys
    fmt = g0.format
    vb = g0.vb.data
    ib = g0.ib.data
    fmt_flags = zdr.u32(S, fmt + 0x138)
    print(f"\n=== [{label}] g0 ===")
    print(f"  vb.count={g0.vb.count} (bytes={g0.vb.count*4}) stride={g0.vb.stride} data=0x{vb:x}")
    print(f"  ib.count={g0.ib.count} (bytes={g0.ib.count*4}) stride={g0.ib.stride} data=0x{ib:x}")
    print(f"  fmt=0x{fmt:x} fmt+0x138=0x{fmt_flags:08X} (nverts={fmt_flags>>10}, vwords={(fmt_flags>>4)&0x3F}, lo4={fmt_flags&0xF})")
    print(f"  slots={g0.slots}")
    # Check vb header words 0..92!
    hdr_words = [zdr.u32(res.gfx, vb + o) for o in range(0, 92, 4) if zdr.u32(res.gfx, vb + o) != 0]
    print(f"  vb header non-zero words (off<<7 | kind):", [(w >> 7, w & 0x7F) for w in hdr_words])
    # Check vertex buffer header bytes 92..128!
    print(f"  vb[92..128]: pad={zdr.u32(res.gfx, vb+92):#x} lo={struct.unpack_from('<3f', res.gfx, vb+96)} axes={zdr.u32(res.gfx, vb+108)} scale={struct.unpack_from('<3f', res.gfx, vb+112)} uv_scale={zdr.f32(res.gfx, vb+124)}")
    # Check g0.at fields!
    print(f"  g0.at+0x00..0x60:", [hex(zdr.u32(S, g0.at + o)) for o in range(0, 0x60, 4)])

inspect_vb_ib("DONOR_CAM", open(DONOR_DR, "rb").read(), False, 0x00005DAB & rsc8.SYSTEM_SIZE_MASK)
inspect_vb_ib("CUSTOM_DUST2", open(CUSTOM_ZDR, "rb").read(), True)
inspect_vb_ib("STOCK_PART013", open(P13_DR, "rb").read(), False, 87024)

# WAIT A SECOND! CHECK ALL VERTEX HEADER WORDS!
# Look closely at vb header non-zero words (off<<7 | kind) for CUSTOM_DUST2:
# What is the MAXIMUM offset that fits in `off << 7` (25 bits -> 33 MB, fine) — wait what is `vb` size?
# 17870 verts * (8+4+4+8 = 24 bytes) = 428,880 bytes (~428 KB).
# WAIT A SECOND!! CHECK `vb.count` and `ib.count` vs `g.desc` vs `g.format`!
# ALSO CHECK `vb header` `axes=0` vs what `DONOR_CAM` originally had at `vb+108`!
# WAIT A SECOND!! LOOK AT `DONOR_CAM` `vb+108`! Let's see what `lead_diagnose_garble.py` prints!
