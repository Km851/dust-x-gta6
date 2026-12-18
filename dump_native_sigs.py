import json, glob, re

# 1. Inspect exact native signature usage across existing VISE scripts/lib/*.luau
print("=== USAGE IN EXISTING VISE SCRIPTS ===")
pat = re.compile(r'(CAMERA::GET_GAMEPLAY_CAM_\w+|ENTITY::SET_ENTITY_HAS_GRAVITY|ENTITY::SET_ENTITY_VELOCITY|ENTITY::GET_ENTITY_VELOCITY|ENTITY::SET_ENTITY_COLLISION|PED::IS_PED_IN_ANY_VEHICLE|PED::GET_VEHICLE_PED_IS_\w+|MISC::GET_GROUND_Z_\w+|OBJECT::CREATE_OBJECT\w+|ENTITY::GET_ENTITY_COORDS|ENTITY::SET_ENTITY_COORDS_NO_OFFSET)[^\n]{0,90}')
seen = set()
for fp in glob.glob(r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\scripts\lib\*.luau"):
    txt = open(fp, "r", errors="ignore").read()
    for m in pat.finditer(txt):
        line = m.group(0).strip()
        if line not in seen:
            seen.add(line)
            print(" ", line)

# 2. Check exact JSON fields in natives.1.0.2.1.json for those natives
print("\n=== RAW JSON ENTRIES ===")
data = json.load(open(r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\profiles\natives.1.0.2.1.json", "r", encoding="utf-8", errors="ignore"))
want = {
    "CAMERA::GET_GAMEPLAY_CAM_COORD",
    "CAMERA::GET_GAMEPLAY_CAM_ROT",
    "ENTITY::SET_ENTITY_HAS_GRAVITY",
    "ENTITY::SET_ENTITY_VELOCITY",
    "ENTITY::GET_ENTITY_VELOCITY",
    "ENTITY::SET_ENTITY_COLLISION",
    "PED::IS_PED_IN_ANY_VEHICLE",
    "PED::GET_VEHICLE_PED_IS_USING",
    "PED::GET_VEHICLE_PED_IS_IN",
    "VEHICLE::GET_VEHICLE_PED_IS_IN",
}
for info in data["natives"]:
    nm = info.get("name", "")
    if nm in want or "VEHICLE_PED_IS" in nm or "GROUND_Z" in nm:
        print(" ", nm, "->", info)
