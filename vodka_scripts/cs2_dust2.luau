-- de_dust2 for Vodka + VISE. M / L1+Up builds the arena, N cycles spots,
-- P starts a wave, H deploys locally, and Delete returns the player to ground.
local Cs2Arena = require("cs2_arena")
local Cs2Combat = require("cs2_combat")
local Cs2Hud = require("cs2_hud")
local ViseHelpers = require("vise_helpers")
local Cs2Movement = require("cs2_movement")
-- The whole map (156 pieces with CS2 textures) must be built within this time.
local BUILD_LIMIT_SEC = 1500
-- Dust 2 is always a sunny afternoon: while the map is up the clock is held there
local DAY_HOUR = 14
local day_timer = 0.0
local day_locked = false
local ghost_town = false

local BUY_KEYS = { "1", "2", "3", "4", "5", "6", "7", "8", "9" }
local AK47_HASH = 0x5DD5E66D
local DEPLOY_DEBOUNCE_SEC = 1.2

-- Verified GTA VI 1.0.2.1 menu/script control hashes (scripts/lib/ui_kit_game.luau): works on USB/BT PS5 DualSense!
-- Gameplay Weapon Wheel (0xAC4BD4F1) & Cover (0xDE794E3E) excluded from detection so we can suppress them cleanly.
local PAD_GAME_HASHES: { [string]: { number } } = {
    L1 = { 0xCBD5B26E, 0xE624C062, 0xE885EF16 },
    R1 = { 0x110AD1D2, 0x91E9231C, 0x17BEC168 },
    DPAD_UP = { 0x911CB09E, 0x0DC15ADD, 0x6319DB71 },
    DPAD_DOWN = { 0x4403F97F, 0xB1DA5574, 0x05CA7C52 },
    DPAD_LEFT = { 0xAD7FCC5B, 0x1AF81D9E, 0xA65EBAB4 },
    DPAD_RIGHT = { 0x65F9EC5B, 0x82A9B758, 0xDEB34313 },
    CROSS = { 0x43DBF61F, 0x37933367, 0xC7B5340A },
    CIRCLE = { 0x308588E6, 0x22A3B800, 0x156F7119 },
    SQUARE = { 0xFBD7B3E6, 0xA4DB0458, 0x6DB8C62F },
    TRIANGLE = { 0xD596CFB0, 0x771D6E13, 0x7C0162C0 },
}

local PAD_XINPUT_NAMES: { [string]: { string } } = {
    L1 = { "LB", "L1" },
    R1 = { "RB", "R1" },
    DPAD_UP = { "DPAD_UP" },
    DPAD_DOWN = { "DPAD_DOWN" },
    DPAD_LEFT = { "DPAD_LEFT" },
    DPAD_RIGHT = { "DPAD_RIGHT" },
    CROSS = { "A", "CROSS" },
    CIRCLE = { "B", "CIRCLE" },
    SQUARE = { "X", "SQUARE" },
    TRIANGLE = { "Y", "TRIANGLE" },
}

-- Suppress phone/radar/char-wheel/weapon-wheel/cover/radio/jump/vehicle exit while holding L1/R1 + 0.25s grace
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
}

local BUY_MENU_BLOCK_CONTROLS: { number } = {
    0x4CF871D0, -- phone
    0x0F39B3D4, -- radar mode
    0x972F8D1E, -- character wheel
    0xAC4BD4F1, -- weapon wheel
    0xD9D0E1C0, -- jump
    0x8FFC75D6, -- sprint
    0xCEFD9220, -- enter vehicle
    0x07CE1E61, -- attack
    0xF84FA74F, -- aim
    0xB2F377E8, -- melee
    0xE30CD707, -- reload
    0xDE794E3E, -- cover
    0xDB096B85, -- duck
    0x06052D11, -- dive
    0x9469BE68, -- draw weapon
    0xFEFAB9B4, -- vehicle exit
}

local PAD_BUTTON_LIST = { "L1", "R1", "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT", "CROSS", "CIRCLE", "SQUARE", "TRIANGLE" }

local arena = Cs2Arena.new({
    log = function(msg: string)
        vise.log("[cs2_arena] " .. msg)
    end,
})

local combat = Cs2Combat.new({
    log = function(msg: string)
        vise.log("[cs2_combat] " .. msg)
    end,
})
-- CS2 movement (OFF by default; toggled from the UI / R1+Square / K)
local movement = Cs2Movement.new({
    log = function(msg: string)
        vise.log("[cs2_movement] " .. msg)
    end,
    arena = arena,
    combat = combat,
    debug = true, -- logs commanded vs measured speed every 2 s (first tests)
})

local hud_visible = true
local pending_action: string? = nil
local buy_slot_request: number? = nil
local last_ped: string? = nil
local menu_sync_ready = false
local init_notice_done = false

local fly_roam_enabled = false
local fly_pos: { x: number, y: number, z: number }? = nil
local frozen_entity: string? = nil
local deploy_debounce = 0.0
local roam_wanted_timer = 0.0
local ground_flush_mode = true
local active_venue_key = "gellhorn"
local pending_build = nil
local ground_exit = nil

-- Dual-backend pad edge detector
local pad_cur: { [string]: boolean } = {}
local pad_prev: { [string]: boolean } = {}
local pad_buy_slot = 4 -- default cursor on AK-47
local pad_nav_repeat_timer = 0.0
local buy_menu_close_grace = 0.0
local combo_block_grace = 0.0

local function get_player_ped(): string?
    if not vise.native.available() then
        return nil
    end
    local ok, ped = pcall(vise.native.call, "PLAYER::PLAYER_PED_ID", "->h")
    if ok and vise.native.handle_valid(ped) then
        return ped
    end
    return nil
end

local function get_active_entity(ped: string): (string, boolean)
    local ok_in, in_veh = pcall(vise.native.call, "PED::IS_PED_IN_ANY_VEHICLE", "h,b,b,b->b", ped, true, false, false)
    if ok_in and in_veh == true then
        local ok_v, veh = pcall(vise.native.call, "PED::GET_VEHICLE_PED_IS_USING", "h,b->h", ped, false)
        if ok_v and vise.native.handle_valid(veh) then
            return veh, true
        end
    end
    return ped, false
end

local function get_entity_transform(ent: string): (boolean, number, number, number, number)
    local ok_p, px, py, pz = pcall(vise.native.call, "ENTITY::GET_ENTITY_COORDS", "h,b->v3", ent, true)
    if not ok_p or type(px) ~= "number" or type(py) ~= "number" or type(pz) ~= "number" then
        return false, 0.0, 0.0, 0.0, 0.0
    end
    local ok_h, h_rad = pcall(vise.native.call, "ENTITY::GET_ENTITY_HEADING", "h->f32", ent)
    local heading = if ok_h and type(h_rad) == "number" then h_rad else 0.0
    return true, px, py, pz, heading
end

local function unfreeze_entity_safe(ent: string?)
    if ent ~= nil and vise.native.available() and vise.native.handle_valid(ent) then
        pcall(vise.native.call, "ENTITY::FREEZE_ENTITY_POSITION", "h,b->", ent, false)
    end
end

local function clear_wanted_safe(ped: string)
    pcall(vise.native.call, "PLAYER::CLEAR_PLAYER_WANTED_LEVEL", "h->", ped)
end

local function poll_pad_state()
    local has_native = vise.native.available()
    local has_xinput = type(vise.input.pad_is_down) == "function"
    for _, btn in ipairs(PAD_BUTTON_LIST) do
        pad_prev[btn] = pad_cur[btn] == true
        local down = false
        if has_native then
            local hashes = PAD_GAME_HASHES[btn]
            if hashes ~= nil then
                for _, h in ipairs(hashes) do
                    local ok, pressed = pcall(vise.native.call, "PAD::IS_CONTROL_PRESSED", "i32,u32->b", 0, h)
                    if ok and pressed == true then
                        down = true
                        break
                    end
                end
            end
        end
        if not down and has_xinput then
            local xnames = PAD_XINPUT_NAMES[btn]
            if xnames ~= nil then
                for _, xn in ipairs(xnames) do
                    local ok, pressed = pcall(vise.input.pad_is_down, xn)
                    if ok and pressed == true then
                        down = true
                        break
                    end
                end
            end
        end
        pad_cur[btn] = down
    end
end

local function pad_down(btn: string): boolean
    return pad_cur[btn] == true
end

local function pad_pressed(btn: string): boolean
    return pad_cur[btn] == true and pad_prev[btn] ~= true
end

local function block_gameplay_for_buy_menu()
    if not vise.native.available() then
        return
    end
    for _, h in ipairs(BUY_MENU_BLOCK_CONTROLS) do
        pcall(vise.native.call, "PAD::DISABLE_CONTROL_ACTION", "i32,u32,b->", 0, h, false)
    end
end

local function probe_ground_z_streaming(wx: number, wy: number): (boolean, number)
    pcall(vise.native.call, "STREAMING::REQUEST_COLLISION_AT_COORD", "v3->", wx, wy, 60.0)
    local out_z = buffer.create(4)
    local out_norm = buffer.create(16)
    for _, probe_h in ipairs({ 220.0, 150.0, 100.0, 60.0, 35.0 }) do
        local ok, hit = pcall(
            vise.native.call,
            "MISC::GET_GROUND_Z_AND_NORMAL_FOR_3D_COORD",
            "v3,buf,buf->b",
            wx,
            wy,
            probe_h,
            out_z,
            out_norm
        )
        if ok and hit == true then
            local gz = buffer.readf32(out_z, 0)
            if type(gz) == "number" and gz == gz and gz > -20.0 and gz < 500.0 then
                return true, gz
            end
        end
    end
    return false, 0.0
end

local function release_fly_freeze(ped: string?)
    unfreeze_entity_safe(frozen_entity)
    if ped ~= nil then
        unfreeze_entity_safe(ped)
        local active_ent, in_veh = get_active_entity(ped)
        if in_veh then
            unfreeze_entity_safe(active_ent)
        end
    end
    frozen_entity = nil
    fly_pos = nil
end

local function set_fly_roam(on: boolean, ped: string?)
    if on then
        if ped ~= nil then
            local ent, in_veh = get_active_entity(ped)
            if in_veh then
                fly_roam_enabled = false
                release_fly_freeze(ped)
                vise.log("[cs2_dust2] Fly-Roam blocked on bike/vehicle (stays unfrozen)")
                return
            end
            local ok_t, px, py, pz = get_entity_transform(ent)
            if ok_t then
                fly_pos = { x = px, y = py, z = pz }
                pcall(vise.native.call, "ENTITY::FREEZE_ENTITY_POSITION", "h,b->", ent, true)
                frozen_entity = ent
            end
        end
        fly_roam_enabled = true
        vise.log("[cs2_dust2] Fly-Roam ON (opt-in; auto-disables on bike)")
    else
        local was_on = fly_roam_enabled
        fly_roam_enabled = false
        release_fly_freeze(ped)
        if was_on then
            vise.log("[cs2_dust2] Fly-Roam OFF (ped & vehicle unfrozen)")
        end
    end
end

local function move_entity(ent, x, y, z)
    pcall(vise.native.call, "STREAMING::REQUEST_COLLISION_AT_COORD", "v3->", x, y, z)
    return pcall(vise.native.call, "ENTITY::SET_ENTITY_COORDS_NO_OFFSET", "h,v3,b,b,b,f32->",
        ent, x, y, z, false, false, false, 0.0)
end

local function leave_platform(ped)
    if pending_build then
        local job = pending_build
        if vise.native.available() and vise.native.handle_valid(job.entity) then
            move_entity(job.entity, job.x, job.y, job.ground + 1)
            unfreeze_entity_safe(job.entity)
        end
        pending_build = nil
    elseif ped and ground_exit then
        local ent = get_active_entity(ped)
        local ok, x,y,z = get_entity_transform(ent)
        local az = arena:get_anchor().z
        if ok and arena:is_inside_map(x,y) and z > az - 6 and z < az + arena:map_top() + 2 then
            move_entity(ent, ground_exit.x, ground_exit.y, ground_exit.z + 1)
        end
    end
    ground_exit = nil
end

local function enter_spot(ped, next_spot)
    local ent = get_active_entity(ped)
    local ok, message
    if next_spot then
        ok, message = arena:warp_to_next_landmark(ent)
    else
        ok, message = arena:warp_to_landmark(ent, 1)
    end
    if ok then
        pcall(vise.native.call, "ENTITY::SET_ENTITY_VISIBLE", "h,b->", ped, true)
        pcall(vise.native.call, "ENTITY::RESET_ENTITY_ALPHA", "h->", ped)
        unfreeze_entity_safe(ent)
        combat:equip_weapon_hash(ped, AK47_HASH, 150)
    end
    vise.log("[cs2_arena] " .. tostring(message))
    return ok
end

local function start_build(ped, x, y, ground, heading, remote)
    set_fly_roam(false, ped)
    leave_platform(ped)
    combat:cleanup()
    arena:clear_layout()
    clear_wanted_safe(ped)
    local ent = get_active_entity(ped)
    pending_build = { ped = ped, entity = ent, x = x, y = y, ground = ground,
        heading = heading, probing = remote, started = false, elapsed = 0, probe_timer = 0 }
    pcall(vise.native.call, "ENTITY::FREEZE_ENTITY_POSITION", "h,b->", ent, true)
    if remote then move_entity(ent, x, y, ground + 4) end
end

local function update_build(ped, dt)
    local job = pending_build
    if not job then return end
    job.elapsed += dt
    if ped ~= job.ped or get_active_entity(ped) ~= job.entity then
        leave_platform(ped)
        arena:cleanup()
        return
    end
    if job.probing then
        job.probe_timer -= dt
        if job.probe_timer > 0 then return end
        job.probe_timer = 0.2
        local hit, height = probe_ground_z_streaming(job.x, job.y)
        if hit then job.ground = height end
        if not hit and job.elapsed < 6 then return end
        job.probing = false
    end
    -- Footprint scan: the map must sit on top of whatever the world has there
    -- (buildings, stands, walls), so nothing pokes through its floors.
    if not job.scanned then
        if not job.scan then
            job.scan = { points = {}, i = 1, pass = 1, wait = 0, top = job.ground, hits = 0 }
            local c, s = math.cos(job.heading or 0), math.sin(job.heading or 0)
            local hx, hy = arena:map_half()
            for lx = -hx, hx, 8 do
                for ly = -hy, hy, 8 do
                    table.insert(job.scan.points, { x = job.x + lx*c - ly*s, y = job.y + lx*s + ly*c })
                end
            end
        end
        local sc = job.scan
        if sc.pass == 1 then
            for _, p in sc.points do
                pcall(vise.native.call, "STREAMING::REQUEST_COLLISION_AT_COORD", "v3->", p.x, p.y, job.ground + 10)
            end
            sc.pass, sc.wait = 2, 1.2
            return
        end
        if sc.wait > 0 then sc.wait -= dt return end
        for _ = 1, 12 do
            local p = sc.points[sc.i]
            if not p then break end
            sc.i += 1
            local hit, gz = probe_ground_z_streaming(p.x, p.y)
            if hit and gz > job.ground - 20 then
                sc.hits += 1
                if gz > sc.top then sc.top = gz end
            end
        end
        if sc.i <= #sc.points then return end
        job.scanned = true
        job.base_ground = job.ground
        job.ground = sc.top
        vise.log(string.format("[cs2_arena] Footprint scan: %d/%d hits, ground %.1f, highest %.1f -> map lifted %.1f m",
            sc.hits, #sc.points, job.base_ground, sc.top, sc.top - job.base_ground))
    end
    if not job.started then
        job.started = true
        local offset = if ground_flush_mode then Cs2Arena.FLUSH_Z_OFFSET else Cs2Arena.ELEVATED_Z_OFFSET
        local ok = arena:deploy(job.x, job.y, job.ground + offset, job.heading)
        if not ok then leave_platform(ped) end
    elseif arena:is_deployed() then
        if enter_spot(ped, false) then
            ground_exit = { x = job.x, y = job.y, z = job.base_ground or job.ground }
            pending_build = nil
        else
            leave_platform(ped)
            arena:cleanup()
        end
    elseif not arena:get_state().building or job.elapsed > BUILD_LIMIT_SEC then
        local timed_out = job.elapsed > BUILD_LIMIT_SEC
        leave_platform(ped)
        if timed_out then
            arena:abort_build("Build time limit")
            vise.log("[cs2_arena] Build timed out. Returned to ground.")
        end
    end
end

local function pick_nearest_venue_key(ped: string): string
    local ok_t, px, py = get_entity_transform(ped)
    if not ok_t then
        return active_venue_key
    end
    local best_k = active_venue_key
    local best_d2 = math.huge
    for k, v in pairs(Cs2Arena.VENUES) do
        local dx = v.x - px
        local dy = v.y - py
        local d2 = dx * dx + dy * dy
        if d2 < best_d2 then
            best_d2 = d2
            best_k = k
        end
    end
    return best_k
end

local function start_venue_deploy(ped: string, venue_key: string?)
    if deploy_debounce > 0.0 then
        return
    end
    deploy_debounce = DEPLOY_DEBOUNCE_SEC
    local key = venue_key or pick_nearest_venue_key(ped)
    local v = Cs2Arena.VENUES[key] or Cs2Arena.VENUES.gellhorn
    active_venue_key = key

    set_fly_roam(false, ped)
    clear_wanted_safe(ped)

    local cur = arena:get_anchor()
    local requested_z = if ground_exit then ground_exit.z
        + (if ground_flush_mode then Cs2Arena.FLUSH_Z_OFFSET else Cs2Arena.ELEVATED_Z_OFFSET) else nil
    if arena:is_deployed() and math.abs(cur.x-v.x) < 2 and math.abs(cur.y-v.y) < 2
        and requested_z and math.abs(requested_z-cur.z) < 0.1 then
        enter_spot(ped, false)
        return
    end
    start_build(ped, v.x, v.y, v.fallback_z, 0, true)
end

local function execute_deploy_here(ped)
    if deploy_debounce > 0 then return end
    deploy_debounce = DEPLOY_DEBOUNCE_SEC
    local ok, x,y,z,h = get_entity_transform(ped)
    if not ok then return end
    if ground_exit and arena:is_inside_map(x,y) then
        start_build(ped, ground_exit.x, ground_exit.y, ground_exit.z, arena:get_anchor().heading, false)
    else
        local hit, gz = probe_ground_z_streaming(x,y)
        -- Deploy Here also works on hills and rooftops above the fixed venue probe range.
        local base = if hit and math.abs(gz-z) < 4 then gz else z-0.9
        start_build(ped, x,y,base,h,false)
    end
end

local function execute_full_cleanup()
    local ped = get_player_ped()
    leave_platform(ped)
    set_fly_roam(false, ped)
    combat:cleanup()
    movement:cleanup(ped)
    arena:cleanup()
    if ghost_town then
        ghost_town = false
        pcall(vise.native.call, "VEHICLE::_SET_VEHICLE_DENSITY_MULTIPLIER_CAP", "f32->", 1.0)
    end
    if day_locked then
        ViseHelpers.set_weather(nil)
        day_locked = false
    end
    if vise.native.available() then
        pcall(vise.native.call, "MISC::SET_TIME_SCALE", "f32->", 1.0)
        if ped then
            unfreeze_entity_safe(ped)
            clear_wanted_safe(ped)
        end
    end
    vise.log("[cs2_dust2] full cleanup complete (unfrozen & 1.0x timescale)")
end

vise.events.on("vise.mods.restore_all", function()
    execute_full_cleanup()
end)

vise.on_unload(function(_reason: string)
    execute_full_cleanup()
end)


local function update_roam_physics(ped: string, dt: number)
    local ent, in_veh = get_active_entity(ped)

    -- Hard invariant: sitting on a bike/vehicle ALWAYS forces Fly-Roam OFF & unfreezes both
    if in_veh and fly_roam_enabled then
        set_fly_roam(false, ped)
    end

    if fly_roam_enabled then
        if frozen_entity ~= ent then
            release_fly_freeze(ped)
            local ok_t, px, py, pz = get_entity_transform(ent)
            if ok_t then
                fly_pos = { x = px, y = py, z = pz }
                pcall(vise.native.call, "ENTITY::FREEZE_ENTITY_POSITION", "h,b->", ent, true)
                frozen_entity = ent
            end
        end
        if fly_pos == nil then
            return
        end

        local _, _, _, _, heading = get_entity_transform(ent)
        local fwd_x = -math.sin(heading)
        local fwd_y = math.cos(heading)
        local right_x = math.cos(heading)
        local right_y = math.sin(heading)

        local speed = if vise.input.is_down("SHIFT") then 16.0 else 7.5
        local move_f = 0.0
        local move_r = 0.0
        local move_z = 0.0
        if vise.input.is_down("W") then move_f += 1.0 end
        if vise.input.is_down("S") then move_f -= 1.0 end
        if vise.input.is_down("D") then move_r += 1.0 end
        if vise.input.is_down("A") then move_r -= 1.0 end
        if vise.input.is_down("SPACE") then move_z += 1.0 end
        if vise.input.is_down("CTRL") then move_z -= 1.0 end

        if move_f ~= 0.0 or move_r ~= 0.0 or move_z ~= 0.0 then
            fly_pos.x += (fwd_x * move_f + right_x * move_r) * speed * dt
            fly_pos.y += (fwd_y * move_f + right_y * move_r) * speed * dt
            fly_pos.z += move_z * (speed * 0.7) * dt
            pcall(
                vise.native.call,
                "ENTITY::SET_ENTITY_COORDS_NO_OFFSET",
                "h,v3,b,b,b,f32->",
                ent,
                fly_pos.x,
                fly_pos.y,
                fly_pos.z,
                false,
                false,
                false,
                0.0
            )
        end
        return
    end

    if ground_exit then
        local ok, x,y,z = get_entity_transform(ent)
        local missing_piece = not arena:is_deployed()
        local below_deck = ok and arena:is_inside_map(x,y) and z < arena:get_anchor().z - 1.5
            and z > ground_exit.z + 2.0
        if missing_piece or below_deck then
            if below_deck then move_entity(ent, ground_exit.x, ground_exit.y, ground_exit.z + 1) end
            execute_full_cleanup()
            vise.log("[cs2_arena] Platform support lost. Deployment cleared.")
        end
    end
end

-- Main tick loop (ALL native calls live strictly inside this callback)
vise.on_tick(function(dt: number)
    local safe_dt = if type(dt) == "number" and dt > 0.0 and dt < 0.25 then dt else (1.0 / 60.0)
    if deploy_debounce > 0.0 then
        deploy_debounce = math.max(0.0, deploy_debounce - safe_dt)
    end

    if not init_notice_done then
        init_notice_done = true
        vise.log("[cs2_arena] de_dust2 (real map, real collision) loaded. M / L1+Up deploys. P / L1+Down starts a wave.")
    end

    local ped = get_player_ped()
    if ped then
        last_ped = ped
        if arena:is_deployed() then
            day_timer -= safe_dt
            if day_timer <= 0.0 then
                day_timer = 5.0
                ViseHelpers.set_clock(DAY_HOUR, 0, 0)
                if not day_locked then
                    day_locked = ViseHelpers.set_weather("EXTRASUNNY", 2.0)
                    vise.log("[cs2_dust2] daytime held at " .. DAY_HOUR .. ":00, clear sky")
                end
            end
            roam_wanted_timer -= safe_dt
            if roam_wanted_timer <= 0.0 then
                roam_wanted_timer = 1.0
                clear_wanted_safe(ped)
            end
        end
    end

    update_build(ped, safe_dt)

    -- No GTA pedestrians while the map loads or is up. Traffic stays: over half the map's
    -- textures sit in the game's vehicle texture files, which go unloaded (white) with no cars about
    if arena:is_deployed() or arena:get_state().building then
        if not ghost_town then
            ghost_town = true
            vise.log("[cs2_dust2] GTA pedestrians off while the map is up")
        end
        pcall(vise.native.call, "PED::SET_PED_DENSITY_MULTIPLIER_THIS_FRAME", "f32->", 0.0)
        pcall(vise.native.call, "PED::SET_SCENARIO_PED_DENSITY_MULTIPLIER_THIS_FRAME", "f32->", 0.0)
        pcall(vise.native.call, "PED::_SET_WANDERING_PED_DENSITY_MULTIPLIER_THIS_FRAME", "f32->", 0.0)
    elseif ghost_town then
        ghost_town = false
        pcall(vise.native.call, "VEHICLE::_SET_VEHICLE_DENSITY_MULTIPLIER_CAP", "f32->", 1.0)
    end

    -- 1. Poll DualSense (native GameInput) + XInput fallback
    poll_pad_state()

    if buy_menu_close_grace > 0.0 then
        buy_menu_close_grace = math.max(0.0, buy_menu_close_grace - safe_dt)
        block_gameplay_for_buy_menu()
    end

    -- 2. Buy Menu navigation (PS5 Controller + Keyboard)
    if combat:is_buy_menu_open() then
        block_gameplay_for_buy_menu()

        local nav_up = pad_pressed("DPAD_UP")
        local nav_dn = pad_pressed("DPAD_DOWN")
        if pad_down("DPAD_UP") or pad_down("DPAD_DOWN") then
            pad_nav_repeat_timer -= safe_dt
            if pad_nav_repeat_timer <= 0.0 then
                if pad_down("DPAD_UP") then nav_up = true end
                if pad_down("DPAD_DOWN") then nav_dn = true end
                pad_nav_repeat_timer = 0.12
            end
        else
            pad_nav_repeat_timer = 0.35
        end

        if nav_up then
            pad_buy_slot = ((pad_buy_slot - 2) % 9) + 1
        elseif nav_dn then
            pad_buy_slot = (pad_buy_slot % 9) + 1
        elseif pad_pressed("CROSS") then
            buy_slot_request = pad_buy_slot
        elseif pad_pressed("CIRCLE") or (pad_down("R1") and pad_pressed("DPAD_RIGHT")) then
            combat:set_buy_menu_open(false)
            buy_menu_close_grace = 0.25
        end

        if vise.input.just_pressed("B") or vise.input.just_pressed("ESCAPE") or vise.input.just_pressed("ESC") or vise.input.just_pressed("0") then
            combat:set_buy_menu_open(false)
            buy_menu_close_grace = 0.20
        else
            for idx, key_name in ipairs(BUY_KEYS) do
                if vise.input.just_pressed(key_name) then
                    pad_buy_slot = idx
                    buy_slot_request = idx
                    break
                end
            end
        end
    else
        -- 3. PS5 DualSense Gameplay Combos (R1 + D-Pad Left stays untouched for Kerosene!)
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
            elseif pad_pressed("SQUARE") then
                pending_action = "toggle_movement"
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
        elseif vise.input.just_pressed("P") then
            pending_action = "start_round"
        elseif vise.input.just_pressed("U") then
            pending_action = "spawn_bike"
        elseif vise.input.just_pressed("Y") then
            pending_action = "clear_bikes"
        elseif vise.input.just_pressed("T") then
            pending_action = "toggle_focus"
        elseif vise.input.just_pressed("B") then
            combat:toggle_buy_menu()
            pad_nav_repeat_timer = 0.35
        elseif vise.input.just_pressed("K") then
            pending_action = "toggle_movement"
        elseif vise.input.just_pressed("DELETE") or vise.input.just_pressed("DEL") then
            pending_action = "cleanup"
        end
    end

    -- 5. Execute queued actions (tick thread only)
    if pending_action ~= nil then
        local act = pending_action
        pending_action = nil
        if act == "cleanup" then
            execute_full_cleanup()
        elseif act == "toggle_movement" then
            local on = movement:toggle(ped)
            vise.log("[cs2_dust2] CS2 movement: " .. (if on then "ON" else "OFF"))
        elseif pending_build ~= nil then
            -- Keep the staged entity still until the last arena piece is in place.
            vise.log("[cs2_arena] " .. arena:get_state().status .. " - waiting before " .. act)
        elseif ped ~= nil then
            if act == "deploy_venue" then
                start_venue_deploy(ped, nil)
            elseif act == "deploy_gellhorn" then
                start_venue_deploy(ped, "gellhorn")
            elseif act == "deploy_boone" then
                start_venue_deploy(ped, "boone")
            elseif act == "deploy_leaflinks" then
                start_venue_deploy(ped, "leaflinks")
            elseif act == "deploy_here" then
                execute_deploy_here(ped)
            elseif act == "next_landmark" then
                if not arena:is_deployed() then
                    start_venue_deploy(ped, active_venue_key)
                else
                    set_fly_roam(false, ped)
                    enter_spot(ped, true)
                end
            elseif act == "toggle_fly" then
                set_fly_roam(not fly_roam_enabled, ped)
            elseif act == "start_round" then
                set_fly_roam(false, ped)
                unfreeze_entity_safe(ped)
                local _, px, py, pz = get_entity_transform(ped)
                local on_deck = arena:is_deployed() and arena:is_inside_map(px, py)
                    and math.abs(pz-arena:get_anchor().z) < arena:map_top() + 2
                local points = if on_deck then arena:get_spawn_points().ct_spawns else nil
                local ok_r, msg = combat:start_round(ped, points, { arena_floor = on_deck })
                vise.log("[cs2_dust2] start_round: " .. tostring(ok_r) .. " " .. tostring(msg))
            elseif act == "spawn_bike" then
                set_fly_roam(false, ped)
                unfreeze_entity_safe(ped)
                local ok_b, msg = arena:cycle_and_spawn_bike(ped)
                vise.log("[cs2_dust2] spawn_bike (Fly-Roam forced OFF): " .. tostring(ok_b) .. " " .. tostring(msg))
            elseif act == "clear_bikes" then
                local removed = arena:clear_bikes()
                vise.log("[cs2_dust2] cleared bikes: " .. tostring(removed))
            elseif act == "toggle_focus" then
                local active = combat:toggle_focus()
                vise.log("[cs2_dust2] Focus slow-mo: " .. (if active then "ON (0.30x)" else "OFF (1.00x)"))
            elseif act == "toggle_elevation" then
                if deploy_debounce <= 0 then
                    ground_flush_mode = not ground_flush_mode
                    if ground_exit then
                        deploy_debounce = DEPLOY_DEBOUNCE_SEC
                        start_build(ped, ground_exit.x, ground_exit.y, ground_exit.z, arena:get_anchor().heading, false)
                    else
                        start_venue_deploy(ped, active_venue_key)
                    end
                end
            end
        else
            vise.log("[cs2_dust2] action skipped (no player ped): " .. act)
        end
    end

    if buy_slot_request ~= nil then
        local slot = buy_slot_request
        buy_slot_request = nil
        if ped ~= nil then
            local ok_buy, msg = combat:buy_slot(ped, slot)
            vise.log("[cs2_dust2] buy slot " .. tostring(slot) .. ": " .. tostring(ok_buy) .. " " .. tostring(msg))
        end
    end

    -- 6. Roam physics (auto-disengages Fly-Roam on bikes!)
    if ped ~= nil and pending_build == nil then
        update_roam_physics(ped, safe_dt)
    end

    -- 6b. CS2 movement (no-op unless enabled; steps aside in vehicles / ragdoll / fly-roam / building)
    movement:tick(safe_dt, ped, {
        fly_roam = fly_roam_enabled,
        busy = pending_build ~= nil,
    })

    -- 7. Per-tick updates for spawners, Focus meter, and bot tracking
    arena:tick(safe_dt)
    combat:tick(safe_dt, ped or last_ped, nil)
    menu_sync_ready = true
end)

-- Optional VISE Insert Menu floating panel (pure UI, zero natives)
vise.ui.on_menu(function()
    if not menu_sync_ready then
        return
    end
    vise.ui.window("CS2 de_dust2", function()
        local hs = combat:get_hud_state()
        local ast = arena:get_state()
        local venue = Cs2Arena.VENUES[active_venue_key] or Cs2Arena.VENUES.gellhorn
        vise.ui.text("Venue: " .. venue.name .. " | Mode: " .. (if ground_flush_mode then "Ground-Flush" else "Elevated"))
        vise.ui.text("Map: " .. tostring(ast.status) .. " | Spot: " .. tostring(ast.current_landmark))
        vise.ui.text(string.format("Props: %d/%d | Bikes: %d | Bots: %d/%d", ast.active_props, ast.active_props + ast.pending_props, ast.active_bikes, hs.alive_cts, hs.total_cts))
        vise.ui.separator()
        local next_vis, vis_ch = vise.ui.checkbox("Show CS2 HUD Overlay", hud_visible)
        if vis_ch then hud_visible = next_vis end
        local ms = movement:get_state() -- pure read, no natives
        local mv_on, mv_ch = vise.ui.checkbox("CS2 movement (R1+Sq / K)", ms.enabled)
        if mv_ch and mv_on ~= ms.enabled then
            pending_action = "toggle_movement" -- natives only run on the tick thread
        end
        if ms.enabled then
            vise.ui.text(string.format("Move: %s | %s | %.0f / %.0f u/s%s", ms.mode, ms.weapon,
                ms.speed_ups, ms.max_ups, if ms.crouched then " | crouched" else ""))
        end
        if vise.ui.button("Gellhorn Open (L1+Up)") then
            pending_action = "deploy_gellhorn"
        end
        vise.ui.same_line()
        if vise.ui.button("Boone Speedway") then
            pending_action = "deploy_boone"
        end
        vise.ui.same_line()
        if vise.ui.button("Leaf Links") then
            pending_action = "deploy_leaflinks"
        end
        vise.ui.text("de_dust2  |  real CS2 map, triangle-perfect collision")
        if vise.ui.button("Next Spot (L1+R)") then
            pending_action = "next_landmark"
        end
        vise.ui.same_line()
        if vise.ui.button("Spawn Bike (L1+L)") then
            pending_action = "spawn_bike"
        end
        vise.ui.same_line()
        if vise.ui.button("CT Wave (L1+Dn)") then
            pending_action = "start_round"
        end
        if vise.ui.button("Focus 0.3x (R1+Up)") then
            pending_action = "toggle_focus"
        end
        vise.ui.same_line()
        if vise.ui.button("Buy Menu (R1+R)") then
            combat:toggle_buy_menu()
        end
        vise.ui.same_line()
        if vise.ui.button("Fly-Roam (L1+Tri)") then
            pending_action = "toggle_fly"
        end
        if vise.ui.button("Toggle Ground-Flush / Elevated") then
            pending_action = "toggle_elevation"
        end
        vise.ui.same_line()
        if vise.ui.button("Full Cleanup (R1+Dn)") then
            pending_action = "cleanup"
        end
    end, {
        x = 60,
        y = 110,
        w = 450,
        h = 370,
    })
end)

-- Pure render-thread CS2 HUD overlay (ZERO native calls)
vise.ui.on_hud(function()
    if not hud_visible then
        return
    end
    Cs2Hud.render(combat:get_hud_state(), arena:get_state(), {
        roam_mode = fly_roam_enabled,
        selected_buy_slot = pad_buy_slot,
        streaming_warp = pending_build ~= nil,
    })
end)
