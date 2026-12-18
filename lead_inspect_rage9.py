"""Deep binary inspection:
1. Pull OpenRAGE's vertex6.rs and model/mod.rs (or drawable6) to verify EVERY field of RAGE 9 drawables
   (position bit-packing, cluster culling cells, +0xB0, +0xC8 embedded phBound).
2. Inspect levels.rpf/levels/americas/props/structures/ & storage/ & industrial/ for a LARGE static prop donor
   (e.g., shipping container, warehouse, building wall, platform) to compare its flags, bounds, and shader setup!
"""
import base64, json, subprocess

OR_EXE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\tools\openrage\openrage-v0.9.0-windows-x86_64\openrage.exe"
GAME = r"C:\Users\USER\Downloads\GTA6.Xbox.v1.0.2.1-CYBERLEEK"

print("=== 1. LIST crates/rage-formats/src/model IN Two-Play/openrage ===")
files = json.loads(subprocess.check_output(["gh", "api", "repos/Two-Play/openrage/contents/crates/rage-formats/src/model"]).decode())
print([f["name"] for f in files])

for fname in ["vertex6.rs", "drawable6.rs"]:
    if any(f["name"] == fname for f in files):
        src = base64.b64decode(json.loads(subprocess.check_output(["gh", "api", f"repos/Two-Play/openrage/contents/crates/rage-formats/src/model/{fname}"]).decode())["content"]).decode("utf-8", errors="ignore")
        print(f"\n=== {fname} ({len(src)} chars) ===")
        for i, l in enumerate(src.splitlines(), 1):
            if any(k in l.lower() for k in ["0xb0", "0xc8", "bound", "cluster", "meshlet", "cell", "decode", "scale", "shift", "16", "24", "winding", "index", "sphere", "lod"]):
                print(f"  L{i:4d}: {l[:130]}")

print("\n=== 2. LIST props/structures & props/storage & props/level_design ===")
for sub in ["structures", "storage", "level_design"]:
    r = subprocess.run([OR_EXE, "--game", GAME, "ls", f"levels.rpf/levels/americas/props/{sub}"], capture_output=True, text=True)
    print(f"--- props/{sub} ---")
    print((r.stdout + r.stderr)[:700])
