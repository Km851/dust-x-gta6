import glob, re

print("=== SIGNATURES IN validate-luau-scripts.py ===")
vp = open(r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\tools\validate-luau-scripts.py", "r", errors="ignore").read()
for name in [
    "CAMERA::GET_GAMEPLAY_CAM_ROT",
    "CAMERA::GET_GAMEPLAY_CAM_COORD",
    "ENTITY::SET_ENTITY_HAS_GRAVITY",
    "ENTITY::SET_ENTITY_VELOCITY",
    "ENTITY::GET_ENTITY_VELOCITY",
    "ENTITY::SET_ENTITY_COLLISION",
    "ENTITY::SET_ENTITY_COORDS_NO_OFFSET",
    "ENTITY::GET_ENTITY_COORDS",
    "ENTITY::FREEZE_ENTITY_POSITION",
    "MISC::GET_GROUND_Z_AND_NORMAL_FOR_3D_COORD",
    "PED::IS_PED_IN_ANY_VEHICLE",
    "PED::GET_VEHICLE_PED_IS_USING",
    "VISE::_CREATE_OBJECT",
    "OBJECT::GET_CLOSEST_OBJECT_OF_TYPE",
    "STREAMING::IS_MODEL_VALID",
    "STREAMING::REQUEST_MODEL",
    "STREAMING::HAS_MODEL_LOADED",
]:
    idx = vp.find(name)
    if idx >= 0:
        print(" ", vp[max(0, idx-10):idx+90].replace("\n", " "))
    else:
        print("  (not in validator)", name)

print("\n=== CHECK F11/F12 IN validator ===")
for tok in ["F11", "F12", "HOME", "END", "PAGEUP", "PAGEDOWN", "DELETE", "NUMPAD"]:
    m = re.findall(r'[^\n]{0,30}' + tok + r'[^\n]{0,30}', vp)
    print(f"  {tok}: {len(m)} hits", m[:2])

print("\n=== CHECK vise.input.is_down in scripts/lib ===")
for fp in glob.glob(r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\scripts\lib\*.luau"):
    txt = open(fp, "r", errors="ignore").read()
    for m in re.finditer(r'vise\.input\.(is_down|just_pressed)\([^)]+\)', txt):
        print(" ", fp.split("\\")[-1], m.group(0))
        break
print("\n=== CHECK vise-vfs docs for addon/*.ztyp ===")
import subprocess
r = subprocess.run(["gh", "api", "repos/letilav0/VISE/contents/docs/custom-props.md", "--jq", ".content"], capture_output=True, text=True)
import base64
if r.returncode == 0:
    doc = base64.b64decode(r.stdout).decode("utf-8", errors="ignore")
    for line in doc.splitlines():
        if any(k in line.lower() for k in ["bound", "cull", "lod", "physics", "collision", "addon", "archetype", "size", "ztyp"]):
            print(" ", line[:140])
