import json, os, glob

root = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka"
files = glob.glob(os.path.join(root, "**", "*native*.json"), recursive=True)
print("Native maps:", files)
if not files:
    files = glob.glob(r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\**\*native*.json", recursive=True)
    print("Native maps in cs2_x_gta6:", files)

want = [
    "SET_ENTITY_HAS_GRAVITY",
    "SET_ENTITY_VELOCITY",
    "GET_ENTITY_VELOCITY",
    "SET_ENTITY_COLLISION",
    "SET_ENTITY_COORDS",
    "SET_ENTITY_COORDS_NO_OFFSET",
    "SET_ENTITY_HEADING",
    "GET_ENTITY_HEADING",
    "GET_ENTITY_COORDS",
    "GET_GAMEPLAY_CAM_ROT",
    "GET_GAMEPLAY_CAM_COORD",
    "IS_PED_IN_ANY_VEHICLE",
    "GET_VEHICLE_PED_IS_IN",
    "GET_GROUND_Z_FOR_3D_COORD",
    "CLEAR_PED_TASKS",
    "IS_MODEL_VALID",
    "REQUEST_MODEL",
    "HAS_MODEL_LOADED",
    "SET_MODEL_AS_NO_LONGER_NEEDED",
    "_CREATE_OBJECT",
    "GET_CLOSEST_OBJECT_OF_TYPE",
    "FREEZE_ENTITY_POSITION",
]

for fp in files[:1]:
    data = json.load(open(fp, "r", encoding="utf-8", errors="ignore"))
    print("Top keys/type:", type(data), list(data.keys())[:10] if isinstance(data, dict) else len(data))
    entries = []
    if isinstance(data, dict):
        if "natives" in data:
            nat = data["natives"]
            if isinstance(nat, dict):
                for ns, items in nat.items():
                    if isinstance(items, dict):
                        for h, info in items.items():
                            entries.append((f"{ns}::{info.get('name','')}", info))
                    elif isinstance(items, list):
                        for info in items:
                            entries.append((f"{ns}::{info.get('name','')}", info))
            elif isinstance(nat, list):
                for info in nat:
                    entries.append((f"{info.get('namespace','')}::{info.get('name','')}", info))
        else:
            for k, v in data.items():
                if isinstance(v, dict) and "name" in v:
                    entries.append((f"{v.get('namespace','')}::{v.get('name','')}", v))
                elif isinstance(v, dict):
                    for subk, subv in v.items():
                        if isinstance(subv, dict):
                            entries.append((f"{k}::{subv.get('name', subk)}", subv))
    elif isinstance(data, list):
        for info in data:
            entries.append((f"{info.get('namespace','')}::{info.get('name','')}", info))
    print("Parsed entries:", len(entries))
    for full, info in entries:
        nm = full.split("::")[-1]
        if nm in want:
            print(f"  {full:45s} params={info.get('params')} ret={info.get('return_type', info.get('returnType', info.get('returns')))}")
