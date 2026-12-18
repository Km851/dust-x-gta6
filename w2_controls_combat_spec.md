# Worker 2 Spec — PS5 DualSense, Bike Unfreeze & Visible Bot Combat

**Target:** CS2 Dust 2 x GTA VI (`1.0.2.1`, VODKA + VISE v0.7.1, Luau 0.748, Kerosene v0.13.0-alpha)
**Audited Files:** `10_Vodka/scripts/cs2_dust2.luau`, `cs2_arena.luau`, `cs2_combat.luau`, `cs2_hud.luau`, `npc_director.luau`, `world_nav.luau`, `ui_kit_input.luau`, `ui_kit_game.luau`, `vise.log`
**Owner:** Worker 2 (Design & Patch Spec — Lead integrates into `10_Vodka/scripts/`)

---

## 1. Bike Freeze & DualSense Movement Fix

### Root Causes Verified in `vise.log` & Source
1. **Unconditional `Fly-Roam ON` on Deploy/Warp:**
   - `cs2_dust2.luau:138` (`execute_deploy_vcia`) and `cs2_dust2.luau:156` (`execute_deploy_here`) always call `set_fly_roam(true, ped)`, which freezes the player via `ENTITY::FREEZE_ENTITY_POSITION(ent, true)`.
   - In `vise.log`, every `warp T-Spawn` immediately logged `Fly-Roam ON (WASD move, SPACE up, CTRL down, SHIFT fast)` — locking out normal DualSense walking, aiming, shooting, and driving.
2. **Spawned Bike Immediately Re-Frozen Next Tick:**
   - In `vise.log`, `spawn_bike: true Spawning Principe Burnished Alvino` ran while `fly_roam_enabled == true`.
   - When `cs2_arena.luau:_tick_bikes` seated Jason via `PED::SET_PED_INTO_VEHICLE(item.ped, found_handle, -1)`, the very next tick of `update_roam_physics` (`cs2_dust2.luau:206-214`) saw `frozen_entity ~= ent` (`ent` changed from `ped` to `bike_handle`) and called `ENTITY::FREEZE_ENTITY_POSITION(bike_handle, true)` — freezing Jason on top of the bike.
3. **Unintentional Repeat `deploy_vcia` + Re-Freeze:**
   - `deploy_debounce` was `0.6s`, and re-triggering `deploy_vcia` while already deployed still warped to T-Spawn and forced `set_fly_roam(true, ped)` (occurred 9 times in `vise.log`).

### Required State Machine Rules
- **Rule A (Solid Ground Default = Fly-Roam OFF):** Deploying/warping to Dust 2 on solid ground starts with **`fly_roam_enabled = false`** and explicitly calls `FREEZE_ENTITY_POSITION(ped, false)` (and vehicle if mounted). Full DualSense walking, shooting, and driving work immediately.
- **Rule B (Bike Invariant):**
  1. Triggering `spawn_bike` immediately forces `set_fly_roam(false, ped)` and unfreezes `ped`.
  2. In `cs2_arena.luau:_tick_bikes`, after claiming `found_handle` and seating `item.ped`, **explicitly unfreeze both `found_handle` and `item.ped`** (`ENTITY::FREEZE_ENTITY_POSITION(..., false)`).
  3. In `cs2_dust2.luau:update_roam_physics`, whenever `in_veh == true` and `fly_roam_enabled == true`, **auto-disengage Fly-Roam** and unfreeze both `ent` (vehicle) and `ped`. A seated vehicle can NEVER be frozen by Fly-Roam.
- **Rule C (Strict Edge Detection & Debounce):**
  - Increase `deploy_debounce` to `1.2s` and use rising-edge pad tracking (`was_down` -> `down`) so holding `L1 + D-Pad Up` cannot double-fire.
  - `set_fly_roam(false, ped)` MUST unfreeze `frozen_entity`, `ped`, AND `get_active_entity(ped)` (if in a vehicle).

### Exact Luau Patch — `scripts/lib/cs2_arena.luau` (`_tick_bikes`)

Inside `Cs2Arena:_tick_bikes`, right after `if found_handle ~= nil then`:

```luau
                if found_handle ~= nil then
                    pcall(vise.native.call, "ENTITY::FREEZE_ENTITY_POSITION", "h,b->", found_handle, false)
                    pcall(vise.native.call, "ENTITY::SET_ENTITY_HEADING", "h,f32->", found_handle, item.heading)
                    if not self._custom_mesh_loaded then
                        pcall(vise.native.call, "VEHICLE::SET_VEHICLE_ON_GROUND_PROPERLY", "h,b,i32,b->b", found_handle, false, 0, false)
                    end
                    pcall(vise.native.call, "VEHICLE::SET_VEHICLE_FIXED", "h->", found_handle)
                    pcall(vise.native.call, "VEHICLE::SET_VEHICLE_DIRT_LEVEL", "h,f32->", found_handle, 0.0)
                    pcall(vise.native.call, "VEHICLE::SET_VEHICLE_ENGINE_HEALTH", "h,f32->", found_handle, 1.0)
                    pcall(vise.native.call, "VEHICLE::SET_VEHICLE_BODY_HEALTH", "h,f32->", found_handle, 1.0)
                    pcall(vise.native.call, "VEHICLE::SET_VEHICLE_ENGINE_ON", "h,b,b,b->", found_handle, true, true, false)

                    if item.ped ~= nil and does_entity_exist(item.ped) then
                        pcall(vise.native.call, "ENTITY::FREEZE_ENTITY_POSITION", "h,b->", item.ped, false)
                        pcall(vise.native.call, "PED::SET_PED_INTO_VEHICLE", "h,h,i32->", item.ped, found_handle, -1)
                        -- Re-assert unfrozen after seating so player can accelerate immediately on DualSense
                        pcall(vise.native.call, "ENTITY::FREEZE_ENTITY_POSITION", "h,b->", found_handle, false)
                    end

                    self._known_handles[found_handle] = true
                    table.insert(self._bikes, {
                        handle = found_handle,
                        model = item.model,
                        label = item.label,
                    })
                    self:_release_model_ref(item.model)
                    self._status = "Spawned " .. item.label
                    self:_emit(string.format("Bike ready & unfrozen: %s at (%.1f, %.1f, %.1f)", item.label, item.x, item.y, item.z))
                    remove = true
                end
```

### Exact Luau Patch — `scripts/cs2_dust2.luau` (Unfreeze & Deploy State Machine)

Replace `release_fly_freeze`, `set_fly_roam`, `execute_deploy_vcia`, `execute_deploy_here`, and the top of `update_roam_physics`:

```luau
local DEPLOY_DEBOUNCE_SEC = 1.2

local function unfreeze_entity_safe(ent: string?)
    if ent ~= nil and vise.native.available() and vise.native.handle_valid(ent) then
        pcall(vise.native.call, "ENTITY::FREEZE_ENTITY_POSITION", "h,b->", ent, false)
    end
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
                -- Hard rule: never freeze a bike or vehicle
                fly_roam_enabled = false
                release_fly_freeze(ped)
                vise.log("[cs2_dust2] Fly-Roam blocked while seated in vehicle (bike stays unfrozen)")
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

local function execute_deploy_vcia(ped: string)
    if deploy_debounce > 0.0 then
        return
    end
    deploy_debounce = DEPLOY_DEBOUNCE_SEC
    clear_wanted_safe(ped)

    -- Solid-ground default: ALWAYS start with Fly-Roam OFF so DualSense works immediately
    set_fly_roam(false, ped)

    local target_z = if use_sky_elevation then Cs2Arena.VCIA_SKY_Z else Cs2Arena.VCIA_RUNWAY_Z
    local ax = Cs2Arena.VCIA_ANCHOR.x
    local ay = Cs2Arena.VCIA_ANCHOR.y

    local cur = arena:get_anchor()
    local already_there = arena:is_deployed()
        and math.abs(cur.x - ax) < 1.0
        and math.abs(cur.y - ay) < 1.0
        and math.abs(cur.z - target_z) < 0.5
    if not already_there then
        local ok_d, msg = arena:deploy(ax, ay, target_z, 0.0)
        vise.log("[cs2_dust2] deploy_vcia: " .. tostring(ok_d) .. " " .. tostring(msg))
    end

    local ok_w, wmsg = arena:warp_to_landmark(ped, 1)
    vise.log("[cs2_dust2] warp T-Spawn (Fly-Roam OFF): " .. tostring(ok_w) .. " " .. tostring(wmsg))
    floor_clamp_enabled = true
    unfreeze_entity_safe(ped)
    combat:equip_weapon_hash(ped, AK47_HASH, 150)
end

local function execute_deploy_here(ped: string)
    if deploy_debounce > 0.0 then
        return
    end
    deploy_debounce = DEPLOY_DEBOUNCE_SEC
    local ok_t, px, py, pz, heading = get_entity_transform(ped)
    if not ok_t then
        vise.log("[cs2_dust2] failed to read player coords for deploy_here")
        return
    end
    clear_wanted_safe(ped)
    set_fly_roam(false, ped)
    local ok_d, msg = arena:deploy(px, py, pz, heading)
    vise.log("[cs2_dust2] deploy_here (Fly-Roam OFF): " .. tostring(ok_d) .. " " .. tostring(msg))
    floor_clamp_enabled = true
    unfreeze_entity_safe(ped)
end
```

And in the `spawn_bike` action handler & `update_roam_physics`:

```luau
-- Inside pending_action == "spawn_bike":
            elseif act == "spawn_bike" then
                set_fly_roam(false, ped)
                local ok_b, msg = arena:cycle_and_spawn_bike(ped)
                vise.log("[cs2_dust2] spawn_bike (Fly-Roam forced OFF): " .. tostring(ok_b) .. " " .. tostring(msg))
```

```luau
-- Top of update_roam_physics(ped: string, dt: number):
local function update_roam_physics(ped: string, dt: number)
    local ent, in_veh = get_active_entity(ped)

    -- Hard invariant: sitting on a bike/vehicle ALWAYS forces Fly-Roam OFF & unfreezes both
    if in_veh and fly_roam_enabled then
        set_fly_roam(false, ped)
    end
    -- ... rest of update_roam_physics
```

---

## 2. Visible, Fightable Bots (Eliminating Invisible Underground Shooters)

### Root Causes Verified in `npc_director.luau` & `cs2_combat.luau`
1. **`snap_ground = true` Dropped All 5 Bots 30 m Below the Sky-Map:**
   - `cs2_combat.luau:397` passed `snap_ground = true` into `director:spawn_async(...)`.
   - In `npc_director.luau:487-490`, `snap_ground ~= false` calls `WorldNav.resolve_ground_z(...)` (which misses the non-colliding custom `.zdr` and hits sea level `z ≈ 0.0`, 30 m below `z = 30.0`).
   - Then `npc_director.luau:300-302` calls `ENTITY::PLACE_ENTITY_ON_GROUND_PROPERLY(ped, false)` — snapping the SWAT peds straight down to the ocean floor where they shot upward invisibly!
2. **CT-Spawn Was 73 m Away Behind Obstacles When Deployed:**
   - Even on solid ground, `arena:get_spawn_points().ct_spawns` placed bots at Dust 2 CT-Spawn (~73 m from T-Spawn). If the player is standing at T-Spawn or Mid, spawning bots **16–28 m ahead in clear sightlines** (or snapping Dust 2 Mid/CT landmarks to verified ground Z within `±4.0 m` of the player's Z plane) makes every fight immediate and readable.
3. **No Post-Spawn Z Verification or Visibility Guarantee in `cs2_combat.luau`:**
   - `_arm_and_task_bot` never verified `GET_ENTITY_COORDS` after spawn, never enforced `SET_ENTITY_VISIBLE` / `SET_ENTITY_ALPHA`, and never logged actual `(x, y, z)` and distance/dZ to the player.

### Verified 1.0.2.1 Natives Used
All signatures verified from `npc_director.luau`, `world_nav.luau`, and `CONTRACT.md`:
- `MISC::GET_GROUND_Z_AND_NORMAL_FOR_3D_COORD` : `"v3,buf,buf->b"` (`out_z = buffer.create(4)`, `out_norm = buffer.create(16)`, read `buffer.readf32(out_z, 0)`)
- `STREAMING::REQUEST_COLLISION_AT_COORD` : `"v3->"`
- `ENTITY::GET_ENTITY_COORDS` : `"h,b->v3"`
- `ENTITY::SET_ENTITY_COORDS_NO_OFFSET` : `"h,v3,b,b,b,f32->"`
- `ENTITY::SET_ENTITY_HEADING` : `"h,f32->"` (radians!)
- `ENTITY::FREEZE_ENTITY_POSITION` : `"h,b->"`
- `ENTITY::SET_ENTITY_VISIBLE` : `"h,b->"`
- `ENTITY::SET_ENTITY_ALPHA` : `"h,i32,b->"`
- `VISE::_GIVE_ITEM_TO_PED` : `"h,u32,i32->i32"`
- `WEAPON::SET_CURRENT_PED_WEAPON` : `"h,u32,b,i32,b,b,i32->"`
- `TASK::TASK_COMBAT_PED` : `"h,h,u32,i32,i32,i32->"`

### Exact Luau Patch — `scripts/lib/cs2_combat.luau`

#### A. Ground-Z Resolver Clamped to Player Z Plane (`±4.0 m`)

Add near the native helpers in `cs2_combat.luau`:

```luau
local MAX_BOT_DZ_FROM_PLAYER = 4.0

local function probe_ground_z_near(x: number, y: number, ref_z: number): (boolean, number)
    if not native_available() then
        return false, ref_z
    end
    native_call("STREAMING::REQUEST_COLLISION_AT_COORD", "v3->", x, y, ref_z)
    local out_z = buffer.create(4)
    local out_norm = buffer.create(16)
    -- Probe just above player/landmark Z so we never hit a roof or deep ocean floor
    local offsets = { 2.0, 6.0, 12.0 }
    for _, off in ipairs(offsets) do
        local ok, hit = native_call(
            "MISC::GET_GROUND_Z_AND_NORMAL_FOR_3D_COORD",
            "v3,buf,buf->b",
            x,
            y,
            ref_z + off,
            out_z,
            out_norm
        )
        if ok and hit == true then
            local gz = buffer.readf32(out_z, 0)
            if type(gz) == "number" and gz == gz and math.abs(gz - ref_z) <= MAX_BOT_DZ_FROM_PLAYER then
                return true, gz + 0.15
            end
        end
    end
    -- No solid ground within +/-4m (e.g., elevated mesh or bridge): stay on player's exact Z plane
    return false, ref_z + 0.15
end

local function get_entity_heading(h: any): number
    if not handle_valid(h) then
        return 0.0
    end
    local ok, rad = native_call("ENTITY::GET_ENTITY_HEADING", "h->f32", h)
    if ok and type(rad) == "number" and rad == rad then
        return rad
    end
    return 0.0
end

local function heading_towards(ax: number, ay: number, bx: number, by: number): number
    -- GTA VI radian heading convention (0 = +Y North, pi/2 = -X West)
    return math.atan2(-(bx - ax), by - ay) % (math.pi * 2.0)
end
```

#### B. Sightline 16–28 m Spawn Builder + Ground-Z Sanitization in `start_round`

Add `_build_sightline_spawns` and sanitize incoming `ct_spawns`:

```luau
function Cs2Combat:_build_sightline_spawns(player_ped: string, count: number): { any }
    local px, py, pz = get_entity_coords(player_ped)
    if px == nil or py == nil or pz == nil then
        return {}
    end
    local h_rad = get_entity_heading(player_ped)
    local fwd_x = -math.sin(h_rad)
    local fwd_y = math.cos(h_rad)
    local right_x = math.cos(h_rad)
    local right_y = math.sin(h_rad)

    -- 5 clear-sightline tactical slots 16m-28m ahead of player
    local slots = {
        { fwd = 17.0, side = -6.5 },
        { fwd = 21.0, side = -3.0 },
        { fwd = 26.0, side = 0.0 },
        { fwd = 21.0, side = 3.0 },
        { fwd = 17.0, side = 6.5 },
        { fwd = 24.0, side = -8.0 },
        { fwd = 24.0, side = 8.0 },
    }
    local list = {}
    local n = math.min(math.max(1, count), #slots)
    for i = 1, n do
        local s = slots[i]
        local sx = px + fwd_x * s.fwd + right_x * s.side
        local sy = py + fwd_y * s.fwd + right_y * s.side
        local ground_hit, sz = probe_ground_z_near(sx, sy, pz)
        table.insert(list, {
            x = sx,
            y = sy,
            z = sz,
            heading = heading_towards(sx, sy, px, py),
            ground_hit = ground_hit,
        })
    end
    return list
end
```

In `Cs2Combat:start_round(ped, ct_spawns, opts?)`:
- If `ct_spawns` is empty, `opts.prefer_sightline == true`, OR the nearest landmark spawn is `> 45m` away horizontally OR `math.abs(sz - pz) > 4.0`, automatically switch to `_build_sightline_spawns(player_ped, 5)`.
- Otherwise, sanitize every Dust 2 Mid/CT landmark spawn with `probe_ground_z_near(sx, sy, pz)` and face each bot toward the player.

```luau
    local px, py, pz = get_entity_coords(player_ped)
    local use_sightline = (type(opts) == "table" and opts.prefer_sightline == true)
        or (type(ct_spawns) ~= "table" or #ct_spawns == 0)

    if not use_sightline and px ~= nil and py ~= nil and pz ~= nil then
        local min_d2 = math.huge
        for _, sp in ipairs(ct_spawns) do
            local sx, sy, sz = unpack_spawn(sp)
            if sx ~= nil and sy ~= nil and sz ~= nil then
                local d2 = (sx - px) * (sx - px) + (sy - py) * (sy - py)
                if d2 < min_d2 then
                    min_d2 = d2
                end
            end
        end
        if min_d2 > (45.0 * 45.0) then
            use_sightline = true
            self:_emit(string.format("Landmark CT spawns %.1fm away (>45m); using 16-28m clear-sightline spawns", math.sqrt(min_d2)))
        end
    end

    local resolved_spawns = {}
    if use_sightline then
        resolved_spawns = self:_build_sightline_spawns(player_ped, math.min(5, self.max_bots))
    else
        for _, sp in ipairs(ct_spawns) do
            local sx, sy, sz = unpack_spawn(sp)
            if sx ~= nil and sy ~= nil and sz ~= nil then
                local ref_z = if pz ~= nil then pz else sz
                local hit, safe_z = probe_ground_z_near(sx, sy, ref_z)
                local h_face = if px ~= nil and py ~= nil then heading_towards(sx, sy, px, py) else 0.0
                table.insert(resolved_spawns, {
                    x = sx,
                    y = sy,
                    z = safe_z,
                    heading = h_face,
                    ground_hit = hit,
                })
            end
        end
    end
```

#### C. CRITICAL: Pass `snap_ground = false` to `npc_director:spawn_async` & Enforce Visibility + Same-Z Verification

In `Cs2Combat:_spawn_bot(index, spawn_entry)`:
```luau
    if director ~= nil and type(director.spawn_async) == "function" then
        local ok_call = pcall(function()
            return director:spawn_async({
                model = model_name,
                x = x,
                y = y,
                z = z,
                heading = heading,
                snap_ground = false, -- CRITICAL: we already resolved safe Z; never drop to sea floor!
                visible = true,
                mission_entity = true,
                block_non_temp_events = false,
                search_radius = 12.0,
                behavior = "none", -- _arm_and_task_bot equips rifle first, then starts combat
                tag = "cs2_ct",
            }, function(h: string?, err: string?)
                if h ~= nil and handle_valid(h) then
                    bot.pending_handle = h
                else
                    bot.spawn_failed = true
                    self:_emit(string.format("%s npc_director failed (%s): %s", callsign, model_name, tostring(err)))
                end
            end)
        end)
        if ok_call then
            launched_via_director = true
        end
    end
```

In `Cs2Combat:_arm_and_task_bot(bot, player_ped)`:
```luau
function Cs2Combat:_arm_and_task_bot(bot: any, player_ped: string?)
    local h = bot.handle
    if not handle_valid(h) or not entity_exists(h) then
        return
    end

    -- 1. Guarantee visible, opaque, unfrozen ped
    native_call("ENTITY::SET_ENTITY_VISIBLE", "h,b->", h, true)
    native_call("ENTITY::SET_ENTITY_ALPHA", "h,i32,b->", h, 255, false)
    native_call("ENTITY::FREEZE_ENTITY_POSITION", "h,b->", h, false)

    -- 2. Verify actual Z against intended Z (and player Z); snap back if engine dropped ped
    local bx, by, bz = get_entity_coords(h)
    local px, py, pz = get_entity_coords(player_ped)
    local target_z = bot.z
    if pz ~= nil and math.abs(target_z - pz) > MAX_BOT_DZ_FROM_PLAYER then
        target_z = pz + 0.2
    end
    if bz == nil or math.abs(bz - target_z) > 2.5 then
        native_call(
            "ENTITY::SET_ENTITY_COORDS_NO_OFFSET",
            "h,v3,b,b,b,f32->",
            h,
            bot.x,
            bot.y,
            target_z,
            false,
            false,
            false,
            0.0
        )
        bx, by, bz = get_entity_coords(h)
    end

    if px ~= nil and py ~= nil and bx ~= nil and by ~= nil then
        native_call("ENTITY::SET_ENTITY_HEADING", "h,f32->", h, heading_towards(bx, by, px, py))
    end

    -- 3. Equip visible rifle in hand BEFORE assigning combat task
    local bot_hash = bot.weapon_hash or BOT_WEAPON_M4
    native_call("VISE::_GIVE_ITEM_TO_PED", "h,u32,i32->i32", h, bot_hash, 240)
    native_call("WEAPON::SET_CURRENT_PED_WEAPON", "h,u32,b,i32,b,b,i32->", h, bot_hash, true, 0, false, false, 0)

    if handle_valid(player_ped) then
        native_call("TASK::TASK_COMBAT_PED", "h,h,u32,i32,i32,i32->", h, player_ped, 0, 16, 0, 0)
    end
    bot.retask_timer = BOT_RETASK_INTERVAL

    -- 4. Log exact coordinates & distance to player for vise.log verification
    local d2 = -1.0
    local dz = 0.0
    if bx ~= nil and by ~= nil and bz ~= nil and px ~= nil and py ~= nil and pz ~= nil then
        d2 = math.sqrt((bx - px) * (bx - px) + (by - py) * (by - py))
        dz = bz - pz
    end
    self:_emit(string.format(
        "%s READY model=%s pos=(%.1f,%.1f,%.1f) dist2d=%.1fm dz=%+.1fm weapon=0x%08X",
        bot.name,
        bot.model_name,
        bx or bot.x,
        by or bot.y,
        bz or target_z,
        d2,
        dz,
        bot_hash
    ))
end
```

And inside the 6.7 Hz alive-bot poll loop in `Cs2Combat:tick`, add a lightweight Z-floor guard so if a bot ever falls > 5 m below player Z (e.g., on an elevated floor), it snaps back onto the player's plane instead of turning into an invisible underground shooter:
```luau
                -- Guard against bots falling under custom mesh / floor
                local bx, by, bz = get_entity_coords(bot.handle)
                if bx ~= nil and by ~= nil and bz ~= nil and player_ped ~= nil then
                    local _, _, pz = get_entity_coords(player_ped)
                    if pz ~= nil and (pz - bz) > 5.0 then
                        native_call(
                            "ENTITY::SET_ENTITY_COORDS_NO_OFFSET",
                            "h,v3,b,b,b,f32->",
                            bot.handle,
                            bx,
                            by,
                            pz + 0.25,
                            false,
                            false,
                            false,
                            0.0
                        )
                    end
                end
```

---

## 3. Complete PS5 DualSense Controller Scheme (Zero Keyboard Needed)

### Critical Technical Discovery (Why `pad_is_down("L1")` Alone Breaks on USB/BT DualSense)
From `vise.log` + `scripts/lib/ui_kit_game.luau`:
1. VODKA loads `SDL3.dll` directly for **PS5 DualSense (USB/BT)**, feeding it into the game's `GameInput` rather than XInput. Therefore `vise.input.pad_is_down` (XInput) may NOT see native DualSense presses!
2. Furthermore, VISE XInput uses Xbox button names (`"LB"`, `"RB"`, `"A"`, `"B"`, `"X"`, `"Y"`, `"DPAD_UP"`, etc.), NOT `"L1"`.
3. **Solution:** Read **BOTH** the game's verified 1.0.2.1 control hashes via `PAD::IS_CONTROL_PRESSED` (`"i32,u32->b"`, from `ui_kit_game.luau` — works on **PS5 DualSense USB/BT**, DualShock 4, Switch Pro, and Xbox) **AND** `vise.input.pad_is_down` (XInput fallback), with Luau edge-detection (`just_pressed`) and game-control blocking while the Buy Menu is open!

### Full Zero-Collision DualSense Layout
*(Kerosene keeps `R1 + D-Pad Left` untouched!)*

| PS5 DualSense Combo | XInput Name | Action | Behavior |
| :--- | :--- | :--- | :--- |
| **`L1 + D-Pad Up`** | `LB + DPAD_UP` | **Deploy / Warp Dust 2** | Solid ground, **Fly-Roam OFF**, equips AK-47 |
| **`L1 + D-Pad Right`** | `LB + DPAD_RIGHT` | **Next Dust 2 Spot** | Cycles T-Spawn -> Mid -> Long A -> Site A -> CT -> Site B |
| **`L1 + D-Pad Left`** | `LB + DPAD_LEFT` | **Spawn / Cycle Bike** | Forces **Fly-Roam OFF**, unfreezes ped & bike, seats Jason |
| **`L1 + D-Pad Down`** | `LB + DPAD_DOWN` | **Start / Next CT Wave** | Spawns 5 visible SWAT CTs 16–28 m ahead on ground Z |
| **`R1 + D-Pad Up`** | `RB + DPAD_UP` | **Toggle Focus Slow-Mo** | `0.30x` timescale + purple vignette / meter |
| **`R1 + D-Pad Right`** | `RB + DPAD_RIGHT` | **Toggle CS2 Buy Menu** | Opens/closes controller-navigable Buy Menu |
| **`R1 + D-Pad Down`** | `RB + DPAD_DOWN` | **Full Cleanup** | Deletes arena, bikes, bots; restores `1.0x` timescale & unfreezes |
| **`L1 + Triangle`** | `LB + Y` | **Toggle Fly-Roam** | Opt-in only; blocked/disabled on bikes |
| **`L1 + Square`** | `LB + X` | **Clear Bikes** | Deletes spawned bikes only |
| **`R1 + D-Pad Left`** | *(RESERVED)* | **Kerosene Menu** | **NEVER BOUND BY CS2 MOD** |

**Inside CS2 Buy Menu (PS5 Controller Navigation):**
- **`D-Pad Up` / `D-Pad Down`**: Move weapon selector (`1`..`9`, wraps, repeats smoothly if held).
- **`Cross` (`A`)**: Buy or equip the highlighted slot (`1`..`9`).
- **`Circle` (`B`)** or **`R1 + D-Pad Right`**: Close Buy Menu.
- While open (+ `0.25s` release grace after closing), block gameplay controls via `PAD::DISABLE_CONTROL_ACTION` so navigating/buying never opens the phone, jumps, punches, or fires.

### Exact Luau Patch — Dual-Backend Pad Reader & Controller Buy Menu (`scripts/cs2_dust2.luau`)

```luau
-- Verified GTA VI 1.0.2.1 control action hashes (from scripts/lib/ui_kit_game.luau)
-- Works on native USB/BT PS5 DualSense (via VODKA SDL3->GameInput) AND Xbox/XInput!
local PAD_GAME_HASHES: { [string]: { number } } = {
    L1 = { 0xCBD5B26E, 0xE624C062, 0xE885EF16, 0xAC4BD4F1 },
    R1 = { 0x110AD1D2, 0x91E9231C, 0x17BEC168, 0xDE794E3E },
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

-- Gameplay controls disabled ONLY while Buy Menu is open (from ui_kit_game.luau)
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
local pad_cur: { [string]: boolean } = {}
local pad_prev: { [string]: boolean } = {}
local pad_buy_slot = 4 -- default cursor on AK-47 (slot 4)
local pad_nav_repeat_timer = 0.0
local buy_menu_close_grace = 0.0

local function poll_pad_state()
    local has_native = vise.native.available()
    local has_xinput = type(vise.input.pad_is_down) == "function"
    for _, btn in ipairs(PAD_BUTTON_LIST) do
        pad_prev[btn] = pad_cur[btn] == true
        local down = false
        -- 1. Native game control read (DualSense USB/BT + DualShock + Xbox)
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
        -- 2. VISE XInput fallback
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
```

And inside `vise.on_tick(function(dt)`):

```luau
    poll_pad_state()

    if buy_menu_close_grace > 0.0 then
        buy_menu_close_grace = math.max(0.0, buy_menu_close_grace - safe_dt)
        block_gameplay_for_buy_menu()
    end

    -- 1. Controller Buy Menu Navigation (takes priority while open)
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
    else
        -- 2. PS5 DualSense Gameplay Combos (zero collision with Kerosene R1 + D-Pad Left!)
        if pad_down("L1") and not pad_down("R1") then
            if pad_pressed("DPAD_UP") then
                pending_action = "deploy_vcia"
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
            -- NOTE: R1 + DPAD_LEFT is intentionally unbound (reserved for Kerosene!)
        end
    end
```

### Exact Luau Patch — `scripts/lib/cs2_hud.luau` (Controller Buy Cursor & DualSense Ribbon)

1. Pass `selected_buy_slot = pad_buy_slot` from `vise.ui.on_hud` in `cs2_dust2.luau`:
```luau
    Cs2Hud.render(combat:get_hud_state(), arena:get_state(), {
        roam_mode = fly_roam_enabled,
        floor_clamp = floor_clamp_enabled,
        selected_buy_slot = pad_buy_slot,
    })
```

2. Update `KEYBIND_TEXT` and Buy Menu cursor highlight in `cs2_hud.luau`:
```luau
local KEYBIND_TEXT = "PS5 L1:[Up]Dust2 [R]Spot [L]Bike [Dn]Wave | R1:[Up]Focus [R]Buy [Dn]Clear"
```
Inside the Buy Menu slot loop (`for idx = 1, 9 do`):
```luau
                local selected_slot = if type(cfg.selected_buy_slot) == "number" then math.floor(cfg.selected_buy_slot) else 0
                local is_selected = (slot_num == selected_slot)
                -- ... after drawing row background:
                if is_selected then
                    rect(rx, ry, rw, row_h, 0.24, 0.19, 0.08, 0.42)
                    rect_outline(rx, ry, rw, row_h, 2, 1.0, 0.80, 0.24, 0.98)
                    text(rx + 2, ry + 8, ">", 1.0, 0.86, 0.28, 1.0)
                else
                    rect_outline(rx, ry, rw, row_h, 1, 0.28, 0.34, 0.42, 0.55)
                end
```
And update the Buy Menu footer:
```luau
        local footer = "PS5: [D-Pad] Move [Cross] Buy [Circle] Close  |  KB: [1-9] Buy [B/ESC]"
```

---

## 4. Verification Checklist for Lead Integration
1. **Bike Unfreeze Test:** Warp to Dust 2 (`L1 + D-Pad Up`) -> walk with Left Stick immediately (confirm `Fly-Roam OFF` in `vise.log`) -> press `L1 + D-Pad Left` -> confirm `Bike ready & unfrozen` in `vise.log` and accelerate immediately with `R2`.
2. **Visible Bot Test:** Press `L1 + D-Pad Down` -> verify `vise.log` prints 5 lines matching `CT-1 Alpha READY model=... pos=(...) dist2d=16..28m dz=-0.5..+0.5m` and all 5 SWAT peds are visible on-screen holding rifles at player elevation.
3. **Full DualSense Test (Zero Keyboard):**
   - `R1 + D-Pad Up` toggles `FOCUS 0.3x` purple border & slow-mo.
   - `R1 + D-Pad Right` opens Buy Menu -> `D-Pad Up/Down` moves amber `>` highlight -> `Cross` buys weapon -> `Circle` closes without jumping/punching.
   - `R1 + D-Pad Left` still opens Kerosene cleanly.
   - `R1 + D-Pad Down` executes full cleanup and restores `1.0x` timescale.
