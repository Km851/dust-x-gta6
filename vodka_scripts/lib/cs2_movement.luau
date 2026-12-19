-- scripts/lib/cs2_movement.luau  (STAGED COPY - not live; see WIRING.md)
-- CS2-style on-foot movement for the de_dust2 map (Lucia / Jason, GTA guns).
-- Target: VISE v0.7.1 / Luau / GTA VI 1.0.2.1.
--
-- What it does, each tick, while enabled AND the map is deployed AND the player is on foot
-- inside the map:
--   * reads WASD / left stick, turns it into a wish direction relative to the gameplay camera,
--   * runs Source / CS2 ground friction + acceleration (or air acceleration with the 30 u/s
--     wish cap, so air-strafing works) on its own horizontal velocity,
--   * writes it with ENTITY::SET_ENTITY_VELOCITY, keeping the game's vertical velocity except
--     during a CS2 jump (301.99 u/s up, 800 u/s^2 gravity, simulated here).
-- Max speed comes from the current weapon (knife 250, pistols 240, AK 215, M4 225, AWP 200 /
-- 100 scoped, ...), shift = walk (52 %), crouch = 34 %. No stamina, no sprint.
--
-- It steps aside (does not touch the ped) when: disabled, map not deployed, outside the map,
-- in / entering a vehicle, dead, ragdolled, fly-roam on, map building, stick read only by the
-- game (DualSense without vise.input axes), standing idle (so GTA interactions, door walks and
-- melee lunges keep working), or right after an outside push (explosion / hit).
--
-- OFF by default. No native is called at top level; every call is pcall-guarded.

local Cs2Movement = {}
Cs2Movement.__index = Cs2Movement

-- =========================================================================
-- CS2 constants (Source units; 1 unit = 0.0254 m)
-- =========================================================================
local U2M = 0.0254
Cs2Movement.U2M = U2M

local SV_ACCELERATE = 5.5 -- sv_accelerate
local SV_FRICTION = 5.2 -- sv_friction
local SV_STOPSPEED = 80.0 * U2M -- sv_stopspeed (2.032 m/s)
local SV_AIRACCELERATE = 12.0 -- sv_airaccelerate
local SV_AIR_MAX_WISHSPEED = 30.0 * U2M -- sv_air_max_wishspeed (0.762 m/s)
local SV_GRAVITY = 800.0 * U2M -- sv_gravity (20.32 m/s^2)
local JUMP_IMPULSE = 301.993377 * U2M -- CS2 jump (7.67 m/s up -> ~57 u / 1.45 m apex)
local WALK_FRACTION = 0.52 -- shift-walk
local DUCK_FRACTION = 0.34 -- crouch
local GTA_GRAVITY = 9.81 -- what the game already applies between our ticks
local DEFAULT_SPEED_UPS = 230.0 -- unknown weapon
local UNARMED_SPEED_UPS = 250.0

local MIN_DT = 0.001
local MAX_DT = 1.0 / 20.0 -- clamp: never integrate a big hitch in one step

-- Verified GTA VI 1.0.2.1 control-action hashes (same lists as cs2_dust2.luau / ui_kit_game.luau)
local CTRL_JUMP = 0xD9D0E1C0
local CTRL_SPRINT = 0x8FFC75D6
local CTRL_DUCK = 0xDB096B85
local CTRL_AIM = 0xF84FA74F
local CTRL_ATTACK = 0x07CE1E61
local CTRL_MELEE = 0xB2F377E8
local CTRL_COVER = 0xDE794E3E
local CTRL_DIVE = 0x06052D11
local CTRL_ENTER_VEH = 0xCEFD9220
local CTRL_CONTEXT = 0xB73BCA77
local CTRL_INTERACT = { 0xF6BB7378, 0x424BD2D2 }
local CTRL_MOVE = { 0x4D8FB4C1, 0xFDA83190 } -- the game's two move axes (which is X/Y not known)

-- CS2 max speed (units/s) per GTA weapon hash used by cs2_combat.luau. `scoped` = speed while
-- aiming (CS2 scope) for scoped weapons.
local KNIFE_HASH = 0x4969611C
local AWP_HASH = 0xF6F083A9
Cs2Movement.WEAPON_SPEED = {
    [0] = { ups = UNARMED_SPEED_UPS, name = "Unarmed" },
    [0x4969611C] = { ups = 250.0, name = "Knife" },
    [0x29EB8AE0] = { ups = 230.0, name = "Deagle" }, -- CS2 Desert Eagle is 230 (other pistols 240)
    [0x78F78BAD] = { ups = 230.0, name = "P90" }, -- CS2 P90 230 (MP9 / MAC-10 240)
    [0x8A47693C] = { ups = 215.0, name = "XM1014" }, -- Combat Shotgun ~ XM1014
    [0x5DD5E66D] = { ups = 215.0, name = "AK-47" },
    [0x298D4E30] = { ups = 225.0, name = "M4A4" },
    [0xF6F083A9] = { ups = 200.0, scoped = 100.0, name = "AWP" },
    [0xC24E18BF] = { ups = 245.0, name = "HE" },
    [0x82ACE2D4] = { ups = 245.0, name = "Flash" },
    [0x517AB3F0] = { ups = 245.0, name = "Molotov" },
    [0x25EAE03C] = { ups = 250.0, name = "C4" },
}
-- Category fallbacks for weapons added later (match on cs2_combat item.category).
Cs2Movement.CATEGORY_SPEED = {
    Pistol = 240.0,
    SMG = 240.0,
    Heavy = 220.0,
    Rifle = 220.0,
    Sniper = 200.0,
    Utility = 245.0,
    Gear = 250.0,
}

-- =========================================================================
-- Safe native helpers (ZERO top-level invocations)
-- =========================================================================
local function native_available(): boolean
    if type(vise) ~= "table" or type(vise.native) ~= "table" or type(vise.native.available) ~= "function" then
        return false
    end
    local ok, avail = pcall(vise.native.available)
    return ok and avail == true
end

local function ncall(name: string, sig: string, ...): (boolean, any, any, any)
    return pcall(vise.native.call, name, sig, ...)
end

local function handle_valid(h: any): boolean
    if type(h) ~= "string" then
        return false
    end
    local ok, valid = pcall(vise.native.handle_valid, h)
    return ok and valid == true
end

local function nbool(name: string, sig: string, ...): boolean
    local ok, r = ncall(name, sig, ...)
    return ok and r == true
end

local function control_down(hash: number): boolean
    return nbool("PAD::IS_CONTROL_PRESSED", "i32,u32->b", 0, hash)
end

local function key_down(name: string): boolean
    if type(vise.input) ~= "table" or type(vise.input.is_down) ~= "function" then
        return false
    end
    local ok, r = pcall(vise.input.is_down, name)
    return ok and r == true
end

local function pad_axis(name: string): number
    if type(vise.input) ~= "table" or type(vise.input.pad_axis) ~= "function" then
        return 0.0
    end
    local ok, v = pcall(vise.input.pad_axis, name)
    if ok and type(v) == "number" and v == v then
        return math.clamp(v, -1.0, 1.0)
    end
    return 0.0
end

local function finite(x: any): boolean
    return type(x) == "number" and x == x and x > -1e6 and x < 1e6
end

-- =========================================================================
-- Constructor
-- =========================================================================
-- opts:
--   log            (msg) -> ()          optional logger
--   arena          Cs2Arena instance    optional; gates on is_deployed() + is_inside_map()
--   combat         Cs2Combat instance   optional; current weapon from combat.active_weapon_hash
--   enabled        boolean              default false
--   require_in_map boolean              default true (only inside the de_dust2 footprint)
--   jump_mode      "native"|"scripted"  default "native" (GTA jump animation, CS2 jump arc)
--   crouch_mode    "toggle"|"hold"      default "toggle" (mirrors the game's crouch toggle)
--   cs_gravity     boolean              default true (800 u/s^2 for short falls, not only jumps)
--   block_sprint   boolean              default true (CS2 has no sprint)
--   block_cover    boolean              default true (no cover / dive in CS2)
--   anim_rate_match boolean             default false (scale GTA run anim to CS2 speed)
--   gta_run_speed  number (m/s)         reference GTA run speed for anim_rate_match, default 5.5
--   read_weapon_native boolean          default false: WEAPON::GET_SELECTED_PED_WEAPON (UNVERIFIED sig)
--   use_unverified_state boolean        default true: IS_PED_RAGDOLL / CLIMBING / VAULTING / SWIMMING
--   native_stick   { x: number, y: number, invert_y: boolean }?   UNVERIFIED PAD::GET_CONTROL_NORMAL probe
--   debug          boolean              default false: log measured vs commanded speed every 2 s
function Cs2Movement.new(opts: any?)
    local cfg = if type(opts) == "table" then opts else {}
    local self = setmetatable({
        enabled = cfg.enabled == true,
        _log = if type(cfg.log) == "function" then cfg.log else nil,
        _arena = cfg.arena,
        _combat = cfg.combat,
        require_in_map = cfg.require_in_map ~= false,
        jump_mode = if cfg.jump_mode == "scripted" then "scripted" else "native",
        crouch_mode = if cfg.crouch_mode == "hold" then "hold" else "toggle",
        cs_gravity = cfg.cs_gravity ~= false,
        block_sprint = cfg.block_sprint ~= false,
        block_cover = cfg.block_cover ~= false,
        anim_rate_match = cfg.anim_rate_match == true,
        gta_run_speed = if type(cfg.gta_run_speed) == "number" and cfg.gta_run_speed > 0.5 then cfg.gta_run_speed else 5.5,
        read_weapon_native = cfg.read_weapon_native == true,
        use_unverified_state = cfg.use_unverified_state ~= false,
        native_stick = if type(cfg.native_stick) == "table" then cfg.native_stick else nil,
        debug = cfg.debug == true,
        ground_mode = if cfg.ground_mode == "velocity" then "velocity" else "rate",
        run_blend = 2.0,
        blend_applied = false,
        rate_fb = 1.0,

        -- runtime
        active = false,
        mode = "off",
        vx = 0.0, -- simulated horizontal velocity (m/s, world)
        vy = 0.0,
        cmd_vx = 0.0, -- what we wrote last tick
        cmd_vy = 0.0,
        cmd_vz = 0.0,
        wrote_last = false,
        grounded = true,
        air_time = 0.0,
        jump_active = false,
        jump_time = 0.0,
        jump_vz = 0.0,
        jump_was_down = false,
        game_jump_prev = false,
        duck_was_down = false,
        crouched = false,
        backoff = 0.0,
        backoff_reason = "",
        push_ticks = 0,
        rate_applied = false,
        rate_ped = nil,
        max_ups = UNARMED_SPEED_UPS,
        speed_ups = 0.0,
        weapon_label = "Unarmed",
        _dbg_timer = 0.0,
        _dbg_cmd = 0.0,
        _dbg_act = 0.0,
        _dbg_n = 0,
    }, Cs2Movement)
    return self
end

function Cs2Movement:_emit(msg: string)
    if self._log then
        pcall(self._log, msg)
    end
end

function Cs2Movement:set_enabled(on: boolean, ped: any?)
    on = on == true
    if self.enabled == on then
        return
    end
    self.enabled = on
    if not on then
        self:_release(ped, "disabled")
    end
    self:_emit("CS2 movement " .. (if on then "ON" else "OFF"))
end

function Cs2Movement:toggle(ped: any?): boolean
    self:set_enabled(not self.enabled, ped)
    return self.enabled
end

-- Hands the ped back to GTA: restores the anim rate and clears jump state. Safe to call often.
function Cs2Movement:_release(ped: any?, reason: string)
    if self.blend_applied then
        local target = self.rate_ped or ped
        if native_available() and handle_valid(target) then
            ncall("PED::_CLEAR_PED_MIN_MOVE_BLEND_RATIO", "h->", target)
        end
        self.blend_applied = false
    end
    if self.rate_applied then
        local target = self.rate_ped or ped
        if native_available() and handle_valid(target) then
            ncall("PED::SET_PED_MOVE_RATE_OVERRIDE", "h,f32->", target, 1.0)
        end
        self.rate_applied = false
        self.rate_ped = nil
    end
    self.active = false
    self.wrote_last = false
    self.jump_active = false
    self.mode = if self.enabled then ("passthrough: " .. reason) else "off"
    -- say why GTA keeps control (once per new reason; "idle" is normal and stays quiet)
    if self.debug and self.enabled and reason ~= self._last_reason and reason ~= "idle" then
        self._last_reason = reason
        self:_emit("GTA keeps control: " .. reason)
    end
end

function Cs2Movement:_set_backoff(sec: number, reason: string)
    if sec > self.backoff then
        self.backoff = sec
        self.backoff_reason = reason
    end
end

-- =========================================================================
-- Weapon -> CS2 max speed
-- =========================================================================
function Cs2Movement:_weapon_hash(ped: string, ctx: any): number
    if self.read_weapon_native then
        -- UNVERIFIED: GTA V shape GET_SELECTED_PED_WEAPON(Ped) -> Hash. Off by default.
        local ok, h = ncall("WEAPON::GET_SELECTED_PED_WEAPON", "h->u32", ped)
        if self.debug and ok and h ~= self._seen_weapon then
            self._seen_weapon = h
            self:_emit(string.format("game weapon: %s", if type(h) == "number" then string.format("0x%08X", h) else tostring(h)))
        end
        if ok and type(h) == "number" and Cs2Movement.WEAPON_SPEED[h] ~= nil then
            return h
        end
    end
    if type(ctx) == "table" and type(ctx.weapon_hash) == "number" then
        return ctx.weapon_hash
    end
    local c = self._combat
    if type(c) == "table" and type(c.active_weapon_hash) == "number" then
        return c.active_weapon_hash
    end
    return 0
end

function Cs2Movement:_max_speed_ups(hash: number, scoped: boolean): (number, string)
    local entry = Cs2Movement.WEAPON_SPEED[hash]
    if entry ~= nil then
        if scoped and type(entry.scoped) == "number" then
            return entry.scoped, entry.name .. " (scoped)"
        end
        return entry.ups, entry.name
    end
    local combat_mod = self._combat
    local list = if type(combat_mod) == "table" then combat_mod.WEAPONS else nil -- via Cs2Combat __index
    if type(list) == "table" then
        for _, w in ipairs(list) do
            if w.hash == hash and type(w.category) == "string" then
                local ups = Cs2Movement.CATEGORY_SPEED[w.category]
                if ups then
                    return ups, tostring(w.short_name or w.category)
                end
            end
        end
    end
    return DEFAULT_SPEED_UPS, string.format("0x%08X", hash)
end

-- =========================================================================
-- Gates: when must we leave the ped alone?
-- =========================================================================
function Cs2Movement:_gate(ped: string, ctx: any): (boolean, string, number, number, number)
    if type(ctx) == "table" then
        if ctx.fly_roam == true then
            return false, "fly-roam", 0, 0, 0
        end
        if ctx.busy == true then
            return false, "map building", 0, 0, 0
        end
    end
    local arena = self._arena
    if type(arena) == "table" then
        local okd, deployed = pcall(arena.is_deployed, arena)
        if not okd or deployed ~= true then
            return false, "map not deployed", 0, 0, 0
        end
    end
    if nbool("PED::IS_PED_IN_ANY_VEHICLE", "h,b,b,b->b", ped, true, false, false) then
        return false, "vehicle", 0, 0, 0
    end
    local okf, on_foot = ncall("PED::IS_PED_ON_FOOT", "h->b", ped)
    if okf and on_foot ~= true then
        return false, "not on foot", 0, 0, 0
    end
    if nbool("ENTITY::IS_ENTITY_DEAD", "h->b", ped) then
        return false, "dead", 0, 0, 0
    end
    if self.use_unverified_state then
        -- Single-handle predicates (same "h->b" shape as IS_PED_ON_FOOT / IS_PED_JUMPING).
        -- Not yet called by any shipped script: if one turns out to be a const-0 stub we only
        -- lose that gate; the velocity-mismatch backoff below still catches knock-downs.
        if nbool("PED::IS_PED_RAGDOLL", "h->b", ped) then
            return false, "ragdoll", 0, 0, 0
        end
        if nbool("PED::IS_PED_CLIMBING", "h->b", ped) then
            return false, "climbing", 0, 0, 0
        end
        if nbool("PED::IS_PED_VAULTING", "h->b", ped) then
            return false, "vaulting", 0, 0, 0
        end
        if nbool("PED::IS_PED_SWIMMING", "h->b", ped) then
            return false, "swimming", 0, 0, 0
        end
    end
    local okp, px, py, pz = ncall("ENTITY::GET_ENTITY_COORDS", "h,b->v3", ped, true)
    if not okp or not finite(px) or not finite(py) or not finite(pz) then
        return false, "no position", 0, 0, 0
    end
    if self.require_in_map and type(arena) == "table" then
        local oki, inside = pcall(arena.is_inside_map, arena, px, py)
        local oka, anchor = pcall(arena.get_anchor, arena)
        local okt, top = pcall(arena.map_top, arena)
        if not oki or inside ~= true then
            return false, "outside map", px, py, pz
        end
        if oka and type(anchor) == "table" and type(anchor.z) == "number" and okt and type(top) == "number" then
            if pz < anchor.z - 6.0 or pz > anchor.z + top + 2.0 then
                return false, "outside map (height)", px, py, pz
            end
        end
    end
    return true, "", px, py, pz
end

-- =========================================================================
-- Input
-- =========================================================================
-- Returns move_x (right +), move_y (forward +), and whether only the game can see the stick.
function Cs2Movement:_read_move(): (number, number, boolean)
    local mx, my = 0.0, 0.0
    if key_down("W") then my += 1.0 end
    if key_down("S") then my -= 1.0 end
    if key_down("D") then mx += 1.0 end
    if key_down("A") then mx -= 1.0 end
    if mx ~= 0.0 or my ~= 0.0 then
        local len = math.sqrt(mx * mx + my * my)
        return mx / len, my / len, false
    end
    -- vise.input stick (XInput + SDL pads incl. DualSense); dead zone already removed, up = +.
    local lx, ly = pad_axis("LX"), pad_axis("LY")
    if lx * lx + ly * ly > 0.0025 then
        return lx, ly, false
    end
    local ns = self.native_stick
    if ns ~= nil and type(ns.x) == "number" and type(ns.y) == "number" then
        -- UNVERIFIED signature (GTA V shape): GET_CONTROL_NORMAL(int pad, int control) -> float.
        local okx, nx = ncall("PAD::GET_CONTROL_NORMAL", "i32,u32->f32", 0, ns.x)
        local oky, ny = ncall("PAD::GET_CONTROL_NORMAL", "i32,u32->f32", 0, ns.y)
        if self.debug and okx and oky then
            self._stick_log = (self._stick_log or 0) + 1
            if self._stick_log % 60 == 1 and (math.abs(nx or 0) > 0.05 or math.abs(ny or 0) > 0.05) then
                self:_emit(string.format("game stick: %08X = %.2f, %08X = %.2f", ns.x, nx or 0, ns.y, ny or 0))
            end
        end
        if okx and oky and finite(nx) and finite(ny) then
            nx = math.clamp(nx, -1.0, 1.0)
            ny = math.clamp(ny, -1.0, 1.0)
            if ns.invert_y ~= false then
                ny = -ny
            end
            if nx * nx + ny * ny > 0.02 then
                return nx, ny, false
            end
        end
    end
    -- Game sees a move input we cannot read (direction unknown): let GTA drive this tick.
    for _, h in ipairs(CTRL_MOVE) do
        if control_down(h) then
            return 0.0, 0.0, true
        end
    end
    return 0.0, 0.0, false
end

function Cs2Movement:_camera_yaw(ped: string): number
    -- GTA VI 1.0.2.1: GET_GAMEPLAY_CAM_ROT(2) is in RADIANS; forward = (-sin(yaw), cos(yaw)).
    local ok, _rx, _ry, rz = ncall("CAMERA::GET_GAMEPLAY_CAM_ROT", "i32->v3", 2)
    if ok and finite(rz) then
        return rz
    end
    local okh, h = ncall("ENTITY::GET_ENTITY_HEADING", "h->f32", ped)
    if okh and finite(h) then
        return h
    end
    return 0.0
end

-- =========================================================================
-- Source movement math (all in m/s)
-- =========================================================================
local function apply_friction(vx: number, vy: number, dt: number): (number, number)
    local speed = math.sqrt(vx * vx + vy * vy)
    if speed < 0.0254 then -- < 1 u/s: snap to rest (CS stops dead, counter-strafe friendly)
        return 0.0, 0.0
    end
    local control = if speed < SV_STOPSPEED then SV_STOPSPEED else speed
    local newspeed = math.max(speed - control * SV_FRICTION * dt, 0.0)
    local scale = newspeed / speed
    return vx * scale, vy * scale
end

local function accelerate(vx: number, vy: number, dx: number, dy: number, wishspeed: number, accel: number, dt: number): (number, number)
    local current = vx * dx + vy * dy
    local add = wishspeed - current
    if add <= 0.0 then
        return vx, vy
    end
    local accelspeed = math.min(accel * dt * wishspeed, add)
    return vx + accelspeed * dx, vy + accelspeed * dy
end

local function air_accelerate(vx: number, vy: number, dx: number, dy: number, wishspeed: number, dt: number): (number, number)
    local wishspd = math.min(wishspeed, SV_AIR_MAX_WISHSPEED)
    local current = vx * dx + vy * dy
    local add = wishspd - current
    if add <= 0.0 then
        return vx, vy
    end
    -- Source uses the UNCAPPED wishspeed here: that is what makes air-strafing work.
    local accelspeed = math.min(SV_AIRACCELERATE * wishspeed * dt, add)
    return vx + accelspeed * dx, vy + accelspeed * dy
end

Cs2Movement._math = { friction = apply_friction, accelerate = accelerate, air_accelerate = air_accelerate }

-- =========================================================================
-- Tick
-- =========================================================================
-- ctx (all optional): { fly_roam: boolean, busy: boolean, weapon_hash: number }
function Cs2Movement:tick(dt: number, ped: any, ctx: any?)
    local step = if type(dt) == "number" and dt == dt then math.clamp(dt, MIN_DT, MAX_DT) else (1.0 / 60.0)

    if self.backoff > 0.0 then
        self.backoff = math.max(0.0, self.backoff - step)
    end

    if not self.enabled then
        if self.active or self.rate_applied then
            self:_release(ped, "disabled")
        end
        self.mode = "off"
        return
    end
    if not native_available() or not handle_valid(ped) then
        self:_release(nil, "no ped")
        return
    end

    local ok_gate, reason, _px, _py, _pz = self:_gate(ped, ctx)
    if not ok_gate then
        self:_release(ped, reason)
        return
    end

    -- GTA actions that move the ped themselves: step aside for a moment.
    if control_down(CTRL_ENTER_VEH) then
        self:_set_backoff(2.0, "entering vehicle")
    end
    if control_down(CTRL_MELEE) or control_down(CTRL_CONTEXT) then
        self:_set_backoff(0.8, "melee / context")
    end
    for _, h in ipairs(CTRL_INTERACT) do
        if control_down(h) then
            self:_set_backoff(1.0, "interact")
        end
    end

    -- Current game velocity (root, bone -1 per the 1.0.2.1 ABI note).
    local okv, gvx, gvy, gvz = ncall("ENTITY::GET_ENTITY_VELOCITY", "h,i32->v3", ped, -1)
    if not okv or not finite(gvx) or not finite(gvy) or not finite(gvz) then
        self:_release(ped, "no velocity")
        return
    end

    local hash = self:_weapon_hash(ped, ctx)
    if hash == KNIFE_HASH or hash == 0 then
        if control_down(CTRL_ATTACK) then
            self:_set_backoff(0.6, "knife lunge")
        end
    end

    if self.backoff > 0.0 then
        self:_release(ped, self.backoff_reason)
        return
    end

    -- (Re)entry: start from what the game is doing so there is no snap.
    if not self.active then
        self.active = true
        self.vx, self.vy = gvx, gvy
        self.wrote_last = false
        self.jump_active = false
        self.air_time = 0.0
        self.push_ticks = 0
    end

    -- Feedback from last tick's physics.
    if self.wrote_last then
        local cmd = math.sqrt(self.cmd_vx * self.cmd_vx + self.cmd_vy * self.cmd_vy)
        local act = math.sqrt(gvx * gvx + gvy * gvy)
        if act > math.max(cmd * 1.8, cmd + 4.0) then
            -- Something outside shoved her (explosion, car, hit reaction): let GTA play it out.
            -- Two ticks in a row, so a one-frame root-motion blip does not trip it.
            self.push_ticks += 1
            if self.push_ticks >= 2 then
                self.push_ticks = 0
                self:_set_backoff(0.75, "external push")
                self:_release(ped, "external push")
                return
            end
        else
            self.push_ticks = 0
        end
        -- Blocked by a wall / crate: keep only what physics allowed (slide along it). Several
        -- ticks in a row and well below the command: GTA's own locomotion also drags the measured
        -- speed down every tick, and treating that as a wall reset the speed each frame.
        if cmd > 1.5 and act < cmd * 0.35 then
            self.wall_ticks = (self.wall_ticks or 0) + 1
            if self.wall_ticks >= 5 then
                self.vx, self.vy = gvx, gvy
            end
        else
            self.wall_ticks = 0
        end
        if self.jump_active and self.cmd_vz > 1.0 and gvz < self.cmd_vz - GTA_GRAVITY * step - 2.5 then
            self.jump_vz = math.min(0.0, gvz) -- hit a ceiling / overhang
        end
        if self.debug then
            self._dbg_cmd += cmd
            self._dbg_act += act
            self._dbg_n += 1
        end
    end

    -- Inputs (read before we disable any control this tick).
    local mx, my, game_only = self:_read_move()
    local walk = key_down("SHIFT")
    local aim = control_down(CTRL_AIM)
    local duck_input = key_down("CTRL") or control_down(CTRL_DUCK)
    local jump_input = key_down("SPACE") or control_down(CTRL_JUMP)

    if self.crouch_mode == "hold" then
        self.crouched = duck_input
    elseif duck_input and not self.duck_was_down then
        self.crouched = not self.crouched -- mirrors GTA's own crouch toggle
    end
    self.duck_was_down = duck_input

    if game_only then
        self:_release(ped, "stick only visible to game")
        return
    end

    -- Ground state.
    local in_air = nbool("ENTITY::IS_ENTITY_IN_AIR", "h->b", ped) or nbool("PED::IS_PED_FALLING", "h->b", ped)
    local game_jumping = nbool("PED::IS_PED_JUMPING", "h->b", ped)

    local jump_edge = jump_input and not self.jump_was_down
    self.jump_was_down = jump_input
    local game_jump_edge = game_jumping and not self.game_jump_prev
    self.game_jump_prev = game_jumping

    if not self.jump_active and not in_air then
        local start = false
        if self.jump_mode == "scripted" then
            start = jump_edge
        else
            -- GTA plays its jump animation; we give it the CS2 arc. Aim+jump is a roll/dive in
            -- GTA, so in native mode we only trust our own key edge when not aiming.
            start = game_jump_edge or (jump_edge and not aim)
        end
        if start then
            self.jump_active = true
            self.jump_time = 0.0
            self.jump_vz = JUMP_IMPULSE
        end
    end

    if self.jump_active then
        self.jump_time += step
        if self.jump_time > 0.12 and not in_air and self.jump_vz <= 0.0 then
            self.jump_active = false -- landed
        elseif self.jump_time > 2.0 then
            self.jump_active = false
        end
    end

    local airborne = in_air or self.jump_active
    if airborne then
        self.air_time += step
    else
        self.air_time = 0.0
    end
    self.grounded = not airborne

    -- Max speed.
    local hash_scoped = aim and hash == AWP_HASH
    local max_ups, label = self:_max_speed_ups(hash, hash_scoped)
    local frac = 1.0
    if self.crouched then
        frac = DUCK_FRACTION
    elseif walk then
        frac = WALK_FRACTION
    end
    self.max_ups = max_ups * frac
    self.weapon_label = label
    local maxspeed = max_ups * U2M * frac

    -- Wish direction relative to camera yaw.
    local yaw = self:_camera_yaw(ped)
    local fwd_x, fwd_y = -math.sin(yaw), math.cos(yaw)
    local right_x, right_y = math.cos(yaw), math.sin(yaw)
    local wx = fwd_x * my + right_x * mx
    local wy = fwd_y * my + right_y * mx
    local wlen = math.sqrt(wx * wx + wy * wy)
    local mag = math.min(math.sqrt(mx * mx + my * my), 1.0)
    local dx, dy = 0.0, 0.0
    if wlen > 1e-4 then
        dx, dy = wx / wlen, wy / wlen
    end
    local wishspeed = maxspeed * mag

    -- Integrate.
    local vx, vy = self.vx, self.vy
    if airborne then
        if wishspeed > 0.0 then
            vx, vy = air_accelerate(vx, vy, dx, dy, wishspeed, step)
        end
    else
        vx, vy = apply_friction(vx, vy, step)
        if wishspeed > 0.0 then
            vx, vy = accelerate(vx, vy, dx, dy, wishspeed, SV_ACCELERATE, step)
        end
    end
    self.vx, self.vy = vx, vy
    local hspeed = math.sqrt(vx * vx + vy * vy)
    self.speed_ups = hspeed / U2M

    -- Vertical.
    local vz = gvz
    if self.jump_active then
        vz = self.jump_vz
        self.jump_vz -= SV_GRAVITY * step
    elseif airborne and self.cs_gravity and self.air_time < 1.5 then
        vz = gvz - (SV_GRAVITY - GTA_GRAVITY) * step
    end

    -- Idle on the ground with nothing to do: leave GTA alone (interactions, door walks, idles).
    if not airborne and wishspeed <= 0.0 and hspeed < 0.05 then
        self.vx, self.vy = 0.0, 0.0
        if self.wrote_last then
            -- One last write so counter-strafe stops are exact, then hands off.
            ncall("ENTITY::SET_ENTITY_VELOCITY", "h,v3->", ped, 0.0, 0.0, gvz)
        end
        self.wrote_last = false
        self.mode = "idle"
        self:_controls_block(true)
        self:_rate(ped, 0.0)
        return
    end

    if self.ground_mode == "rate" and not airborne and not self.jump_active then
        -- GTA's own locomotion moves her (velocity writes are overridden on foot): steer the
        -- run animation's rate so the speed she really reaches matches the CS2 weapon speed.
        local act = math.sqrt(gvx * gvx + gvy * gvy)
        local target = wishspeed
        -- GTA walks unless told otherwise: hold the run gait (move blend 2 = run, 3 = sprint)
        -- while the stick is pushed, then the rate below trims it to the weapon's speed.
        if target > 0.5 and not self.crouched then
            ncall("PED::SET_PED_MIN_MOVE_BLEND_RATIO", "h,f32->", ped, self.run_blend * math.min(1.0, mag + 0.25))
            self.blend_applied = true
        end
        if act > 0.5 and target > 0.5 then
            local want = self.rate_fb * target / act
            self.rate_fb = math.clamp(self.rate_fb + (want - self.rate_fb) * math.min(1.0, step * 6.0), 0.4, 2.0)
        end
        if ncall("PED::SET_PED_MOVE_RATE_OVERRIDE", "h,f32->", ped, self.rate_fb) then
            self.rate_applied = true
            self.rate_ped = ped
        end
        self.cmd_vx, self.cmd_vy, self.cmd_vz = dx * target, dy * target, gvz
        self.vx, self.vy = gvx, gvy
        self.wrote_last = true
        self.mode = "ground (rate)"
        self:_controls_block(false)
        self:_debug(step)
        return
    end

    local ok_set = ncall("ENTITY::SET_ENTITY_VELOCITY", "h,v3->", ped, vx, vy, vz)
    self.wrote_last = ok_set
    self.cmd_vx, self.cmd_vy, self.cmd_vz = vx, vy, vz
    self.mode = if airborne then "air" else "ground"

    self:_controls_block(false)
    self:_rate(ped, hspeed)
    self:_debug(step)
end

-- Per-frame control suppression while active (reads for this tick already happened above).
function Cs2Movement:_controls_block(idle: boolean)
    if self.block_sprint then
        ncall("PAD::DISABLE_CONTROL_ACTION", "i32,u32,b->", 0, CTRL_SPRINT, false)
    end
    if self.block_cover then
        ncall("PAD::DISABLE_CONTROL_ACTION", "i32,u32,b->", 0, CTRL_COVER, false)
        ncall("PAD::DISABLE_CONTROL_ACTION", "i32,u32,b->", 0, CTRL_DIVE, false)
    end
    if self.jump_mode == "scripted" and not idle then
        ncall("PAD::DISABLE_CONTROL_ACTION", "i32,u32,b->", 0, CTRL_JUMP, false)
    end
end

function Cs2Movement:_rate(ped: string, hspeed: number)
    if not self.anim_rate_match then
        return
    end
    local rate = if hspeed > 0.3 then math.clamp(hspeed / self.gta_run_speed, 0.6, 1.4) else 1.0
    if ncall("PED::SET_PED_MOVE_RATE_OVERRIDE", "h,f32->", ped, rate) then
        self.rate_applied = true
        self.rate_ped = ped
    end
end

function Cs2Movement:_debug(step: number)
    if not self.debug then
        return
    end
    self._dbg_timer += step
    if self._dbg_timer < 2.0 then
        return
    end
    if self._dbg_n > 0 then
        self:_emit(string.format(
            "%s | %s max %.0f u/s | target avg %.0f u/s, measured avg %.0f u/s | anim rate %.2f (%d ticks)",
            self.mode, self.weapon_label, self.max_ups,
            self._dbg_cmd / self._dbg_n / U2M, self._dbg_act / self._dbg_n / U2M, self.rate_fb, self._dbg_n))
    end
    self._dbg_timer, self._dbg_cmd, self._dbg_act, self._dbg_n = 0.0, 0.0, 0.0, 0
end

-- Restores everything this module touched. Call from execute_full_cleanup / on_unload.
function Cs2Movement:cleanup(ped: any?)
    self:_release(ped, "cleanup")
    self.vx, self.vy = 0.0, 0.0
    self.crouched = false
    self.backoff = 0.0
    self.mode = if self.enabled then "passthrough: cleanup" else "off"
end

-- PURE read for the UI / HUD (ZERO native calls).
function Cs2Movement:get_state()
    return {
        enabled = self.enabled,
        active = self.active,
        mode = self.mode,
        speed_ups = self.speed_ups,
        max_ups = self.max_ups,
        weapon = self.weapon_label,
        crouched = self.crouched,
        grounded = self.grounded,
    }
end

return Cs2Movement
