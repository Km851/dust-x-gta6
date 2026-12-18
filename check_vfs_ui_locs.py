import subprocess, base64, json, glob, re

# 1. Check v0.7.0 / v0.7.1 release notes on letilav0/VISE for stock-typ / addon ztyp notes
for p in ["docs/releases/v0.7.0.md", "docs/releases/v0.7.1.md"]:
    try:
        doc = base64.b64decode(json.loads(subprocess.check_output(["gh", "api", f"repos/letilav0/VISE/contents/{p}"]).decode())["content"]).decode()
        print(f"=== {p} (stream/ztyp lines) ===")
        for l in doc.splitlines():
            if any(k in l.lower() for k in ["ztyp", "stock-typ", "maptypes", "addon", "stream", "prop"]):
                print(" ", l[:140])
    except Exception as e:
        print(p, "err:", e)

# 2. Check vise.ui screen size & pad_just_pressed names in validate-luau-scripts.py and scripts/lib
vp = open(r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\tools\validate-luau-scripts.py", "r", errors="ignore").read()
print("\n=== vise.ui.* API in validator ===")
for m in sorted(set(re.findall(r'vise\.ui\.[a-zA-Z0-9_]+', vp))):
    print(" ", m)
print("\n=== PAD_BUTTONS in validator ===")
pm = re.search(r'PAD_[A-Z_]+\s*[:=][^\n]*frozenset\(\{([^}]+)\}\)', vp)
print(pm.group(0) if pm else "not found")

# 3. Check scripts/lib for screen_size / display_size / viewport
print("\n=== screen/viewport calls in scripts/lib ===")
for fp in glob.glob(r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\scripts\lib\*.luau"):
    txt = open(fp, "r", errors="ignore").read()
    for m in re.finditer(r'vise\.ui\.(?:screen_size|display_size|viewport|get_screen|get_display|size)[^\n]{0,60}', txt):
        print(" ", fp.split("\\")[-1], ":", m.group(0))

# 4. Find open police-free locations in locations.txt (Beach, Ocean, Raceway, Quarry, Desert, Park)
print("\n=== Police-free open locations in Kerosene/locations.txt ===")
loc_lines = open(r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\plugins\Kerosene\locations.txt", "r", errors="ignore").read().splitlines()
for l in loc_lines:
    if any(k in l.lower() for k in ["vice beach", "ocean", "raceway", "gellhorn", "quarry", "keys", "beach", "park", "stadium"]):
        if "airport" not in l.lower() and "prison" not in l.lower() and "military" not in l.lower():
            print(" ", l[:120])
            if l.lower().count("beach") > 0:
                pass
