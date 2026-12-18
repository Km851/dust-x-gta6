import base64, json, os, subprocess, struct, sys

OR_EXE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\tools\openrage\openrage-v0.9.0-windows-x86_64\openrage.exe"
GAME = r"C:\Users\USER\Downloads\GTA6.Xbox.v1.0.2.1-CYBERLEEK"

# 1. Inspect OpenRAGE's drawable6.rs for bounds, +0xB0, +0xC8, and cluster format!
print("=== 1. SEARCH OPENRAGE drawable6.rs ===")
try:
    res = json.loads(subprocess.check_output(["gh", "api", "search/code?q=drawable6+repo:Two-Play/openrage"]).decode())
    paths = [it["path"] for it in res.get("items", [])]
    print("Files:", paths)
    for p in paths:
        if p.endswith("drawable6.rs"):
            src = base64.b64decode(json.loads(subprocess.check_output(["gh", "api", f"repos/Two-Play/openrage/contents/{p}"]).decode())["content"]).decode("utf-8", errors="ignore")
            print(f"--- {p} ({len(src)} chars) ---")
            for i, line in enumerate(src.splitlines(), 1):
                if any(k in line.lower() for k in ["0xb0", "0xc8", "bound", "cluster", "cell", "lod", "radius", "sphere", "meshlet", "winding", "cull", "pos", "scale"]):
                    print(f"  L{i:4d}: {line[:130]}")
except Exception as e:
    print("gh error:", e)

# 2. List props folders in levels.rpf via openrage ls
print("\n=== 2. OPENRAGE LS levels.rpf/levels/americas/props ===")
r = subprocess.run([OR_EXE, "--game", GAME, "ls", "levels.rpf/levels/americas/props"], capture_output=True, text=True)
print((r.stdout + r.stderr)[:1200])

# 3. Also check building / industrial props
for sub in ["building", "industrial", "commercial", "construction"]:
    r2 = subprocess.run([OR_EXE, "--game", GAME, "ls", f"levels.rpf/levels/americas/props/{sub}"], capture_output=True, text=True)
    if r2.returncode == 0 and r2.stdout.strip():
        print(f"--- props/{sub} ---")
        print(r2.stdout[:600])
