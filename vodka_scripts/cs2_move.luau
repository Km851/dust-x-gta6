--!strict
-- CS2-style movement for the player, as a script of its own: saving this file
-- (or lib/cs2_movement.luau) reloads only this script, never cs2_dust2 and its map.
--   R1 + Square / Z : on / off        (VISE menu closed)
-- With debug on it logs, every 2 s while moving: GTA's own speed when off,
-- commanded vs measured speed when on.
local Cs2Movement = require("cs2_movement")

local PAD = {
    R1 = { 0x110AD1D2, 0x91E9231C, 0x17BEC168 },
    SQUARE = { 0xFBD7B3E6, 0xA4DB0458, 0x6DB8C62F },
}
local XIN = { R1 = { "RB", "R1" }, SQUARE = { "X", "SQUARE" } }

local movement = Cs2Movement.new({
    log = function(msg: string)
        vise.log("[cs2_move] " .. msg)
    end,
    native_stick = { x = 0x4D8FB4C1, y = 0xFDA83190, invert_y = true }, -- DualSense is read by the game
    read_weapon_native = true, -- WEAPON::GET_SELECTED_PED_WEAPON (logged when it changes)
    anim_rate_match = true, -- GTA's run animation sped up / slowed to the CS2 speed, so it fights less
    debug = true,
})

local cur: { [string]: boolean } = {}
local prev: { [string]: boolean } = {}
local function poll(btn: string)
    prev[btn] = cur[btn] == true
    local down = false
    for _, h in ipairs(PAD[btn]) do
        local ok, p = pcall(vise.native.call, "PAD::IS_CONTROL_PRESSED", "i32,u32->b", 0, h)
        if ok and p == true then
            down = true
            break
        end
    end
    if not down and type(vise.input.pad_is_down) == "function" then
        for _, n in ipairs(XIN[btn]) do
            local ok, p = pcall(vise.input.pad_is_down, n)
            if ok and p == true then
                down = true
                break
            end
        end
    end
    cur[btn] = down
end

local function player_ped(): string?
    local ok, ped = pcall(vise.native.call, "PLAYER::PLAYER_PED_ID", "->h")
    if ok and vise.native.handle_valid(ped) then
        return ped
    end
    return nil
end

-- GTA's own speed while CS2 movement is off (the baseline to compare against)
local base_t, base_sum, base_n = 0.0, 0.0, 0
local function baseline(dt: number, ped: string)
    local ok, vx, vy = pcall(vise.native.call, "ENTITY::GET_ENTITY_VELOCITY", "h,i32->v3", ped, -1)
    if ok and type(vx) == "number" and type(vy) == "number" then
        local s = math.sqrt(vx * vx + vy * vy)
        if s > 0.3 then
            base_sum += s
            base_n += 1
        end
    end
    base_t += dt
    if base_t >= 2.0 then
        if base_n > 20 then
            vise.log(string.format("[cs2_move] GTA alone: avg %.0f u/s (%.1f m/s) over %d ticks", base_sum / base_n / 0.0254, base_sum / base_n, base_n))
        end
        base_t, base_sum, base_n = 0.0, 0.0, 0
    end
end

local pending_toggle = false
local menu_seen = -100
local tick_n = 0

vise.on_unload(function(_reason: string)
    movement:cleanup(player_ped())
end)

vise.on_tick(function(dt: number)
    if not vise.native.available() then
        return
    end
    local step = if type(dt) == "number" and dt > 0.0 then math.min(dt, 0.1) else 1.0 / 60.0
    poll("R1")
    poll("SQUARE")
    tick_n += 1
    local menu_open = tick_n - menu_seen <= 3 -- the VISE menu is drawing: its buttons are its own
    if not menu_open and ((cur.R1 and cur.SQUARE and not prev.SQUARE) or vise.input.just_pressed("Z")) then
        pending_toggle = true
    end
    local ped = player_ped()
    if pending_toggle then
        pending_toggle = false
        local on = movement:toggle(ped)
        vise.log("[cs2_move] CS2 movement: " .. (if on then "ON" else "OFF"))
    end
    if ped == nil then
        return
    end
    if not movement.enabled and movement.debug then
        baseline(step, ped)
    end
    movement:tick(step, ped, nil)
end)

vise.ui.on_menu(function()
    menu_seen = tick_n
    vise.ui.window("CS2 movement", function()
        local ms = movement:get_state()
        local on, changed = vise.ui.checkbox("CS2 movement (R1+Sq / Z)", ms.enabled)
        if changed and on ~= ms.enabled then
            pending_toggle = true
        end
        vise.ui.text(string.format("%s | %s | %.0f / %.0f u/s", ms.mode, ms.weapon, ms.speed_ups, ms.max_ups))
        -- live tuning while testing (no reload needed)
        local b, bc = vise.ui.slider_float("GTA gait (1 walk, 2 run, 3 sprint)", movement.run_blend, 1.0, 3.0)
        if bc and type(b) == "number" then
            movement.run_blend = b
        end
        vise.ui.text(string.format("anim rate %.2f", movement.rate_fb))
    end)
end)
