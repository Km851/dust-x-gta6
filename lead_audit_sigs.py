"""Lead Track — Complete Native Signature Audit + Dust 2 Geometry Feature Extractor.
1. Cross-checks EVERY native call & signature string in all CS2 Luau scripts against ALL stock VISE scripts
   in 10_Vodka/scripts/ AND profiles/natives.1.0.2.1.json!
2. Inspects the actual Dust 2 3D geometry around Long A, Site A, Mid, Site B, T-Spawn, and CT-Spawn
   so we can place REAL colliding climbable crates, solid bullet-blocking cover walls, and drivable bike ramps!
"""
import glob, json, math, os, re

VODKA = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka"
SCRIPTS = os.path.join(VODKA, "scripts")
NAT_JSON = os.path.join(VODKA, "profiles", "natives.1.0.2.1.json")

# 1. Collect all native signatures used in ALL non-cs2 stock VISE scripts (ground truth!)
stock_sigs = {}
for p in glob.glob(os.path.join(SCRIPTS, "**", "*.luau"), recursive=True):
    bn = os.path.basename(p)
    if bn.startswith("cs2_"):
        continue
    txt = open(p, errors="ignore").read()
    for m in re.finditer(r'"([A-Z0-9_]+::[A-Z0-9_]+)"\s*,\s*"([^"]+)"', txt):
        stock_sigs.setdefault(m.group(1), set()).add((m.group(2), bn))

# 2. Check all native calls in CS2 scripts!
print("=== 1. CS2 NATIVE SIGNATURE AUDIT vs STOCK VISE SCRIPTS ===")
cs2_calls = {}
for p in [
    os.path.join(SCRIPTS, "cs2_dust2.luau"),
    os.path.join(SCRIPTS, "lib", "cs2_arena.luau"),
    os.path.join(SCRIPTS, "lib", "cs2_combat.luau"),
]:
    bn = os.path.basename(p)
    txt = open(p, errors="ignore").read()
    for m in re.finditer(r'"([A-Z0-9_]+::[A-Z0-9_]+)"\s*,\s*"([^"]+)"', txt):
        nat, sig = m.group(1), m.group(2)
        cs2_calls.setdefault((nat, sig), []).append(bn)

for (nat, sig), files in sorted(cs2_calls.items()):
    stock = stock_sigs.get(nat)
    if stock:
        stock_sig_only = {s for s, _ in stock}
        if sig in stock_sig_only:
            status = "MATCH"
        else:
            status = f"MISMATCH!! stock={sorted(stock_sig_only)}"
    else:
        status = "UNVERIFIED_IN_STOCK"
    if status != "MATCH":
        print(f"  [{status}] {nat}  ours='{sig}'  in {sorted(set(files))}")
print(f"Total unique (native, sig) pairs in CS2 scripts: {len(cs2_calls)}")

# 3. Also check natives.1.0.2.1.json schema for any UNVERIFIED_IN_STOCK or MISMATCH natives!
raw = json.load(open(NAT_JSON, errors="ignore"))
nat_info = {}
def walk(obj, ns=""):
    if isinstance(obj, dict):
        if "name" in obj and isinstance(obj["name"], str):
            nat_info[obj["name"]] = obj
        for k, v in obj.items():
            if isinstance(v, dict) and "params" in v:
                nat_info[f"{ns}::{k}" if ns and "::" not in k else k] = v
            else:
                walk(v, k if isinstance(v, dict) else ns)
    elif isinstance(obj, list):
        for it in obj:
            walk(it, ns)
walk(raw)

print("\n=== 2. CHECKING NON-MATCHING NATIVES IN natives.1.0.2.1.json ===")
for (nat, sig), files in sorted(cs2_calls.items()):
    stock = stock_sigs.get(nat)
    if stock and sig in {s for s, _ in stock}:
        continue
    info = nat_info.get(nat)
    if info:
        params = info.get("params") or info.get("args")
        ret = info.get("return_type") or info.get("returns") or info.get("ret")
        print(f"  {nat} | ours='{sig}' | json_ret={ret} | json_params={params}")
    else:
        # Try stripping namespace
        short = nat.split("::")[-1]
        hits = [(k, v) for k, v in nat_info.items() if k.endswith("::" + short) or k == short]
        if hits:
            k, info = hits[0]
            print(f"  {nat} (as {k}) | ours='{sig}' | keys={list(info.keys())[:6]} | params={info.get('params')} ret={info.get('return_type')}")
        else:
            print(f"  {nat} | ours='{sig}' | NOT FOUND IN JSON DETAILS")
