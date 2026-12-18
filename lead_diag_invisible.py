import os

BASE = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6"
VODKA = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka"

print("=== 1. VISE.LOG LAST 35 LINES ===")
vlog = open(os.path.join(VODKA, "vise.log"), errors="ignore").read().splitlines()
for l in vlog[-35:]:
    print(" ", l)

print("\n=== 2. build_dust2_stock_typ.py (original working builder) ===")
print(open(os.path.join(BASE, "build_dust2_stock_typ.py"), errors="ignore").read()[:3000])

print("\n=== 3. OPEN FLAT LOCATIONS IN locations.txt ===")
ls = open(os.path.join(VODKA, r"plugins\Kerosene\locations.txt"), errors="ignore").read().splitlines()
for l in ls:
    ll = l.lower()
    if any(k in ll for k in ["gellhorn", "raceway", "speedway", "runway", "airstrip", "airport", "golf", "beach", "flats", "salt", "parking"]):
        print(" ", l)
