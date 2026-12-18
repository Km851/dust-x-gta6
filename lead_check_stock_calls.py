import glob, os
scripts = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\scripts"
for target in ["SET_ENTITY_HEALTH", "GET_CLOSEST_OBJECT_OF_TYPE", "SET_ENTITY_VISIBLE", "SET_ENTITY_COLLISION", "SET_ENTITY_ALPHA"]:
    print("===", target, "===")
    for p in glob.glob(os.path.join(scripts, "**", "*.luau"), recursive=True):
        if os.path.basename(p).startswith("cs2_"):
            continue
        lines = open(p, errors="ignore").read().splitlines()
        for i, l in enumerate(lines, 1):
            if target in l:
                ctx = " | ".join(x.strip() for x in lines[max(0, i-2):min(len(lines), i+4)])
                print(f"  {os.path.basename(p)}:{i}: {ctx[:200]}")
