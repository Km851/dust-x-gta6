import os, struct, sys

VODKA = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka"
IMP = r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import"
sys.path.insert(0, IMP)
import map_types, rsc8, zdr


def patch_file(rel_path: str, replacements):
    full_path = os.path.join(VODKA, rel_path)
    raw = open(full_path, "r", encoding="utf-8", newline="").read()
    use_crlf = "\r\n" in raw
    txt = raw.replace("\r\n", "\n")
    for idx, (old, new) in enumerate(replacements, 1):
        old_n = old.replace("\r\n", "\n")
        new_n = new.replace("\r\n", "\n")
        cnt = txt.count(old_n)
        if cnt != 1:
            raise RuntimeError(f"[{rel_path}] Patch #{idx} expected 1 match, got {cnt}: {old_n[:100]!r}")
        txt = txt.replace(old_n, new_n, 1)
    out = txt.replace("\n", "\r\n") if use_crlf else txt
    with open(full_path, "w", encoding="utf-8", newline="") as f:
        f.write(out)
    print(f"[OK] {rel_path}: {len(replacements)} patches applied ({len(txt.splitlines())} lines)")


patch_file(
    r"scripts\cs2_dust2.luau",
    [
        (
            'local ground_flush_mode = true\nlocal active_venue_key = "gellhorn"\n',
            'local ground_flush_mode = true\nlocal active_venue_key = "boone"\n',
        ),
        (
            """            elseif act == "toggle_elevation" then
                ground_flush_mode = not ground_flush_mode
                arena:cleanup()
                start_venue_deploy(ped, active_venue_key)
            end""",
            """            elseif act == "toggle_elevation" then
                ground_flush_mode = not ground_flush_mode
                arena:cleanup()
                start_venue_deploy(ped, active_venue_key)
            elseif act == "mesh_safe" or act == "mesh_dbl" or act == "mesh_v1raw" then
                local chosen = if act == "mesh_dbl"
                    then "cs2_dust2_dbl"
                    elseif act == "mesh_v1raw" then "cs2_dust2_v1raw"
                    else "cs2_dust2_custom"
                arena:set_custom_model(chosen)
                local cur_a = arena:get_anchor()
                if arena:is_deployed() then
                    local ok_d, msg = arena:deploy(cur_a.x, cur_a.y, cur_a.z, cur_a.heading)
                    vise.log("[cs2_dust2] hot-swapped mesh -> " .. chosen .. ": " .. tostring(ok_d) .. " " .. tostring(msg))
                else
                    start_venue_deploy(ped, active_venue_key)
                end
            end""",
        ),
        (
            """        if vise.ui.button("Gellhorn Raceway (L1+Up)") then
            pending_action = "deploy_gellhorn"
        end
        vise.ui.same_line()
        if vise.ui.button("Boone Speedway") then
            pending_action = "deploy_boone"
        end
        vise.ui.same_line()
        if vise.ui.button("Leaf Links") then
            pending_action = "deploy_leaflinks"
        end""",
            """        if vise.ui.button("Boone Speedway (L1+Up)") then
            pending_action = "deploy_boone"
        end
        vise.ui.same_line()
        if vise.ui.button("Leaf Links") then
            pending_action = "deploy_leaflinks"
        end
        vise.ui.same_line()
        if vise.ui.button("Gellhorn") then
            pending_action = "deploy_gellhorn"
        end
        vise.ui.text("Mesh: " .. arena:get_custom_model())
        if vise.ui.button("Mesh: Safe V2") then
            pending_action = "mesh_safe"
        end
        vise.ui.same_line()
        if vise.ui.button("Mesh: Double-Sided") then
            pending_action = "mesh_dbl"
        end
        vise.ui.same_line()
        if vise.ui.button("Mesh: Raw V1") then
            pending_action = "mesh_v1raw"
        end""",
        ),
    ],
)

# Verify am_electronics.ztyp round-trip parse & all 3 .zdr files!
stream = os.path.join(VODKA, "mods", "stream")
zt = open(os.path.join(stream, "am_electronics.ztyp"), "rb").read()
magic, ver, sf, gf = struct.unpack_from("<4I", zt, 0)
assert magic == rsc8.MAGIC
m = map_types.Meta(zt[16 : 16 + (sf & rsc8.SYSTEM_SIZE_MASK)])
_, ptrs = map_types._archetypes(m)
print(f"\n[VERIFY ZTYP] archetypes={len(ptrs)} size={len(zt):,} B")
for nm in ("cs2_dust2_custom", "cs2_dust2_dbl", "cs2_dust2_v1raw", "prop_am_camera_action_01a"):
    found = map_types._find(m, ptrs, nm) is not None
    assert found, f"Missing {nm} in am_electronics.ztyp!"
    print(f"  archetype '{nm}': OK")
for nm in ("cs2_dust2_custom", "cs2_dust2_dbl", "cs2_dust2_v1raw"):
    zp = os.path.join(stream, "addon", nm + ".zdr")
    zb = open(zp, "rb").read()
    m2, v2, sf2, gf2 = struct.unpack_from("<4I", zb, 0)
    assert m2 == rsc8.MAGIC
    dr = zdr.Drawable(zdr.Resource(zb[16:], sf2 & rsc8.SYSTEM_SIZE_MASK))
    print(f"  drawable  '{nm}.zdr': {len(zb):,} B shaders={dr.shader_count} rad={dr.radius:.2f}m OK")
