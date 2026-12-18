"""Lead Integration Patcher — Applies ALL Worker 1 P0/P1/P2 fixes atomically to:
  1. 10_Vodka/scripts/cs2_dust2.luau
  2. 10_Vodka/scripts/lib/cs2_arena.luau
  3. 10_Vodka/scripts/lib/cs2_combat.luau
Asserts every replacement occurs exactly once so zero drift or corruption can happen.
"""
import os

VODKA = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka"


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
            raise RuntimeError(
                f"[{rel_path}] Patch #{idx} expected 1 occurrence, found {cnt}!\n"
                f"  Target head: {old_n[:120]!r}"
            )
        txt = txt.replace(old_n, new_n, 1)

    out = txt.replace("\n", "\r\n") if use_crlf else txt
    with open(full_path, "w", encoding="utf-8", newline="") as f:
        f.write(out)
    print(f"[OK] {rel_path}: applied {len(replacements)} patches ({len(txt.splitlines())} lines)")


# =========================================================================
# 1. cs2_dust2.luau — Worker 1 P1/P2 fixes
# =========================================================================
patch_file(
    r"scripts\cs2_dust2.luau",
    [
        # 1a. Remove gameplay Weapon Wheel / Cover hashes from PAD_GAME_HASHES & expand combo suppression
        (
            """-- Verified GTA VI 1.0.2.1 control hashes (scripts/lib/ui_kit_game.luau): works on USB/BT PS5 DualSense!
local PAD_GAME_HASHES: { [string]: { number } } = {
    L1 = { 0xCBD5B26E, 0xE624C062, 0xE885EF16, 0xAC4BD4F1 },
    R1 = { 0x110AD1D2, 0x91E9231C, 0x17BEC168, 0xDE794E3E },""",
            """-- Verified GTA VI 1.0.2.1 menu/script control hashes (scripts/lib/ui_kit_game.luau): works on USB/BT PS5 DualSense!
-- Gameplay Weapon Wheel (0xAC4BD4F1) & Cover (0xDE794E3E) excluded from detection so we can suppress them cleanly.
local PAD_GAME_HASHES: { [string]: { number } } = {
    L1 = { 0xCBD5B26E, 0xE624C062, 0xE885EF16 },
    R1 = { 0x110AD1D2, 0x91E9231C, 0x17BEC168 },""",
        ),
        (
            """-- Suppress phone/radar/character wheel while holding L1/R1 so DualSense D-Pad combos stay clean
local COMBO_MODIFIER_BLOCK_CONTROLS: { number } = {
    0x4CF871D0, -- phone
    0x0F39B3D4, -- radar mode
    0x972F8D1E, -- character wheel
}""",
            """-- Suppress phone/radar/char-wheel/weapon-wheel/cover/radio/jump/vehicle exit while holding L1/R1 + 0.25s grace
local COMBO_MODIFIER_BLOCK_CONTROLS: { number } = {
    0x4CF871D0, -- phone
    0x0F39B3D4, -- radar mode
    0x972F8D1E, -- character wheel
    0xAC4BD4F1, -- weapon wheel (L1)
    0xDE794E3E, -- cover (R1)
    0xD9D0E1C0, -- jump (L1+Square)
    0xCEFD9220, -- enter vehicle (L1+Triangle)
    0xFEFAB9B4, -- exit vehicle (L1+Triangle)
    0x22E0F7E7, -- radio wheel
    0x9785CE13, -- next radio station
}""",
        ),
        (
            """local pad_nav_repeat_timer = 0.0
local buy_menu_close_grace = 0.0""",
            """local pad_nav_repeat_timer = 0.0
local buy_menu_close_grace = 0.0
local combo_block_grace = 0.0""",
        ),
        # 1b. Ground-flush uses Strategy A leveled floors + real solid props, so floor_clamp_enabled = not ground_flush_mode
        (
            """    -- Keep floor clamp active on foot so elevated ramps/T-Spawn stay solid (auto-bypassed on flat asphalt & bikes)
    floor_clamp_enabled = true""",
            """    -- Strategy A already leveled lower floors onto solid asphalt; only enable floor_clamp in Elevated mode
    floor_clamp_enabled = not ground_flush_mode""",
        ),
        # 1c. pending_venue_warp: freeze/move active entity (bike or ped) safely
        (
            """    -- Stage ped safely at 160m above venue while terrain streams in (max 2.5s), then drop onto solid ground
    pcall(vise.native.call, "STREAMING::REQUEST_COLLISION_AT_COORD", "v3->", v.x, v.y, 60.0)
    pcall(vise.native.call, "ENTITY::FREEZE_ENTITY_POSITION", "h,b->", ped, true)
    pcall(
        vise.native.call,
        "ENTITY::SET_ENTITY_COORDS_NO_OFFSET",
        "h,v3,b,b,b,f32->",
        ped,
        v.x,
        v.y,
        160.0,
        false,
        false,
        false,
        0.0
    )""",
            """    -- Stage active entity (ped or bike) safely at 160m above venue while terrain streams in (max 2.5s)
    local stage_ent, in_veh = get_active_entity(ped)
    pcall(vise.native.call, "STREAMING::REQUEST_COLLISION_AT_COORD", "v3->", v.x, v.y, 60.0)
    pcall(vise.native.call, "ENTITY::FREEZE_ENTITY_POSITION", "h,b->", stage_ent, true)
    if in_veh then
        pcall(vise.native.call, "ENTITY::FREEZE_ENTITY_POSITION", "h,b->", ped, true)
    end
    pcall(
        vise.native.call,
        "ENTITY::SET_ENTITY_COORDS_NO_OFFSET",
        "h,v3,b,b,b,f32->",
        stage_ent,
        v.x,
        v.y,
        160.0,
        false,
        false,
        false,
        0.0
    )""",
        ),
        # 1d. execute_deploy_here: unfreeze immediately after clearing pending_venue_warp!
        (
            """    deploy_debounce = DEPLOY_DEBOUNCE_SEC
    pending_venue_warp = nil
    set_fly_roam(false, ped)
    local ok_t, px, py, pz, heading = get_entity_transform(ped)""",
            """    deploy_debounce = DEPLOY_DEBOUNCE_SEC
    pending_venue_warp = nil
    set_fly_roam(false, ped)
    unfreeze_entity_safe(ped)
    local ok_t, px, py, pz, heading = get_entity_transform(ped)""",
        ),
        # 1e. Cap floor_clamp_enabled step-up to <= 1.60m so adjacent 9.6-10.4m roof cells never launch Jason!
        (
            """            local fz = arena:sample_floor_world_z(px, py)
            if fz ~= nil then
                local min_z = fz + 0.95
                if pz < min_z - 0.18 then
                    pcall(
                        vise.native.call,
                        "ENTITY::SET_ENTITY_COORDS_NO_OFFSET",
                        "h,v3,b,b,b,f32->",
                        ent,
                        px,
                        py,
                        min_z,
                        false,
                        false,
                        false,
                        0.0
                    )
                end
            end""",
            """            local fz = arena:sample_floor_world_z(px, py)
            if fz ~= nil then
                local min_z = fz + 0.95
                local dz = min_z - pz
                -- Cap step-up at 1.60m so adjacent roof/parapet heightmap cells never catapult Jason onto roofs
                if dz > 0.18 and dz <= 1.60 then
                    pcall(
                        vise.native.call,
                        "ENTITY::SET_ENTITY_COORDS_NO_OFFSET",
                        "h,v3,b,b,b,f32->",
                        ent,
                        px,
                        py,
                        min_z,
                        false,
                        false,
                        false,
                        0.0
                    )
                end
            end""",
        ),
        # 1f. Always tick pending_venue_warp elapsed even if ped == nil (abort cleanly at 5.0s)
        (
            """    -- 0. Complete pending terrain-streaming warp as soon as solid ground resolves
    if pending_venue_warp ~= nil and ped ~= nil then
        local pw = pending_venue_warp
        pw.elapsed += safe_dt
        pw.probe_timer -= safe_dt
        if pw.probe_timer <= 0.0 then
            pw.probe_timer = 0.15
            local hit, gz = probe_ground_z_streaming(pw.x, pw.y)
            local v = Cs2Arena.VENUES[pw.venue_key] or Cs2Arena.VENUES.gellhorn
            if hit then
                finish_venue_deploy(ped, pw.x, pw.y, gz, v.name)
            elseif pw.elapsed >= 2.5 then
                vise.log("[cs2_dust2] ground probe timed out; using fallback_z=" .. tostring(pw.fallback_z))
                finish_venue_deploy(ped, pw.x, pw.y, pw.fallback_z, v.name)
            end
        end
    end""",
            """    -- 0. Complete pending terrain-streaming warp as soon as solid ground resolves
    if pending_venue_warp ~= nil then
        local pw = pending_venue_warp
        pw.elapsed += safe_dt
        if ped == nil then
            if pw.elapsed >= 5.0 then
                pending_venue_warp = nil
                unfreeze_entity_safe(last_ped)
                vise.log("[cs2_dust2] venue warp aborted after 5s (player ped nil)")
            end
        else
            pw.probe_timer -= safe_dt
            if pw.probe_timer <= 0.0 then
                pw.probe_timer = 0.15
                local hit, gz = probe_ground_z_streaming(pw.x, pw.y)
                local v = Cs2Arena.VENUES[pw.venue_key] or Cs2Arena.VENUES.gellhorn
                if hit then
                    finish_venue_deploy(ped, pw.x, pw.y, gz, v.name)
                elseif pw.elapsed >= 2.5 then
                    vise.log("[cs2_dust2] ground probe timed out; using fallback_z=" .. tostring(pw.fallback_z))
                    finish_venue_deploy(ped, pw.x, pw.y, pw.fallback_z, v.name)
                end
            end
        end
    end""",
        ),
        # 1g. Buy Menu ESC alias + Combo grace suppression + standard keyboard aliases (PAGEUP/PAGEDOWN/H)
        (
            """        if vise.input.just_pressed("B") or vise.input.just_pressed("ESCAPE") or vise.input.just_pressed("0") then""",
            """        if vise.input.just_pressed("B") or vise.input.just_pressed("ESCAPE") or vise.input.just_pressed("ESC") or vise.input.just_pressed("0") then""",
        ),
        (
            """        -- 3. PS5 DualSense Gameplay Combos (R1 + D-Pad Left stays untouched for Kerosene!)
        if pad_down("L1") ~= pad_down("R1") and vise.native.available() then
            for _, ch in ipairs(COMBO_MODIFIER_BLOCK_CONTROLS) do
                pcall(vise.native.call, "PAD::DISABLE_CONTROL_ACTION", "i32,u32,b->", 0, ch, false)
            end
        end
        if pad_down("L1") and not pad_down("R1") then
            if pad_pressed("DPAD_UP") then
                pending_action = "deploy_venue"
            elseif pad_pressed("DPAD_RIGHT") then
                pending_action = "next_landmark"
            elseif pad_pressed("DPAD_LEFT") then
                pending_action = "spawn_bike"
            elseif pad_pressed("DPAD_DOWN") then
                pending_action = "start_round"
            elseif pad_pressed("TRIANGLE") then
                pending_action = "toggle_fly"
            elseif pad_pressed("SQUARE") then
                pending_action = "clear_bikes"
            end
        elseif pad_down("R1") and not pad_down("L1") then
            if pad_pressed("DPAD_UP") then
                pending_action = "toggle_focus"
            elseif pad_pressed("DPAD_RIGHT") then
                combat:toggle_buy_menu()
                pad_nav_repeat_timer = 0.35
            elseif pad_pressed("DPAD_DOWN") then
                pending_action = "cleanup"
            end
        end

        -- 4. Keyboard Mirrors
        if vise.input.just_pressed("M") or vise.input.just_pressed("HOME") then
            pending_action = "deploy_venue"
        elseif vise.input.just_pressed("N") or vise.input.just_pressed("END") then
            pending_action = "next_landmark"
        elseif vise.input.just_pressed("O") or vise.input.just_pressed("PGUP") then
            pending_action = "toggle_fly"
        elseif vise.input.just_pressed("PGDN") then
            pending_action = "deploy_here"
        elseif vise.input.just_pressed("P") then""",
            """        -- 3. PS5 DualSense Gameplay Combos (R1 + D-Pad Left stays untouched for Kerosene!)
        if combo_block_grace > 0.0 then
            combo_block_grace = math.max(0.0, combo_block_grace - safe_dt)
        end
        if (pad_down("L1") ~= pad_down("R1") or combo_block_grace > 0.0) and vise.native.available() then
            for _, ch in ipairs(COMBO_MODIFIER_BLOCK_CONTROLS) do
                pcall(vise.native.call, "PAD::DISABLE_CONTROL_ACTION", "i32,u32,b->", 0, ch, false)
            end
        end
        if pad_down("L1") and not pad_down("R1") then
            if pad_pressed("DPAD_UP") then
                pending_action = "deploy_venue"
                combo_block_grace = 0.25
            elseif pad_pressed("DPAD_RIGHT") then
                pending_action = "next_landmark"
                combo_block_grace = 0.25
            elseif pad_pressed("DPAD_LEFT") then
                pending_action = "spawn_bike"
                combo_block_grace = 0.25
            elseif pad_pressed("DPAD_DOWN") then
                pending_action = "start_round"
                combo_block_grace = 0.25
            elseif pad_pressed("TRIANGLE") then
                pending_action = "toggle_fly"
                combo_block_grace = 0.25
            elseif pad_pressed("SQUARE") then
                pending_action = "clear_bikes"
                combo_block_grace = 0.25
            end
        elseif pad_down("R1") and not pad_down("L1") then
            if pad_pressed("DPAD_UP") then
                pending_action = "toggle_focus"
                combo_block_grace = 0.25
            elseif pad_pressed("DPAD_RIGHT") then
                combat:toggle_buy_menu()
                pad_nav_repeat_timer = 0.35
                combo_block_grace = 0.25
            elseif pad_pressed("DPAD_DOWN") then
                pending_action = "cleanup"
                combo_block_grace = 0.25
            end
        end

        -- 4. Keyboard Mirrors
        if vise.input.just_pressed("M") or vise.input.just_pressed("HOME") then
            pending_action = "deploy_venue"
        elseif vise.input.just_pressed("N") or vise.input.just_pressed("END") then
            pending_action = "next_landmark"
        elseif vise.input.just_pressed("O") or vise.input.just_pressed("PGUP") or vise.input.just_pressed("PAGEUP") then
            pending_action = "toggle_fly"
        elseif vise.input.just_pressed("PGDN") or vise.input.just_pressed("PAGEDOWN") or vise.input.just_pressed("H") then
            pending_action = "deploy_here"
        elseif vise.input.just_pressed("P") then""",
        ),
    ],
)

# =========================================================================
# 2. lib/cs2_arena.luau — Worker 1 P1 fixes
# =========================================================================
patch_file(
    r"scripts\lib\cs2_arena.luau",
    [
        # 2a. Tighten solid-prop poll radius & inflight separation to prevent sibling shadowing & starvation
        (
            """local DEFAULT_POLL_RADIUS = 10.0
local POLL_INTERVAL_SEC = 0.20
local INFLIGHT_MIN_SEP_SQ = 12.0 * 12.0""",
            """local DEFAULT_POLL_RADIUS = 4.5
local POLL_INTERVAL_SEC = 0.20
local INFLIGHT_MIN_SEP_SQ = 5.0 * 5.0""",
        ),
        # 2b. Clean mission-entity claim + OBJECT::DELETE_OBJECT fallback in delete_entity
        (
            """local function delete_entity(h: any): boolean
    if not native_ready() or not does_entity_exist(h) then
        return false
    end
    local buf = buffer.create(16)
    buffer.writestring(buf, 0, h :: string, 16)
    local ok = pcall(vise.native.call, "ENTITY::DELETE_ENTITY", "buf->", buf)
    return ok
end""",
            """local function delete_entity(h: any): boolean
    if not native_ready() or not does_entity_exist(h) then
        return false
    end
    pcall(vise.native.call, "ENTITY::SET_ENTITY_AS_MISSION_ENTITY", "h,b,b->", h, true, true)
    local buf = buffer.create(16)
    buffer.writestring(buf, 0, h :: string, 16)
    local ok = pcall(vise.native.call, "ENTITY::DELETE_ENTITY", "buf->", buf)
    if does_entity_exist(h) then
        local buf2 = buffer.create(16)
        buffer.writestring(buf2, 0, h :: string, 16)
        pcall(vise.native.call, "OBJECT::DELETE_OBJECT", "buf->", buf2)
    end
    return ok
end""",
        ),
        # 2c. _tick_props: pause age while deferred, reset age on polling transition, check accepted == 1,
        #     request collision at item.z (only +4.8 for custom), explicit SET_ENTITY_ALPHA + SET_ENTITY_COLLISION
        (
            """        local item = self._pending_props[i]
        item.age += dt
        local timeout = if item.is_custom then CUSTOM_TIMEOUT_SEC else self._timeout_sec
        local remove = false

        if item.age >= timeout then
            self:_release_model_ref(item.model)
            self:_emit(string.format("prop timeout '%s' (state=%s is_custom=%s)", item.model, item.state, tostring(item.is_custom)))
            if item.is_custom and not self._custom_mesh_loaded and not self._fallback_enqueued then
                trigger_fallback = true
            else
                self._status = "Prop timeout: " .. item.model
            end
            remove = true
        elseif item.state == "streaming" then
            if not item.requested then
                pcall(vise.native.call, "STREAMING::REQUEST_MODEL", "u64->", item.hash)
                item.requested = true
                if item.is_custom then
                    self:_emit("requested custom mesh model load: " .. item.model)
                end
            end
            local ok_load, loaded = pcall(vise.native.call, "STREAMING::HAS_MODEL_LOADED", "u64->b", item.hash)
            if ok_load and loaded == true and budget.left > 0 then
                if not self:_has_nearby_polling(self._pending_props, item.model, item.x, item.y, item.z) then
                    pcall(vise.native.call, "STREAMING::REQUEST_COLLISION_AT_COORD", "v3->", item.x, item.y, item.z + 4.8)
                    local ok_spawn = pcall(
                        vise.native.call,
                        "VISE::_CREATE_OBJECT",
                        "u64,v3,b->i32",
                        item.hash,
                        item.x,
                        item.y,
                        item.z,
                        false
                    )
                    if ok_spawn then
                        item.state = "polling"
                        item.poll_timer = 0.0
                        budget.left -= 1
                    else
                        item.retries += 1
                        if item.retries >= 3 then
                            self:_release_model_ref(item.model)
                            if item.is_custom and not self._custom_mesh_loaded and not self._fallback_enqueued then
                                trigger_fallback = true
                            end
                            remove = true
                        end
                    end
                end
            end""",
            """        local item = self._pending_props[i]
        local timeout = if item.is_custom then CUSTOM_TIMEOUT_SEC else self._timeout_sec
        local remove = false
        local deferred_nearby = false

        if item.state == "streaming" then
            if not item.requested then
                pcall(vise.native.call, "STREAMING::REQUEST_MODEL", "u64->", item.hash)
                item.requested = true
                if item.is_custom then
                    self:_emit("requested custom mesh model load: " .. item.model)
                end
            end
            local ok_load, loaded = pcall(vise.native.call, "STREAMING::HAS_MODEL_LOADED", "u64->b", item.hash)
            if ok_load and loaded == true then
                if budget.left > 0 then
                    if not self:_has_nearby_polling(self._pending_props, item.model, item.x, item.y, item.z) then
                        local col_z = if item.is_custom then item.z + 4.8 else item.z
                        pcall(vise.native.call, "STREAMING::REQUEST_COLLISION_AT_COORD", "v3->", item.x, item.y, col_z)
                        local ok_spawn, accepted = pcall(
                            vise.native.call,
                            "VISE::_CREATE_OBJECT",
                            "u64,v3,b->i32",
                            item.hash,
                            item.x,
                            item.y,
                            item.z,
                            false
                        )
                        if ok_spawn and accepted == 1 then
                            item.state = "polling"
                            item.age = 0.0
                            item.poll_timer = 0.0
                            budget.left -= 1
                        else
                            item.retries += 1
                            if item.retries >= 4 then
                                self:_release_model_ref(item.model)
                                if item.is_custom and not self._custom_mesh_loaded and not self._fallback_enqueued then
                                    trigger_fallback = true
                                end
                                remove = true
                            end
                        end
                    else
                        deferred_nearby = true
                    end
                else
                    deferred_nearby = true
                end
            end
        end

        if not remove and not deferred_nearby then
            item.age += dt
        end

        if not remove and item.age >= timeout then
            self:_release_model_ref(item.model)
            self:_emit(string.format("prop timeout '%s' (state=%s is_custom=%s)", item.model, item.state, tostring(item.is_custom)))
            if item.is_custom and not self._custom_mesh_loaded and not self._fallback_enqueued then
                trigger_fallback = true
            elseif not self._custom_mesh_loaded then
                self._status = "Prop timeout: " .. item.model
            end
            remove = true""",
        ),
        (
            """                        pcall(vise.native.call, "ENTITY::FREEZE_ENTITY_POSITION", "h,b->", h, true)
                        if item.visible == false then
                            pcall(vise.native.call, "ENTITY::SET_ENTITY_VISIBLE", "h,b->", h, false)
                        else
                            pcall(vise.native.call, "ENTITY::SET_ENTITY_VISIBLE", "h,b->", h, true)
                        end""",
            """                        pcall(vise.native.call, "ENTITY::FREEZE_ENTITY_POSITION", "h,b->", h, true)
                        if item.visible == false then
                            pcall(vise.native.call, "ENTITY::SET_ENTITY_VISIBLE", "h,b->", h, false)
                            pcall(vise.native.call, "ENTITY::SET_ENTITY_COLLISION", "h,b,b,b->", h, true, true, false)
                        else
                            pcall(vise.native.call, "ENTITY::SET_ENTITY_VISIBLE", "h,b->", h, true)
                            pcall(vise.native.call, "ENTITY::SET_ENTITY_ALPHA", "h,i32,b->", h, 255, false)
                            if not item.is_custom then
                                pcall(vise.native.call, "ENTITY::SET_ENTITY_COLLISION", "h,b,b,b->", h, true, true, false)
                            end
                        end""",
        ),
        # 2d. _tick_bikes: check accepted == 1, use 10.0m search radius for bikes, and pass (true, 0, true) to SET_VEHICLE_ON_GROUND_PROPERLY!
        (
            """                    local ok_spawn = pcall(
                        vise.native.call,
                        "VISE::_CREATE_VEHICLE",
                        "u64,v3,f32->i32",
                        item.hash,
                        item.x,
                        item.y,
                        item.z,
                        item.heading
                    )
                    if ok_spawn then
                        item.state = "polling"
                        item.poll_timer = 0.0
                        budget.left -= 1""",
            """                    local ok_spawn, accepted = pcall(
                        vise.native.call,
                        "VISE::_CREATE_VEHICLE",
                        "u64,v3,f32->i32",
                        item.hash,
                        item.x,
                        item.y,
                        item.z,
                        item.heading
                    )
                    if ok_spawn and accepted == 1 then
                        item.state = "polling"
                        item.age = 0.0
                        item.poll_timer = 0.0
                        budget.left -= 1""",
        ),
        (
            """function Cs2Arena:_tick_bikes(dt: number, budget: { left: number })
    local radius = self._poll_radius""",
            """function Cs2Arena:_tick_bikes(dt: number, budget: { left: number })
    local radius = math.max(10.0, self._poll_radius)""",
        ),
        (
            """pcall(vise.native.call, "VEHICLE::SET_VEHICLE_ON_GROUND_PROPERLY", "h,b,i32,b->b", found_handle, false, 0, false)""",
            """pcall(vise.native.call, "VEHICLE::SET_VEHICLE_ON_GROUND_PROPERLY", "h,b,i32,b->b", found_handle, true, 0, true)""",
        ),
    ],
)

# =========================================================================
# 3. lib/cs2_combat.luau — Worker 1 P0/P1/P2 fixes
# =========================================================================
patch_file(
    r"scripts\lib\cs2_combat.luau",
    [
        # 3a. P0 CRITICAL: Fix BOT_WEAPON_M4 & BOT_WEAPON_SMG hashes (verified against Kerosene/weapons.txt!)
        (
            """local BOT_WEAPON_M4 = 0xB4CEB6BD
local BOT_WEAPON_SMG = 0xE8200B5D
local BOT_WEAPON_AK = 0x5DD5E66D""",
            """local BOT_WEAPON_M4 = 0x298D4E30  -- Duke 556 (Carbine Rifle, verified in Kerosene/weapons.txt)
local BOT_WEAPON_SMG = 0x78F78BAD -- AdB PD-90 (Assault SMG, verified in Kerosene/weapons.txt)
local BOT_WEAPON_AK = 0x5DD5E66D  -- Kozlov KZ-59 (Assault Rifle, verified in Kerosene/weapons.txt)""",
        ),
        # 3b. P0 CRITICAL: Fix 5 Buy Menu weapon hashes (Deagle, P90, Shotgun, M4, AWP — all verified in Kerosene/weapons.txt!)
        (
            """        slot = 1,
        hash = 0x83E01A9B,
        name = "Kalinga .50 (Deagle)",""",
            """        slot = 1,
        hash = 0x29EB8AE0,
        name = "Kalinga .50 (Deagle)",""",
        ),
        (
            """        slot = 2,
        hash = 0xE8200B5D,
        name = "PD-90 SMG (P90)",""",
            """        slot = 2,
        hash = 0x78F78BAD,
        name = "PD-90 SMG (P90)",""",
        ),
        (
            """        slot = 3,
        hash = 0xF83634D3,
        name = "Combat Shotgun",""",
            """        slot = 3,
        hash = 0x8A47693C,
        name = "Combat Shotgun",""",
        ),
        (
            """        slot = 5,
        hash = 0xB4CEB6BD,
        name = "Carbine Rifle (M4)",""",
            """        slot = 5,
        hash = 0x298D4E30,
        name = "Carbine Rifle (M4)",""",
        ),
        (
            """        slot = 6,
        hash = 0xBD56DB74,
        name = "Heavy Sniper (AWP)",""",
            """        slot = 6,
        hash = 0xF6F083A9,
        name = "Heavy Sniper (AWP)",""",
        ),
        # 3c. Clean mission-entity claim in delete_entity_safe
        (
            """local function delete_entity_safe(h: any): boolean
    if not native_available() or not handle_valid(h) then
        return false
    end
    if not entity_exists(h) then
        return false
    end
    local b = buffer.create(16)
    buffer.writestring(b, 0, h, 16)
    local ok = native_call("ENTITY::DELETE_ENTITY", "buf->", b)
    return ok
end""",
            """local function delete_entity_safe(h: any): boolean
    if not native_available() or not handle_valid(h) then
        return false
    end
    if not entity_exists(h) then
        return false
    end
    native_call("ENTITY::SET_ENTITY_AS_MISSION_ENTITY", "h,b,b->", h, true, true)
    local b = buffer.create(16)
    buffer.writestring(b, 0, h, 16)
    local ok = native_call("ENTITY::DELETE_ENTITY", "buf->", b)
    return ok
end""",
        ),
        # 3d. Track round-start debounce & claimed handles for direct fallback
        (
            """        _world_nav = nil,
        _world_nav_checked = false,
        spawn_backend = "none",""",
            """        _world_nav = nil,
        _world_nav_checked = false,
        _start_round_debounce = 0.0,
        _claimed_bot_handles = {},
        spawn_backend = "none",""",
        ),
        (
            """    self._spawned_with_handle = 0
    self._spawn_requested_direct = 0
    self._last_kill_pos = nil""",
            """    self._spawned_with_handle = 0
    self._spawn_requested_direct = 0
    self._claimed_bot_handles = {}
    self._last_kill_pos = nil""",
        ),
        # 3e. start_round debounce, stale _cached_player_dead reset, increment round only after queued > 0
        (
            """    local player_ped = resolve_player_ped(ped)
    if not player_ped then
        return false, "Player ped handle unavailable"
    end

    self:_despawn_bots()
    self.round += 1
    self.round_timer = self.round_duration
    self.phase = "active"
    self._wave_cleared_awarded = false
    self._wanted_clear_timer = 0.0
    self.focus_meter = 100.0""",
            """    if (self._start_round_debounce or 0.0) > 0.0 then
        return false, "Round start debounced"
    end
    local player_ped = resolve_player_ped(ped)
    if not player_ped then
        return false, "Player ped handle unavailable"
    end
    self._start_round_debounce = 1.0

    self:_despawn_bots()
    self._cached_player_dead = false
    self._player_poll_timer = 0.0
    self.round_timer = self.round_duration
    self.phase = "active"
    self._wave_cleared_awarded = false
    self._wanted_clear_timer = 0.0
    self.focus_meter = 100.0""",
        ),
        (
            """    self.bots_spawned_count = queued
    self.pending_spawns = queued
    if queued == 0 then
        self.phase = "idle"
        return false, "No valid CT spawn positions"
    end

    self:_push_feed("ROUND " .. tostring(self.round) .. " LIVE", tostring(queued) .. " CTs", self.spawn_backend, "info", 4.5)""",
            """    self.bots_spawned_count = queued
    self.pending_spawns = queued
    if queued == 0 then
        self.phase = "idle"
        return false, "No valid CT spawn positions"
    end
    self.round += 1

    self:_push_feed("ROUND " .. tostring(self.round) .. " LIVE", tostring(queued) .. " CTs", self.spawn_backend, "info", 4.5)""",
        ),
        (
            """    self._wave_cleared_awarded = false
    self._prev_player_hp = nil
end""",
            """    self._wave_cleared_awarded = false
    self._prev_player_hp = nil
    self._cached_player_dead = false
    self._player_poll_timer = 0.0
    self._start_round_debounce = 0.0
end""",
        ),
        # 3f. Tick debounce + fix P0 direct fallback (`req_id == 1`, keep model ref until despawn, poll PED::GET_CLOSEST_PED + timeout!)
        (
            """    local frame_dt = clamp_num(if type(dt) == "number" then dt else 0.016, MIN_DT, MAX_DT)""",
            """    local frame_dt = clamp_num(if type(dt) == "number" then dt else 0.016, MIN_DT, MAX_DT)
    if (self._start_round_debounce or 0.0) > 0.0 then
        self._start_round_debounce = math.max(0.0, self._start_round_debounce - frame_dt)
    end""",
        ),
        (
            """            if resolved ~= nil and entity_exists(resolved) then
                bot.handle = resolved
                bot.state = "alive"
                if not bot.counted_handle then
                    bot.counted_handle = true
                    self._spawned_with_handle += 1
                end
                self:_arm_and_task_bot(bot, player_ped)
                alive += 1""",
            """            if resolved ~= nil and entity_exists(resolved) then
                bot.handle = resolved
                self._claimed_bot_handles[resolved] = true
                bot.state = "alive"
                if not bot.counted_handle then
                    bot.counted_handle = true
                    self._spawned_with_handle += 1
                end
                self:_arm_and_task_bot(bot, player_ped)
                alive += 1""",
        ),
        (
            """                    local ok_create, req_id = native_call(
                        "VISE::_CREATE_PED",
                        "u64,v3,f32->i32",
                        bot.model_hash,
                        bot.x,
                        bot.y,
                        bot.z,
                        bot.heading
                    )
                    native_call("STREAMING::SET_MODEL_AS_NO_LONGER_NEEDED", "u64->", bot.model_hash)
                    self._requested_models[bot.model_hash] = nil
                    if ok_create and type(req_id) == "number" then
                        bot.state = "spawn_requested"
                        self._spawn_requested_direct += 1
                        direct_pending += 1
                    else
                        bot.model_idx += 1
                        if self:_try_spawn_direct(bot) then
                            pending += 1
                        end
                    end
                elseif bot.spawn_elapsed >= SPAWN_TIMEOUT_SEC then
                    native_call("STREAMING::SET_MODEL_AS_NO_LONGER_NEEDED", "u64->", bot.model_hash)
                    self._requested_models[bot.model_hash] = nil
                    bot.model_idx += 1
                    if self:_try_spawn_direct(bot) then
                        pending += 1
                    end
                else
                    pending += 1
                end
            else
                bot.state = "failed"
            end
        elseif bot.state == "spawn_requested" then
            direct_pending += 1""",
            """                    local ok_create, req_id = native_call(
                        "VISE::_CREATE_PED",
                        "u64,v3,f32->i32",
                        bot.model_hash,
                        bot.x,
                        bot.y,
                        bot.z,
                        bot.heading
                    )
                    if ok_create and req_id == 1 then
                        bot.state = "spawn_requested"
                        bot.spawn_elapsed = 0.0
                        self._spawn_requested_direct += 1
                        direct_pending += 1
                    else
                        bot.model_idx += 1
                        if self:_try_spawn_direct(bot) then
                            pending += 1
                        end
                    end
                elseif bot.spawn_elapsed >= SPAWN_TIMEOUT_SEC then
                    bot.model_idx += 1
                    if self:_try_spawn_direct(bot) then
                        pending += 1
                    end
                else
                    pending += 1
                end
            else
                bot.state = "failed"
            end
        elseif bot.state == "spawn_requested" then
            bot.spawn_elapsed += frame_dt
            local out_ped = buffer.create(16)
            local ok_cp, found = native_call(
                "PED::GET_CLOSEST_PED",
                "v3,f32,b,b,buf,b,b,b,b->b",
                bot.x,
                bot.y,
                bot.z,
                14.0,
                true,
                true,
                out_ped,
                false,
                false,
                false,
                false
            )
            local claimed: string? = nil
            if ok_cp and found == true then
                local cand = buffer.readstring(out_ped, 0, 16)
                if handle_valid(cand) and cand ~= player_ped and not self._claimed_bot_handles[cand] and entity_exists(cand) then
                    local ok_m, ent_m = native_call("ENTITY::GET_ENTITY_MODEL", "h->u64", cand)
                    if not ok_m or type(ent_m) ~= "string" or type(bot.model_hash) ~= "string"
                        or string.upper(ent_m) == string.upper(bot.model_hash) then
                        claimed = cand
                    end
                end
            end
            if claimed ~= nil then
                bot.handle = claimed
                self._claimed_bot_handles[claimed] = true
                bot.state = "alive"
                if not bot.counted_handle then
                    bot.counted_handle = true
                    self._spawned_with_handle += 1
                end
                self:_arm_and_task_bot(bot, player_ped)
                alive += 1
            elseif bot.spawn_elapsed >= SPAWN_TIMEOUT_SEC then
                bot.state = "failed"
            else
                direct_pending += 1
            end""",
        ),
    ],
)

print("\nALL P0/P1/P2 WORKER 1 FIXES INTEGRATED CLEANLY!")
