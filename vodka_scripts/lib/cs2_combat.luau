-- scripts/lib/cs2_combat.luau
-- CS2 Dust 2 x GTA VI Combat, Focus Slow-Mo, Weapons & Bot Wave Module
-- Target: VISE v0.7.1 / Luau 0.748 / GTA VI 1.0.2.1 (VODKA + RTX 4060 8 GB)

local Cs2Combat = {}
Cs2Combat.__index = Cs2Combat

local JASON_HASH = 0x072B3FF4
local MIN_TIME_SCALE = 0.05
local MAX_TIME_SCALE = 1.0
local FOCUS_TIME_SCALE_DEFAULT = 0.30
local MIN_DT = 0.001
local MAX_DT = 0.25
local DEFAULT_MAX_CASH = 16000
local DEFAULT_STARTING_CASH = 8000
local DEFAULT_ROUND_DURATION = 115.0
local DEFAULT_MAX_BOTS = 10
local MAX_KILLFEED = 4
local SPAWN_TIMEOUT_SEC = 12.0
local BOT_RETASK_INTERVAL = 4.0
local WANTED_CLEAR_INTERVAL = 1.0
local FOCUS_REAPPLY_INTERVAL = 0.25
local BOT_WEAPON_M4 = 0x298D4E30  -- Duke 556 (Carbine Rifle, verified in Kerosene/weapons.txt)
local BOT_WEAPON_SMG = 0x78F78BAD -- AdB PD-90 (Assault SMG, verified in Kerosene/weapons.txt)
local BOT_WEAPON_AK = 0x5DD5E66D  -- Kozlov KZ-59 (Assault Rifle, verified in Kerosene/weapons.txt)

-- 100% verified tactical SWAT & Navy Combat CS2 Counter-Terrorist roster (zero civilian/skater fallback)
local BOT_MODELS = {
    "s_m_x_aa_armoredswat_00",
    "s_m_x_aa_navycombat_00",
    "s_m_x_vd_tacticalheavy_00",
    "s_m_x_aa_elitecoastguardheavy_00",
    "s_m_x_vd_policeairporttacticallight_00",
    "s_m_x_aa_lightarmoredswat_00",
    "s_m_x_lx_tacticalheavy_00",
    "s_m_x_vc_tacticallight_00",
}

local BOT_CALLSIGNS = {
    "CT-1 Alpha",
    "CT-2 Bravo",
    "CT-3 Charlie",
    "CT-4 Delta",
    "CT-5 Echo",
    "CT-6 Foxtrot",
    "CT-7 Golf",
    "CT-8 Hotel",
    "CT-9 India",
    "CT-10 Juliet",
}

Cs2Combat.KNIFE = {
    hash = 0x4969611C,
    name = "Combat Knife",
    short_name = "Knife",
    ammo = 1,
}

Cs2Combat.WEAPONS = {
    {
        slot = 1,
        hash = 0x29EB8AE0,
        name = "Kalinga .50 (Deagle)",
        short_name = "Deagle",
        price = 700,
        ammo = 70,
        category = "Pistol",
        kind = "weapon",
    },
    {
        slot = 2,
        hash = 0x78F78BAD,
        name = "PD-90 SMG (P90)",
        short_name = "P90",
        price = 2350,
        ammo = 150,
        category = "SMG",
        kind = "weapon",
    },
    {
        slot = 3,
        hash = 0x8A47693C,
        name = "Combat Shotgun",
        short_name = "Shotgun",
        price = 2000,
        ammo = 48,
        category = "Heavy",
        kind = "weapon",
    },
    {
        slot = 4,
        hash = 0x5DD5E66D,
        name = "Kozlov KZ-59 (AK-47)",
        short_name = "AK-47",
        price = 2700,
        ammo = 150,
        category = "Rifle",
        kind = "weapon",
    },
    {
        slot = 5,
        hash = 0x298D4E30,
        name = "Carbine Rifle (M4)",
        short_name = "M4",
        price = 3100,
        ammo = 150,
        category = "Rifle",
        kind = "weapon",
    },
    {
        slot = 6,
        hash = 0xF6F083A9,
        name = "Heavy Sniper (AWP)",
        short_name = "AWP",
        price = 4750,
        ammo = 40,
        category = "Sniper",
        kind = "weapon",
    },
    {
        slot = 7,
        hash = 0xC24E18BF,
        name = "Frag Grenade (HE)",
        short_name = "HE Grenade",
        price = 300,
        ammo = 2,
        category = "Utility",
        kind = "utility",
    },
    {
        slot = 8,
        hash = 0x82ACE2D4,
        name = "Flash + Molotov",
        short_name = "Flash+Molly",
        price = 600,
        ammo = 2,
        category = "Utility",
        kind = "utility",
        extra_items = {
            { hash = 0x517AB3F0, ammo = 2, name = "Molotov" },
        },
    },
    {
        slot = 9,
        hash = 0x25EAE03C,
        name = "C4 + Armor + Focus",
        short_name = "C4+Kit",
        price = 600,
        ammo = 1,
        category = "Gear",
        kind = "kit",
        armor_refill = 100,
        focus_refill = 100,
        heal_amount = 25,
    },
}

-- =========================================================================
-- Safe Native & Data Helpers (ZERO top-level invocations)
-- =========================================================================

local function native_available(): boolean
    if type(vise) ~= "table" then
        return false
    end
    local n = vise.native
    if type(n) ~= "table" or type(n.available) ~= "function" then
        return false
    end
    local ok, avail = pcall(n.available)
    return ok and avail == true
end

local function native_call(name: string, sig: string, ...): (boolean, any, any, any)
    if not native_available() then
        return false, nil, nil, nil
    end
    local call_fn = vise.native.call
    if type(call_fn) ~= "function" then
        return false, nil, nil, nil
    end
    return pcall(call_fn, name, sig, ...)
end

local function handle_valid(h: any): boolean
    if type(h) ~= "string" or #h ~= 16 then
        return false
    end
    if type(vise) ~= "table" or type(vise.native) ~= "table" then
        return false
    end
    local hv = vise.native.handle_valid
    if type(hv) ~= "function" then
        return false
    end
    local ok, valid = pcall(hv, h)
    return ok and valid == true
end

local function hash64(name: string): string?
    if type(vise) ~= "table" or type(vise.mm3_64) ~= "function" then
        return nil
    end
    local ok, h = pcall(vise.mm3_64, name)
    if ok and type(h) == "string" and #h > 0 then
        return h
    end
    return nil
end

local function clamp_num(v: number, lo: number, hi: number): number
    if type(v) ~= "number" or v ~= v then
        return lo
    end
    return math.clamp(v, lo, hi)
end

local function clamp_time_scale(scale: number): number
    if type(scale) ~= "number" or scale ~= scale then
        return MAX_TIME_SCALE
    end
    return math.clamp(scale, MIN_TIME_SCALE, MAX_TIME_SCALE)
end

local function unpack_spawn(entry: any): (number?, number?, number?, number)
    if entry == nil then
        return nil, nil, nil, 0.0
    end
    local heading = 0.0
    local src = entry
    if type(entry) == "table" then
        if type(entry.heading) == "number" then
            heading = entry.heading
        elseif type(entry.h) == "number" then
            heading = entry.h
        elseif type(entry.yaw) == "number" then
            heading = entry.yaw
        end
        if entry.pos ~= nil then
            src = entry.pos
        elseif entry.position ~= nil then
            src = entry.position
        end
    end

    if type(src) == "table" then
        local x = src.x or src[1]
        local y = src.y or src[2]
        local z = src.z or src[3]
        if type(x) == "number" and type(y) == "number" and type(z) == "number" then
            return x, y, z, heading
        end
    end
    return nil, nil, nil, heading
end

local function resolve_player_ped(ped: any): string?
    if handle_valid(ped) then
        return ped
    end
    local ok, h = native_call("PLAYER::PLAYER_PED_ID", "->h")
    if ok and handle_valid(h) then
        return h
    end
    return nil
end

local function entity_exists(h: any): boolean
    if not handle_valid(h) then
        return false
    end
    local ok, exists = native_call("ENTITY::DOES_ENTITY_EXIST", "h->b", h)
    return ok and exists == true
end

local function entity_dead(h: any): boolean
    if not handle_valid(h) then
        return true
    end
    local ok, dead = native_call("ENTITY::IS_ENTITY_DEAD", "h->b", h)
    return ok and dead == true
end

local function get_entity_health(h: any): number?
    if not handle_valid(h) then
        return nil
    end
    local ok, hp = native_call("ENTITY::GET_ENTITY_HEALTH", "h->i32", h)
    if ok and type(hp) == "number" then
        return hp
    end
    return nil
end

local MAX_BOT_DZ_FROM_PLAYER = 4.0

local function get_entity_coords(h: any): (number?, number?, number?)
    if not handle_valid(h) then
        return nil, nil, nil
    end
    local ok, x, y, z = native_call("ENTITY::GET_ENTITY_COORDS", "h,b->v3", h, false)
    if ok and type(x) == "number" and type(y) == "number" and type(z) == "number" then
        return x, y, z
    end
    return nil, nil, nil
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
    return math.atan2(-(bx - ax), by - ay) % (math.pi * 2.0)
end

local function probe_ground_z_near(x: number, y: number, ref_z: number): (boolean, number)
    if not native_available() then
        return false, ref_z
    end
    native_call("STREAMING::REQUEST_COLLISION_AT_COORD", "v3->", x, y, ref_z)
    local out_z = buffer.create(4)
    local out_norm = buffer.create(16)
    for _, off in ipairs({ 2.0, 6.0, 12.0 }) do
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
    return false, ref_z + 0.15
end

local function delete_entity_safe(h: any): boolean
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
end

local function try_require_npc_director(): any
    local ok, mod = pcall(require, "npc_director")
    if ok and type(mod) == "table" and type(mod.Director) == "table" and type(mod.Director.new) == "function" then
        return mod
    end
    return nil
end

local function try_require_world_nav(): any
    local ok, mod = pcall(require, "world_nav")
    if ok and type(mod) == "table" and type(mod.add_entity_blip) == "function" then
        return mod
    end
    return nil
end

local function find_weapon_by_hash(hash_u32: number): (any, number?)
    if hash_u32 == Cs2Combat.KNIFE.hash then
        return Cs2Combat.KNIFE, 0
    end
    for i, w in ipairs(Cs2Combat.WEAPONS) do
        if w.hash == hash_u32 then
            return w, i
        end
        if w.extra_items then
            for _, ex in ipairs(w.extra_items) do
                if ex.hash == hash_u32 then
                    return ex, i
                end
            end
        end
    end
    return nil, nil
end

-- =========================================================================
-- Constructor & Internal State Helpers
-- =========================================================================

function Cs2Combat.new(opts: any?)
    local cfg = if type(opts) == "table" then opts else {}
    local max_cash = if type(cfg.max_cash) == "number" then math.floor(cfg.max_cash) else DEFAULT_MAX_CASH
    local start_cash = if type(cfg.starting_cash) == "number"
        then math.floor(cfg.starting_cash)
        else DEFAULT_STARTING_CASH

    local self = setmetatable({
        _log = if type(cfg.log) == "function" then cfg.log else nil,
        phase = "idle",
        round = 0,
        rounds_won = 0,
        round_duration = if type(cfg.round_duration) == "number"
            then math.max(10.0, cfg.round_duration)
            else DEFAULT_ROUND_DURATION,
        round_timer = if type(cfg.round_duration) == "number"
            then math.max(10.0, cfg.round_duration)
            else DEFAULT_ROUND_DURATION,

        cash = clamp_num(start_cash, 0, max_cash),
        max_cash = max_cash,
        kill_reward = if type(cfg.kill_reward) == "number" then math.floor(cfg.kill_reward) else 300,
        round_win_reward = if type(cfg.round_win_reward) == "number"
            then math.floor(cfg.round_win_reward)
            else 3250,

        focus_meter = 100.0,
        focus_active = false,
        focus_drain_rate = if type(cfg.focus_drain_rate) == "number"
            then math.max(1.0, cfg.focus_drain_rate)
            else 14.0,
        focus_regen_rate = if type(cfg.focus_regen_rate) == "number"
            then math.max(0.0, cfg.focus_regen_rate)
            else 6.0,
        focus_kill_bonus = if type(cfg.focus_kill_bonus) == "number"
            then math.max(0.0, cfg.focus_kill_bonus)
            else 25.0,
        focus_time_scale = clamp_time_scale(
            if type(cfg.focus_time_scale) == "number" then cfg.focus_time_scale else FOCUS_TIME_SCALE_DEFAULT
        ),
        _applied_timescale = MAX_TIME_SCALE,
        _focus_reapply_timer = 0.0,

        player_hp = 100,
        player_max_hp = 200,
        _prev_player_hp = nil,
        armor = 0,
        is_jason = true,

        active_weapon_name = "Unarmed",
        active_weapon_hash = 0,
        active_slot = 0,
        owned_slots = {},
        buy_menu_open = false,

        infinite_ammo = cfg.infinite_ammo == true,
        infinite_clip = cfg.infinite_clip == true,
        bomb_fx_on_win = cfg.bomb_fx_on_win == true,
        use_npc_director = cfg.use_npc_director ~= false,
        max_bots = if type(cfg.max_bots) == "number"
            then clamp_num(math.floor(cfg.max_bots), 1, 16)
            else DEFAULT_MAX_BOTS,

        _director_mod = nil,
        _director_checked = false,
        _director = nil,
        _world_nav = nil,
        _world_nav_checked = false,
        _start_round_debounce = 0.0,
        _claimed_bot_handles = {},
        spawn_backend = "none",

        bots = {},
        _requested_models = {},
        _last_ct_spawns = nil,
        alive_count = 0,
        pending_spawns = 0,
        bots_spawned_count = 0,
        bots_killed_count = 0,
        total_kills = 0,
        _spawned_with_handle = 0,
        _spawn_requested_direct = 0,
        _last_kill_pos = nil,
        _wave_cleared_awarded = false,
        _wanted_clear_timer = 0.0,
        _player_poll_timer = 0.0,
        _bot_poll_timer = 0.0,
        _cached_player_dead = false,

        killfeed = {},
        last_notice = "",
    }, Cs2Combat)

    return self
end

function Cs2Combat:_emit(msg: string)
    if self._log ~= nil then
        pcall(self._log, msg)
    end
end

function Cs2Combat:_add_cash(amount: number)
    self.cash = clamp_num(math.floor(self.cash + amount), 0, self.max_cash)
end

function Cs2Combat:_push_feed(attacker: string, victim: string, weapon: string, kind: string, ttl: number?)
    local life = if type(ttl) == "number" and ttl > 0 then ttl else 5.5
    local text = attacker
    if victim ~= "" then
        text = attacker .. " [" .. weapon .. "] " .. victim
    elseif weapon ~= "" then
        text = attacker .. " (" .. weapon .. ")"
    end
    local entry = {
        attacker = attacker,
        victim = victim,
        weapon = weapon,
        kind = kind,
        ttl = life,
        max_ttl = life,
        text = text,
    }
    table.insert(self.killfeed, 1, entry)
    while #self.killfeed > MAX_KILLFEED do
        table.remove(self.killfeed)
    end
    self.last_notice = text
end

function Cs2Combat:_apply_time_scale(target: number): boolean
    local clamped = clamp_time_scale(target)
    local ok = native_call("MISC::SET_TIME_SCALE", "f32->", clamped)
    if ok then
        self._applied_timescale = clamped
    end
    return ok
end

function Cs2Combat:_trigger_explosion(pos: any, exp_type: number, damage_scale: number, audible: boolean, invisible: boolean, cam_shake: number): boolean
    local x, y, z = unpack_spawn(pos)
    if x == nil or y == nil or z == nil then
        return false
    end
    local ok = native_call(
        "FIRE::ADD_EXPLOSION",
        "v3,i32,f32,b,b,f32->",
        x,
        y,
        z,
        exp_type,
        damage_scale,
        audible,
        invisible,
        cam_shake
    )
    return ok
end

function Cs2Combat:_release_requested_models()
    if not native_available() then
        self._requested_models = {}
        return
    end
    for h64, active in pairs(self._requested_models) do
        if active then
            native_call("STREAMING::SET_MODEL_AS_NO_LONGER_NEEDED", "u64->", h64)
        end
    end
    self._requested_models = {}
end

function Cs2Combat:_destroy_director()
    local d = self._director
    self._director = nil
    if d == nil or type(d) ~= "table" then
        return
    end
    if type(d.cleanup) == "function" then
        pcall(d.cleanup, d, "delete")
    end
end

function Cs2Combat:_ensure_world_nav(): any
    if not self._world_nav_checked then
        self._world_nav_checked = true
        self._world_nav = try_require_world_nav()
    end
    return self._world_nav
end

function Cs2Combat:_remove_bot_blip(bot: any)
    if bot.blip_id ~= nil then
        local wn = self:_ensure_world_nav()
        if wn ~= nil and type(wn.remove_blip) == "function" then
            pcall(wn.remove_blip, bot.blip_id)
        end
        bot.blip_id = nil
    end
end

function Cs2Combat:_despawn_bots()
    for _, bot in ipairs(self.bots) do
        self:_remove_bot_blip(bot)
        if bot.handle ~= nil then
            delete_entity_safe(bot.handle)
            bot.handle = nil
        end
    end
    self:_destroy_director()
    self:_release_requested_models()
    self.bots = {}
    self.alive_count = 0
    self.pending_spawns = 0
    self.bots_spawned_count = 0
    self.bots_killed_count = 0
    self._spawned_with_handle = 0
    self._spawn_requested_direct = 0
    self._claimed_bot_handles = {}
    self._last_kill_pos = nil
end

function Cs2Combat:_ensure_director(): any
    if not self.use_npc_director then
        return nil
    end
    if self._director ~= nil then
        return self._director
    end
    if not self._director_checked then
        self._director_checked = true
        self._director_mod = try_require_npc_director()
    end
    local mod = self._director_mod
    if mod == nil then
        return nil
    end
    local ok, cast = pcall(mod.Director.new, { auto_cleanup_on_unload = false })
    if ok and cast ~= nil then
        self._director = cast
        self.spawn_backend = "npc_director"
        return cast
    end
    return nil
end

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

function Cs2Combat:_arm_and_task_bot(bot: any, player_ped: string?)
    local h = bot.handle
    if not handle_valid(h) or not entity_exists(h) then
        return
    end
    -- 1. Guarantee visible, opaque, unfrozen ped
    native_call("ENTITY::SET_ENTITY_VISIBLE", "h,b->", h, true)
    native_call("ENTITY::SET_ENTITY_ALPHA", "h,i32,b->", h, 255, false)
    native_call("ENTITY::FREEZE_ENTITY_POSITION", "h,b->", h, false)

    -- 2. Verify actual Z against intended/player Z so bots never shoot from underground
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

    -- 3. Equip visible rifle BEFORE combat task
    local bot_hash = bot.weapon_hash or BOT_WEAPON_M4
    native_call("VISE::_GIVE_ITEM_TO_PED", "h,u32,i32->i32", h, bot_hash, 240)
    native_call("WEAPON::SET_CURRENT_PED_WEAPON", "h,u32,b,i32,b,b,i32->", h, bot_hash, true, 0, false, false, 0)
    if handle_valid(player_ped) then
        native_call("TASK::TASK_COMBAT_PED", "h,h,u32,i32,i32,i32->", h, player_ped, 0, 16, 0, 0)
    end
    bot.retask_timer = BOT_RETASK_INTERVAL

    -- 3b. Attach red enemy minimap blip via world_nav.luau (auto-removed on kill/cleanup)
    if bot.blip_id == nil then
        local wn = self:_ensure_world_nav()
        if wn ~= nil and type(wn.add_entity_blip) == "function" then
            local red = if type(wn.COLORS) == "table" and wn.COLORS.RED ~= nil then wn.COLORS.RED else 0x333FC632
            local ok_b, bid = pcall(wn.add_entity_blip, h, { color = red })
            if ok_b and type(bid) == "number" and bid ~= 0 then
                bot.blip_id = bid
            end
        end
    end

    -- 4. Log exact position & distance to player for verification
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

function Cs2Combat:_try_spawn_direct(bot: any): boolean
    if not native_available() then
        return false
    end
    -- Walk candidate model list until a valid 64-bit MM3-64 model is found
    while bot.model_idx <= #BOT_MODELS do
        local model_name = BOT_MODELS[bot.model_idx]
        local model_hash = hash64(model_name)
        if model_hash ~= nil then
            local ok_val, is_valid = native_call("STREAMING::IS_MODEL_VALID", "u64->b", model_hash)
            if ok_val and is_valid == true then
                bot.model_name = model_name
                bot.model_hash = model_hash
                native_call("STREAMING::REQUEST_MODEL", "u64->", model_hash)
                self._requested_models[model_hash] = true
                bot.state = "loading_model"
                bot.spawn_elapsed = 0.0
                self.spawn_backend = "direct_fallback"
                return true
            end
        end
        bot.model_idx += 1
    end
    bot.state = "failed"
    return false
end

function Cs2Combat:_spawn_bot(index: number, spawn_entry: any): any
    local x, y, z, heading = unpack_spawn(spawn_entry)
    if x == nil or y == nil or z == nil then
        return nil
    end
    local model_idx = ((index - 1) % #BOT_MODELS) + 1
    local model_name = BOT_MODELS[model_idx]
    local callsign = BOT_CALLSIGNS[index] or ("CT-" .. tostring(index))
    local bot_weapons = { BOT_WEAPON_M4, BOT_WEAPON_SMG, BOT_WEAPON_AK }
    local bot = {
        index = index,
        name = callsign,
        model_name = model_name,
        model_idx = model_idx,
        model_hash = hash64(model_name),
        x = x,
        y = y,
        z = z,
        heading = heading,
        weapon_hash = bot_weapons[((index - 1) % #bot_weapons) + 1],
        handle = nil,
        pending_handle = nil,
        spawn_failed = false,
        state = "spawning",
        spawn_elapsed = 0.0,
        retask_timer = 0.0,
        counted_handle = false,
        last_pos = { x = x, y = y, z = z },
    }

    local director = self:_ensure_director()
    local launched_via_director = false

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

    if not launched_via_director then
        bot.model_idx = 1
        if not self:_try_spawn_direct(bot) then
            bot.state = "failed"
        end
    end

    return bot
end

-- =========================================================================
-- Exported API (CONTRACT.md)
-- =========================================================================

function Cs2Combat:equip_weapon_hash(ped: any, hash_u32: number, ammo: number?): boolean
    if type(hash_u32) ~= "number" or hash_u32 <= 0 then
        return false
    end
    local target_ped = resolve_player_ped(ped)
    if not target_ped then
        return false
    end
    local give_ammo = if type(ammo) == "number" and ammo > 0 then math.floor(ammo) else 150
    local ok_give = native_call("VISE::_GIVE_ITEM_TO_PED", "h,u32,i32->i32", target_ped, hash_u32, give_ammo)
    local ok_set = native_call(
        "WEAPON::SET_CURRENT_PED_WEAPON",
        "h,u32,b,i32,b,b,i32->",
        target_ped,
        hash_u32,
        true,
        0,
        false,
        false,
        0
    )
    if self.infinite_ammo then
        native_call("WEAPON::_SET_PED_INFINITE_AMMO_ALL", "h,b->", target_ped, true)
    end
    if self.infinite_clip then
        native_call("WEAPON::_SET_PED_INFINITE_AMMO_CLIP", "h,b->", target_ped, true)
    end
    if ok_give or ok_set then
        local item, slot = find_weapon_by_hash(hash_u32)
        self.active_weapon_hash = hash_u32
        if item ~= nil then
            self.active_weapon_name = item.name
            self.active_slot = slot or 0
        else
            self.active_weapon_name = string.format("0x%08X", hash_u32)
            self.active_slot = 0
        end
        return true
    end
    return false
end

function Cs2Combat:give_knife(ped: any): boolean
    local ok = self:equip_weapon_hash(ped, Cs2Combat.KNIFE.hash, Cs2Combat.KNIFE.ammo)
    if ok then
        self.active_weapon_name = Cs2Combat.KNIFE.name
        self.active_weapon_hash = Cs2Combat.KNIFE.hash
        self.active_slot = 0
    end
    return ok
end

function Cs2Combat:buy_slot(ped: any, slot_index: number): (boolean, string)
    local slot = tonumber(slot_index)
    if slot == nil then
        return false, "Invalid buy slot"
    end
    slot = math.floor(slot)
    local item = Cs2Combat.WEAPONS[slot]
    if item == nil then
        return false, "Slot out of range (1-9)"
    end

    local target_ped = resolve_player_ped(ped)
    if not target_ped then
        return false, "Player ped unavailable"
    end

    if item.kind == "weapon" and self.owned_slots[slot] == true then
        local ok_eq = self:equip_weapon_hash(target_ped, item.hash, item.ammo)
        if ok_eq then
            self:_push_feed("EQUIPPED", item.short_name, "SLOT " .. tostring(slot), "buy", 3.0)
            return true, "Equipped " .. item.name
        end
        return false, "Failed to equip " .. item.name
    end

    if self.cash < item.price then
        self:_push_feed("INSUFFICIENT CASH", item.short_name, "$" .. tostring(item.price), "loss", 3.0)
        return false, "Need $" .. tostring(item.price) .. " for " .. item.name
    end

    self:_add_cash(-item.price)
    self.owned_slots[slot] = true

    self:equip_weapon_hash(target_ped, item.hash, item.ammo)

    if item.extra_items then
        for _, ex in ipairs(item.extra_items) do
            native_call("VISE::_GIVE_ITEM_TO_PED", "h,u32,i32->i32", target_ped, ex.hash, ex.ammo)
        end
    end

    if item.kind == "kit" then
        if type(item.armor_refill) == "number" then
            self.armor = clamp_num(item.armor_refill, 0, 100)
        end
        if type(item.focus_refill) == "number" then
            self.focus_meter = clamp_num(item.focus_refill, 0, 100)
        end
        if type(item.heal_amount) == "number" and item.heal_amount > 0 then
            local cur_hp = get_entity_health(target_ped)
            if cur_hp ~= nil and cur_hp > 0 and cur_hp < self.player_max_hp then
                local new_hp = math.min(self.player_max_hp, math.floor(cur_hp + item.heal_amount))
                -- Verified 6-arg signature from stock vise_helpers.luau:464
                native_call(
                    "ENTITY::SET_ENTITY_HEALTH",
                    "h,i32,u64,u64,b,b->",
                    target_ped,
                    new_hp,
                    "0x0000000000000000",
                    "0x0000000000000000",
                    false,
                    false
                )
                self.player_hp = new_hp
                self._prev_player_hp = new_hp
            end
        end
    end

    self:_push_feed("BOUGHT", item.short_name, "-$" .. tostring(item.price), "buy", 3.5)
    return true, "Bought " .. item.name
end

function Cs2Combat:set_focus(on: boolean): boolean
    local want = on == true
    if want then
        if self.focus_meter <= 0.5 then
            self.focus_active = false
            self:_apply_time_scale(MAX_TIME_SCALE)
            return false
        end
        self.focus_active = true
        self._focus_reapply_timer = FOCUS_REAPPLY_INTERVAL
        self:_apply_time_scale(self.focus_time_scale)
        self:_push_feed("FOCUS 0.3x", "", "ACTIVE", "focus", 2.5)
        return true
    else
        local was_active = self.focus_active
        self.focus_active = false
        self._focus_reapply_timer = 0.0
        self:_apply_time_scale(MAX_TIME_SCALE)
        if was_active then
            self:_push_feed("FOCUS", "", "OFF", "focus", 2.0)
        end
        return false
    end
end

function Cs2Combat:toggle_focus(): boolean
    return self:set_focus(not self.focus_active)
end

function Cs2Combat:toggle_buy_menu(): boolean
    self.buy_menu_open = not self.buy_menu_open
    return self.buy_menu_open
end

function Cs2Combat:is_buy_menu_open(): boolean
    return self.buy_menu_open == true
end

function Cs2Combat:set_buy_menu_open(open: boolean)
    self.buy_menu_open = open == true
end

function Cs2Combat:start_round(ped: any, ct_spawns: any, opts: any?): (boolean, string)
    if not native_available() then
        return false, "VISE native bridge unavailable"
    end
    if (self._start_round_debounce or 0.0) > 0.0 then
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
    self.focus_meter = 100.0

    native_call("ENTITY::FREEZE_ENTITY_POSITION", "h,b->", player_ped, false)
    native_call("PLAYER::CLEAR_PLAYER_WANTED_LEVEL", "h->", player_ped)

    if self.active_weapon_hash == 0 then
        self:give_knife(player_ped)
    end

    -- Resolve safe, visible ground-level spawns (auto-switch to 16-28m sightline if landmarks >45m away)
    local px, py, pz = get_entity_coords(player_ped)
    local use_sightline = (type(opts) == "table" and opts.prefer_sightline == true)
        or (type(ct_spawns) ~= "table" or #ct_spawns == 0)

    local arena_floor = type(opts) == "table" and opts.arena_floor == true
    if not arena_floor and not use_sightline and px ~= nil and py ~= nil and pz ~= nil then
        local min_d2 = math.huge
        for _, sp in ipairs(ct_spawns) do
            local sx, sy, sz = unpack_spawn(sp)
            if sx ~= nil and sy ~= nil and sz ~= nil then
                local d2 = (sx - px) * (sx - px) + (sy - py) * (sy - py)
                if d2 < min_d2 then min_d2 = d2 end
            end
        end
        if min_d2 > (45.0 * 45.0) then
            use_sightline = true
            self:_emit(string.format("Landmark CT spawns %.1fm away (>45m); using 16-28m sightline spawns", math.sqrt(min_d2)))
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
                local hit, safe_z = false, sz
                if not arena_floor then hit, safe_z = probe_ground_z_near(sx, sy, ref_z) end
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

    self._last_ct_spawns = resolved_spawns
    local count = math.min(#resolved_spawns, self.max_bots)
    local queued = 0
    for i = 1, count do
        local bot = self:_spawn_bot(i, resolved_spawns[i])
        if bot ~= nil then
            table.insert(self.bots, bot)
            queued += 1
        end
    end

    self.bots_spawned_count = queued
    self.pending_spawns = queued
    if queued == 0 then
        self.phase = "idle"
        return false, "No valid CT spawn positions"
    end
    self.round += 1

    self:_push_feed("ROUND " .. tostring(self.round) .. " LIVE", tostring(queued) .. " CTs", self.spawn_backend, "info", 4.5)
    return true, "Round " .. tostring(self.round) .. " started (" .. tostring(queued) .. " CTs via " .. self.spawn_backend .. ")"
end

function Cs2Combat:cleanup()
    self.focus_active = false
    self.buy_menu_open = false
    self._applied_timescale = MAX_TIME_SCALE
    self:_apply_time_scale(MAX_TIME_SCALE)

    if native_available() then
        local player_ped = resolve_player_ped(nil)
        if player_ped then
            if self.infinite_ammo then
                native_call("WEAPON::_SET_PED_INFINITE_AMMO_ALL", "h,b->", player_ped, false)
            end
            if self.infinite_clip then
                native_call("WEAPON::_SET_PED_INFINITE_AMMO_CLIP", "h,b->", player_ped, false)
            end
        end
    end

    self:_despawn_bots()
    self.phase = "idle"
    self.round_timer = self.round_duration
    self._wave_cleared_awarded = false
    self._prev_player_hp = nil
    self._cached_player_dead = false
    self._player_poll_timer = 0.0
    self._start_round_debounce = 0.0
end

function Cs2Combat:tick(dt: number, ped: any, ct_spawns: any)
    local frame_dt = clamp_num(if type(dt) == "number" then dt else 0.016, MIN_DT, MAX_DT)
    if (self._start_round_debounce or 0.0) > 0.0 then
        self._start_round_debounce = math.max(0.0, self._start_round_debounce - frame_dt)
    end

    if type(ct_spawns) == "table" and #ct_spawns > 0 then
        self._last_ct_spawns = ct_spawns
    end

    for i = #self.killfeed, 1, -1 do
        local entry = self.killfeed[i]
        entry.ttl -= frame_dt
        if entry.ttl <= 0 then
            table.remove(self.killfeed, i)
        end
    end

    if not native_available() then
        return
    end

    if self._director ~= nil and type(self._director.tick) == "function" then
        pcall(self._director.tick, self._director, frame_dt)
    end
    if self._world_nav ~= nil and type(self._world_nav.tick) == "function" then
        pcall(self._world_nav.tick)
    end

    local player_ped = resolve_player_ped(ped)
    local player_dead = self._cached_player_dead == true
    if player_ped then
        self._player_poll_timer -= frame_dt
        if self._player_poll_timer <= 0.0 then
            self._player_poll_timer = 0.25 -- 4 Hz player status poll (keeps tick rate smooth)
            local ok_char, char_hash = native_call("PLAYER::_GET_PLAYER_CHARACTER_HASH", "i32->u32", 0)
            if ok_char and type(char_hash) == "number" then
                self.is_jason = (char_hash == JASON_HASH)
            end

            local hp = get_entity_health(player_ped)
            if hp ~= nil then
                if hp > self.player_max_hp then
                    self.player_max_hp = hp
                end
                if self._prev_player_hp ~= nil and hp < self._prev_player_hp and self.armor > 0 then
                    local lost = self._prev_player_hp - hp
                    self.armor = math.max(0, math.floor(self.armor - lost * 0.5))
                end
                self.player_hp = math.max(0, hp)
                self._prev_player_hp = hp
            end
            player_dead = entity_dead(player_ped)
            self._cached_player_dead = player_dead
        end

        if self.phase == "active" then
            self._wanted_clear_timer -= frame_dt
            if self._wanted_clear_timer <= 0 then
                native_call("PLAYER::CLEAR_PLAYER_WANTED_LEVEL", "h->", player_ped)
                self._wanted_clear_timer = WANTED_CLEAR_INTERVAL
            end
        end
    end

    if self.focus_active then
        self.focus_meter -= self.focus_drain_rate * frame_dt
        if self.focus_meter <= 0 then
            self.focus_meter = 0
            self.focus_active = false
            self._focus_reapply_timer = 0.0
            self:_apply_time_scale(MAX_TIME_SCALE)
            self:_push_feed("FOCUS", "", "DEPLETED", "focus", 2.5)
        else
            self._focus_reapply_timer -= frame_dt
            if self._focus_reapply_timer <= 0 or math.abs(self._applied_timescale - self.focus_time_scale) > 0.01 then
                self:_apply_time_scale(self.focus_time_scale)
                self._focus_reapply_timer = FOCUS_REAPPLY_INTERVAL
            end
        end
    else
        if self.focus_meter < 100.0 then
            self.focus_meter = math.min(100.0, self.focus_meter + self.focus_regen_rate * frame_dt)
        end
        if math.abs(self._applied_timescale - MAX_TIME_SCALE) > 0.001 then
            self:_apply_time_scale(MAX_TIME_SCALE)
        end
    end

    if #self.bots == 0 then
        self.alive_count = 0
        self.pending_spawns = 0
        return
    end

    self._bot_poll_timer -= frame_dt
    local check_alive_bots = self._bot_poll_timer <= 0.0
    if check_alive_bots then
        self._bot_poll_timer = 0.15 -- ~6.7 Hz alive-bot health/existence check
    end

    local alive = 0
    local pending = 0
    local direct_pending = 0
    for _, bot in ipairs(self.bots) do
        if bot.state == "spawning" then
            bot.spawn_elapsed += frame_dt
            local resolved = bot.pending_handle
            if resolved ~= nil and entity_exists(resolved) then
                bot.handle = resolved
                self._claimed_bot_handles[resolved] = true
                bot.state = "alive"
                if not bot.counted_handle then
                    bot.counted_handle = true
                    self._spawned_with_handle += 1
                end
                self:_arm_and_task_bot(bot, player_ped)
                alive += 1
            elseif bot.spawn_failed then
                bot.spawn_failed = false
                bot.model_idx = 1
                if self:_try_spawn_direct(bot) then
                    pending += 1
                end
            elseif bot.spawn_elapsed >= SPAWN_TIMEOUT_SEC then
                bot.state = "failed"
            else
                pending += 1
            end
        elseif bot.state == "loading_model" then
            bot.spawn_elapsed += frame_dt
            if bot.model_hash ~= nil then
                local ok_load, loaded = native_call("STREAMING::HAS_MODEL_LOADED", "u64->b", bot.model_hash)
                if ok_load and loaded == true then
                    local ok_create, req_id = native_call(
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
            end
        elseif bot.state == "alive" then
            if not check_alive_bots then
                alive += 1
            elseif not entity_exists(bot.handle) then
                self:_remove_bot_blip(bot)
                bot.state = "gone"
            else
                local is_dead = entity_dead(bot.handle)
                local b_hp = get_entity_health(bot.handle)
                if is_dead or (b_hp ~= nil and b_hp <= 0) then
                    self:_remove_bot_blip(bot)
                    local lx, ly, lz = get_entity_coords(bot.handle)
                    if lx ~= nil and ly ~= nil and lz ~= nil then
                        bot.last_pos = { x = lx, y = ly, z = lz }
                        self._last_kill_pos = bot.last_pos
                    end
                    bot.state = "dead"
                    self.bots_killed_count += 1
                    self.total_kills += 1
                    self:_add_cash(self.kill_reward)
                    self.focus_meter = math.min(100.0, self.focus_meter + self.focus_kill_bonus)
                    local kill_weapon = if self.active_weapon_name ~= "Unarmed"
                        then self.active_weapon_name
                        else "Weapon"
                    self:_push_feed("Jason", bot.name, kill_weapon, "kill", 5.5)
                else
                    alive += 1
                    -- Guard against bots dropping underground below player plane
                    if player_ped then
                        local bx, by, bz = get_entity_coords(bot.handle)
                        local _, _, pz = get_entity_coords(player_ped)
                        if bx ~= nil and by ~= nil and bz ~= nil and pz ~= nil and (pz - bz) > 5.0 then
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
                    bot.retask_timer -= 0.15
                    if bot.retask_timer <= 0 and player_ped and not player_dead then
                        native_call("TASK::TASK_COMBAT_PED", "h,h,u32,i32,i32,i32->", bot.handle, player_ped, 0, 16, 0, 0)
                        bot.retask_timer = BOT_RETASK_INTERVAL
                    end
                end
            end
        end
    end

    self.alive_count = alive
    self.pending_spawns = pending + direct_pending

    if self.phase == "active" then
        self.round_timer = math.max(0.0, self.round_timer - frame_dt)

        if player_dead then
            self.phase = "round_lost"
            if self.focus_active then
                self:set_focus(false)
            end
            self:_push_feed("COUNTER-TERRORISTS WIN", "", "JASON DOWN", "loss", 7.0)
        elseif alive == 0 and pending == 0 and direct_pending == 0 and self._spawned_with_handle > 0 and not self._wave_cleared_awarded then
            self.phase = "round_won"
            self._wave_cleared_awarded = true
            self.rounds_won += 1
            self:_add_cash(self.round_win_reward)
            self:_push_feed("TERRORISTS WIN - JASON CLEARS", "", "+$" .. tostring(self.round_win_reward), "win", 7.0)
            if self.bomb_fx_on_win and self._last_kill_pos ~= nil then
                self:_trigger_explosion(self._last_kill_pos, 2, 0.0, true, false, 0.15)
            end
        elseif alive == 0 and pending == 0 and direct_pending == 0 and self.bots_spawned_count > 0 and self._spawned_with_handle == 0 then
            self.phase = "spawn_error"
            self:_push_feed("SPAWN FAILED", "CHECK MODELS", self.spawn_backend, "loss", 6.0)
        elseif self.round_timer <= 0.0 then
            self.phase = "round_lost"
            if self.focus_active then
                self:set_focus(false)
            end
            self:_push_feed("TIME EXPIRED - CT WIN", "", "ROUND LOST", "loss", 7.0)
        end
    end
end

-- PURE read: ZERO native calls!
function Cs2Combat:get_hud_state()
    local owned_copy = {}
    for k, v in pairs(self.owned_slots) do
        if v == true then
            owned_copy[k] = true
        end
    end

    local feed_copy = {}
    for i, entry in ipairs(self.killfeed) do
        feed_copy[i] = {
            attacker = entry.attacker,
            victim = entry.victim,
            weapon = entry.weapon,
            kind = entry.kind,
            ttl = entry.ttl,
            max_ttl = entry.max_ttl,
            text = entry.text,
        }
    end

    return {
        phase = self.phase,
        round = self.round,
        rounds_won = self.rounds_won,
        round_timer = self.round_timer,
        alive_cts = self.alive_count,
        pending_cts = self.pending_spawns,
        total_cts = self.bots_spawned_count,
        kills_round = self.bots_killed_count,
        total_kills = self.total_kills,
        hp = self.player_hp,
        max_hp = self.player_max_hp,
        armor = self.armor,
        cash = self.cash,
        max_cash = self.max_cash,
        focus = self.focus_meter,
        focus_active = self.focus_active,
        time_scale = self._applied_timescale,
        is_jason = self.is_jason,
        active_weapon = self.active_weapon_name,
        active_weapon_hash = self.active_weapon_hash,
        active_slot = self.active_slot,
        buy_menu_open = self.buy_menu_open,
        weapons = Cs2Combat.WEAPONS,
        owned_slots = owned_copy,
        killfeed = feed_copy,
        last_notice = self.last_notice,
        spawn_backend = self.spawn_backend,
    }
end

return Cs2Combat
-- END_CS2_COMBAT_V1
