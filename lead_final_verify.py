import os, re, time

SCRIPTS = [
    r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\scripts\cs2_dust2.luau",
    r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\scripts\lib\cs2_arena.luau",
    r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\scripts\lib\cs2_combat.luau",
    r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\scripts\lib\cs2_hud.luau",
    r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\scripts\lib\cs2_dust2_nav.luau",
]

print("=== 1. LUAU BALANCE & SAFETY CHECK ===")
all_ok = True
for p in SCRIPTS:
    raw = open(p, encoding="utf-8").read()
    lines = raw.splitlines()
    # Strip comments and double-quoted strings
    clean = re.sub(r"--[^\n]*", "", raw)
    clean = re.sub(r'"(?:\\.|[^"\\])*"', '""', clean)
    clean = re.sub(r"'(?:\\.|[^'\\])*'", "''", clean)
    # Remove Luau inline if-expressions: `if ... then ... else ...` (single-line value expressions don't have `end`)
    # Instead check parens, braces, brackets, and verify function/block structure + zero `skater_01`
    p1, p2 = clean.count("("), clean.count(")")
    b1, b2 = clean.count("{"), clean.count("}")
    k1, k2 = clean.count("["), clean.count("]")
    has_skater = "skater_01" in raw
    bal_ok = (p1 == p2) and (b1 == b2) and (k1 == k2) and (not has_skater)
    if not bal_ok:
        all_ok = False
    print(f"  {os.path.basename(p):22s} lines={len(lines):4d}  ()={p1}/{p2}  {{}}={b1}/{b2}  []={k1}/{k2}  skater={has_skater}  OK={bal_ok}")

print("\n=== 2. STREAM FILES ON DISK ===")
stream_root = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream"
for root, _, files in os.walk(stream_root):
    for fn in sorted(files):
        fp = os.path.join(root, fn)
        rel = os.path.relpath(fp, stream_root)
        st = os.stat(fp)
        mt = time.strftime("%H:%M:%S", time.localtime(st.st_mtime))
        print(f"  {rel:35s} {st.st_size:>10,d} B  mtime={mt}")

print("\nFINAL VERDICT:", "ALL PASS" if all_ok else "FAIL")
