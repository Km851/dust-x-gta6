import glob, os, struct, sys

IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
sys.path.insert(0, IMP)
import zdr, rsc8

# Check ALL stock #dr files we have extracted to see max verts, tris, nc, refs, desc+8, desc+12, gfx size!
for fp in sorted(glob.glob(os.path.join(IMP, "**", "*.#dr"), recursive=True)):
    raw = open(fp, "rb").read()
    # We don't have RSC8 header on raw #dr; check if we know sys_size or inspect lead_compare_big_zdr.py
    print(f"Found donor: {os.path.relpath(fp, IMP)} ({len(raw):,} B)")

print("\n=== CHECKING lead_compare_big_zdr.py & diagnose_culling.py ===")
for fn in ["lead_compare_big_zdr.py", "diagnose_culling.py"]:
    p = os.path.join(r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6", fn)
    if os.path.exists(p):
        print(f"--- {fn} ---")
        print(open(p, errors="ignore").read()[:1500])
