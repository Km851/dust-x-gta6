"""Check:
1. ui_kit_game.luau L1-128 (exact pad reading & disable behavior)
2. +0xB0 arr0 floats & +0xC8 phBound internals on part009, part013, and DONOR_CAM (and check if any stock prop has +0xC8 == None!)
3. Check what openrage/RAGE says about +0xC8 type 0x06 (is +0xC8 a phBoundBVH or phBoundComposite whose quantum breaks if only bbMin/bbMax are patched?)
4. Check actual surface area & triangle sanity of our decoded cs2_dust2_custom.zdr v2!
"""
import math, os, struct, sys

VODKA = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka"
IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
sys.path.insert(0, IMP)
import zdr, rsc8

print("=== 1. ui_kit_game.luau L1..128 ===")
lines = open(os.path.join(VODKA, "scripts", "lib", "ui_kit_game.luau"), "r", errors="ignore").read().splitlines()
for i, l in enumerate(lines[:128], 1):
    print(f"  {i:3d}: {l}")

print("\n=== 2. COMPARE +0xB0 AND +0xC8 ON DONOR_CAM vs PART009 vs PART013 ===")
for label, fp, ss in [
    ("DONOR_CAM", os.path.join(IMP, "donor", "Prop_Am_Camera_Action_01a.#dr"), 0x00005DAB & rsc8.SYSTEM_SIZE_MASK),
    ("PART009", os.path.join(IMP, "donor_big", "prefab_am_chickee_part009.#dr"), 21840),
    ("PART013", os.path.join(IMP, "donor_big", "prefab_am_chickee_part013.#dr"), 87024),
]:
    raw = open(fp, "rb").read()
    r = zdr.Resource(raw, ss)
    dr = zdr.Drawable(r)
    S = r.sys
    b0 = r.sp(0xB0)
    c8 = r.sp(0xC8)
    print(f"\n[{label}] bmin={tuple(round(x,2) for x in dr.bmin)} bmax={tuple(round(x,2) for x in dr.bmax)} rad={dr.radius:.2f}")
    if b0 is not None:
        arr0 = r.sp(b0)
        cnt0 = zdr.u16(S, b0 + 8)
        arr1 = r.sp(b0 + 16)
        cnt1 = zdr.u16(S, b0 + 24)
        arr2 = r.sp(b0 + 32)
        cnt2 = zdr.u16(S, b0 + 40)
        vals0 = [round(struct.unpack_from("<f", S, arr0 + k * 16)[0], 5) for k in range(min(cnt0 // 4, 12))]
        print(f"  +0xB0: cnt0={cnt0} (entries={cnt0//4}) first_f32_per_16B={vals0}")
        print(f"         arr1(cnt={cnt1})={list(struct.unpack_from(f'<{cnt1*2}H', S, arr1))}")
        print(f"         arr2(cnt={cnt2})={list(struct.unpack_from(f'<{cnt2*2}H', S, arr2))}")
    if c8 is not None:
        print(f"  +0xC8 @ 0x{c8:04X}: typeByte=0x{S[c8+0x10]:02X} flags=0x{zdr.u32(S, c8+0x10):08X} rad={zdr.f32(S, c8+0x14):.4f}")
        print(f"    +0x20 max={tuple(round(x,4) for x in struct.unpack_from('<3f', S, c8+0x20))}")
        print(f"    +0x30 min={tuple(round(x,4) for x in struct.unpack_from('<3f', S, c8+0x30))}")
        print(f"    +0x40 ctr={tuple(round(x,4) for x in struct.unpack_from('<3f', S, c8+0x40))}")
        print(f"    +0x60 qtm={tuple(round(x,6) for x in struct.unpack_from('<4f', S, c8+0x60))}")
        print(f"    +0x70 ptrs={hex(r.sp(c8+0x70) or 0)}, {hex(r.sp(c8+0x78) or 0)}")
        print(f"    +0x80..+0xB0 u32={[hex(x) for x in struct.unpack_from('<12I', S, c8+0x80)]}")

# 3. Check what happens if we compute exact surface area of DONOR_CAM vs PART009 vs PART013 vs DUST2!
print("\n=== 3. CHECK IF +0xB0 arr0 IS LITERALLY SURFACE AREA (OR BOUNDING BOX AREA) PER GEOMETRY! ===")
# For DONOR_CAM: 0.064 x 0.081 x 0.077 -> 2*(lw+lh+wh) = 2*(0.0052 + 0.0049 + 0.0062) = 0.0326; half = 0.0163!
# Let's see what PART009 (0.4 x 0.4 x 4.1m) and PART013 (5.7 x 4.5 x 5.8m) have in +0xB0 arr0!
