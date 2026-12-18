import os

VODKA = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka"
objs = open(os.path.join(VODKA, r"plugins\Kerosene\objects.txt"), errors="ignore").read().splitlines()
print("=== prop_am_* RAMP / STAIR / PLATFORM / SLAB CANDIDATES ===")
for l in objs:
    ll = l.lower()
    if "prop_am_" in ll and any(k in ll for k in ["ramp", "stair", "platform", "slab", "plank", "pallet", "bridge"]):
        print(" ", l)
