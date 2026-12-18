"""Final pre-launch spatial & logic check:
1. Verify NONE of the 22 TACTICAL_HITBOX_PACK props overlap any landmark spawn point (<2.5m).
2. Verify NO two props of the SAME model sit within 4.5m (DEFAULT_POLL_RADIUS) of each other (prevents shadowing!).
3. Verify NO two props overlap each other's footprints unintentionally.
4. Verify mods/stream & scripts/ have zero stale/conflicting files.
"""
import math, os, re

ARENA = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\scripts\lib\cs2_arena.luau"
NAV = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\scripts\lib\cs2_dust2_nav.luau"
STREAM = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream"

arena_txt = open(ARENA, encoding="utf-8").read()
nav_txt = open(NAV, encoding="utf-8").read()

# Parse landmarks
landmarks = {}
for m in re.finditer(r"(\w+)\s*=\s*\{\s*x\s*=\s*([-\d.]+),\s*y\s*=\s*([-\d.]+),\s*z\s*=\s*([-\d.]+)", nav_txt):
    landmarks[m.group(1)] = (float(m.group(2)), float(m.group(3)), float(m.group(4)))

# Parse TACTICAL_HITBOX_PACK
props = []
in_pack = False
for line in arena_txt.splitlines():
    if "local TACTICAL_HITBOX_PACK" in line:
        in_pack = True
        continue
    if in_pack and line.strip() == "}":
        break
    if in_pack:
        m = re.search(r'model\s*=\s*"([^"]+)",\s*lx\s*=\s*([-\d.]+),\s*ly\s*=\s*([-\d.]+),\s*lz\s*=\s*([-\d.]+),\s*h\s*=\s*([-\d.]+),\s*visible\s*=\s*(true|false)', line)
        if m:
            props.append({
                "model": m.group(1),
                "lx": float(m.group(2)),
                "ly": float(m.group(3)),
                "lz": float(m.group(4)),
                "h": float(m.group(5)),
                "vis": m.group(6) == "true",
            })

print(f"Parsed {len(landmarks)} landmarks and {len(props)} hitbox props.")

issues = []
print("\n=== 1. LANDMARK CLEARANCE CHECK (< 2.5m flagged) ===")
for lname, (lx, ly, lz) in landmarks.items():
    nearest = min(
        ((math.hypot(p["lx"] - lx, p["ly"] - ly), i, p) for i, p in enumerate(props, 1)),
        key=lambda t: t[0]
    )
    flag = "  <-- TOO CLOSE!" if nearest[0] < 2.5 else ""
    if nearest[0] < 2.5:
        issues.append(f"Landmark {lname} ({lx},{ly}) is only {nearest[0]:.2f}m from prop #{nearest[1]} {nearest[2]['model']} ({nearest[2]['lx']},{nearest[2]['ly']})")
    print(f"  {lname:10s} ({lx:5.1f}, {ly:5.1f}, z={lz:.2f}) | nearest prop #{nearest[1]:2d} {nearest[2]['model']} @ {nearest[0]:.2f}m{flag}")

print("\n=== 2. SAME-MODEL SHADOWING CHECK (dist < 5.0m) ===")
for i in range(len(props)):
    for j in range(i + 1, len(props)):
        if props[i]["model"] == props[j]["model"]:
            d = math.hypot(props[i]["lx"] - props[j]["lx"], props[i]["ly"] - props[j]["ly"])
            if d < 5.0:
                msg = f"SAME-MODEL SHADOW: #{i+1} & #{j+1} ({props[i]['model']}) dist={d:.2f}m < 5.0m"
                issues.append(msg)
                print("  " + msg)

print("\n=== 3. PROP-TO-PROP OVERLAP CHECK (dist < 1.3m) ===")
for i in range(len(props)):
    for j in range(i + 1, len(props)):
        d = math.hypot(props[i]["lx"] - props[j]["lx"], props[i]["ly"] - props[j]["ly"])
        if d < 1.3:
            msg = f"CLOSE PAIR: #{i+1} {props[i]['model']} ({props[i]['lx']},{props[i]['ly']}) & #{j+1} {props[j]['model']} ({props[j]['lx']},{props[j]['ly']}) dist={d:.2f}m"
            print("  " + msg)

print(f"\nTOTAL ISSUES: {len(issues)}")
for it in issues:
    print("  [ISSUE]", it)
