-- de_dust2: the official CS2 map (full detail, cs2_d2_* tiles) with CS2's own collision, plus bikes.
local Cs2Arena = {}
Cs2Arena.__index = Cs2Arena

Cs2Arena.VENUES = {
    gellhorn = { name = "Gellhorn Open Asphalt", x = -6711.5, y = 2320.0, fallback_z = 18.6 },
    boone = { name = "Boone Speedway", x = -3097.1, y = -3362.1, fallback_z = 16.0 },
    leaflinks = { name = "Leaf Links Golf", x = 577.8, y = 2486.7, fallback_z = 12.0 },
}

-- The anchor is the origin of the de_dust2 map frame: its lowest spawn floor is
-- at z = 0, so Ground-Flush rests the map on the venue's ground.
Cs2Arena.ELEVATED_Z_OFFSET = 32.0
Cs2Arena.FLUSH_Z_OFFSET = 0.05
Cs2Arena.PRIMARY_ANCHOR = {
    x = Cs2Arena.VENUES.gellhorn.x, y = Cs2Arena.VENUES.gellhorn.y,
    z = Cs2Arena.VENUES.gellhorn.fallback_z + Cs2Arena.ELEVATED_Z_OFFSET, heading = 0,
}
Cs2Arena.VCIA_ANCHOR = Cs2Arena.PRIMARY_ANCHOR

Cs2Arena.BIKES = {
    { model = "alvinov1", label = "Principe Burnished Alvino" },
    { model = "sfb1000", label = "Nagasaki SFB 1000" },
    { model = "sanchez", label = "Maibatsu Sanchez" },
    { model = "manchez", label = "Maibatsu Manchez" },
    { model = "lectro", label = "Principe Lectro" },
    { model = "cliffhanger", label = "Western Cliffhanger" },
    { model = "carbonrs", label = "Nagasaki Carbon RS" },
    { model = "double", label = "Dinka Double-T" },
}

-- The official CS2 de_dust2, cut into tiles (build_dust2_cs2.py writes cs2_dust2_map).
-- Metres in the map frame: CS2's own axes and scale, z = 0 at the lowest spawn floor.
-- Spawns, bombsites and callouts come from CS2's own entities; floors are measured
-- on CS2's collision mesh. The player is put 1 m above the floor.
local D2 = require("cs2_dust2_map")
Cs2Arena.LANDMARKS = {}
for _, lm in D2.landmarks do
    local heading = 0
    if lm.label == "T Spawn" then heading = D2.t_spawns[1][4] end
    if lm.label == "CT Spawn" then heading = D2.ct_spawns[1][4] end
    table.insert(Cs2Arena.LANDMARKS, { label = lm.label, x = lm.x, y = lm.y, z = lm.z, heading = heading })
end
local CT_POSITIONS = {}
for _, p in D2.ct_spawns do table.insert(CT_POSITIONS, { p[1], p[2], p[3] }) end
local T_POSITION = { x = D2.t_spawns[1][1], y = D2.t_spawns[1][2], z = D2.t_spawns[1][3] }
local LOCAL_BIKE_BAY = { x = D2.bike_bay[1], y = D2.bike_bay[2], z = D2.bike_bay[3] }
local MAP_HALF_X, MAP_HALF_Y, MAP_TOP = D2.half_x, D2.half_y, D2.top
local COVER_FALLBACK = {}
local MODEL_LABEL = {}
-- Every tile is placed at its own origin in the map frame; each carries its share
-- of CS2's world collision.
local LAYOUT = {}
for i, tile in D2.tiles do
    MODEL_LABEL[tile.model] = string.format("de_dust2 part %d/%d", i, #D2.tiles)
    table.insert(LAYOUT, { model = tile.model, x = tile.x, y = tile.y, z = 0, heading = 0 })
end

local INFLIGHT_MIN_SEP_SQ = 25
local BIKE_SEARCH_FLAGS = { 70, 71, 0 }
local PRUNE_INTERVAL_SEC = 3
local POLL_INTERVAL_SEC = 0.20
type Anchor = { x: number, y: number, z: number, heading: number }
type Vec3 = { x: number, y: number, z: number }

local function native_ready(): boolean
    if type(vise) ~= "table" or type(vise.native) ~= "table" then
        return false
    end
    if type(vise.native.available) ~= "function" then
        return false
    end
    local ok, avail = pcall(vise.native.available)
    return ok and avail == true
end

local function hash64(name: string): any
    if type(vise) ~= "table" or type(vise.mm3_64) ~= "function" then
        return nil
    end
    local ok, h = pcall(vise.mm3_64, name)
    if ok and h ~= nil then
        return h
    end
    return nil
end

local function is_valid_handle(h: any): boolean
    if type(h) ~= "string" or #h ~= 16 then
        return false
    end
    if type(vise) ~= "table" or type(vise.native) ~= "table" or type(vise.native.handle_valid) ~= "function" then
        return false
    end
    local ok, valid = pcall(vise.native.handle_valid, h)
    return ok and valid == true
end

local function does_entity_exist(h: any): boolean
    if not is_valid_handle(h) then
        return false
    end
    local ok, exists = pcall(vise.native.call, "ENTITY::DOES_ENTITY_EXIST", "h->b", h)
    return ok and exists == true
end

local function delete_entity(h: any): boolean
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
end

local function get_entity_coords(h: string): (number?, number?, number?)
    if not is_valid_handle(h) then
        return nil, nil, nil
    end
    local ok, a, b, c = pcall(vise.native.call, "ENTITY::GET_ENTITY_COORDS", "h,b->v3", h, false)
    if ok and type(a) == "number" and type(b) == "number" and type(c) == "number" then
        return a, b, c
    end
    return nil, nil, nil
end

local function get_entity_heading(h: string): number?
    if not is_valid_handle(h) then
        return nil
    end
    local ok, heading = pcall(vise.native.call, "ENTITY::GET_ENTITY_HEADING", "h->f32", h)
    if ok and type(heading) == "number" then
        return heading
    end
    return nil
end

local function check_model_valid(h64: any): boolean
    if h64 == nil then
        return false
    end
    local ok, valid = pcall(vise.native.call, "STREAMING::IS_MODEL_VALID", "u64->b", h64)
    return ok and valid == true
end

local function probe_world_ground_z(wx: number, wy: number, hint_z: number): (boolean, number)
    if not native_ready() then
        return false, hint_z
    end
    pcall(vise.native.call, "STREAMING::REQUEST_COLLISION_AT_COORD", "v3->", wx, wy, hint_z)
    local out_z = buffer.create(4)
    local out_norm = buffer.create(16)
    for _, probe_h in ipairs({ hint_z + 40.0, hint_z + 12.0, 90.0, 45.0 }) do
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
            if type(gz) == "number" and gz == gz and gz > -50.0 and gz < 500.0 then
                return true, gz
            end
        end
    end
    return false, hint_z
end

local function local_to_world(anchor: Anchor, lx: number, ly: number, lz: number): Vec3
    local c = math.cos(anchor.heading)
    local s = math.sin(anchor.heading)
    return {
        x = anchor.x + lx * c - ly * s,
        y = anchor.y + lx * s + ly * c,
        z = anchor.z + lz,
    }
end

local function dist_sq(x1, y1, z1, x2, y2, z2)
    return (x1-x2)^2 + (y1-y2)^2 + (z1-z2)^2
end

function Cs2Arena.new(opts)
    opts = opts or {}
    return setmetatable({
        _log = opts.log, _anchor = opts.anchor or Cs2Arena.PRIMARY_ANCHOR,
        _props = {}, _pending_props = {}, _bikes = {}, _pending_bikes = {},
        _retired = {}, _retire_timer = 0, _known_handles = {}, _model_refs = {},
        _max_spawns_per_tick = 2, _timeout_sec = 60, _max_bikes = 6, _poll_radius = 4.5,
        _spawn_bikes_at_bay = false, _bike_index = 0, _landmark_index = 1,
        _current_bike_label = Cs2Arena.BIKES[1].label, _current_landmark = "T Spawn",
        _deployed = false, _building = false, _prune_timer = 0, _status = "Idle [M]",
    }, Cs2Arena)
end

function Cs2Arena:_emit(msg: string)
    if self._log ~= nil then
        pcall(self._log, msg)
    end
end

function Cs2Arena:_acquire_model_ref(model: string, h64: any)
    local entry = self._model_refs[model]
    if entry ~= nil then
        entry.count += 1
    else
        self._model_refs[model] = { count = 1, hash = h64 }
    end
end

function Cs2Arena:_release_model_ref(model: string)
    local entry = self._model_refs[model]
    if entry == nil then
        return
    end
    entry.count -= 1
    if entry.count <= 0 then
        self._model_refs[model] = nil
        if native_ready() then
            pcall(vise.native.call, "STREAMING::SET_MODEL_AS_NO_LONGER_NEEDED", "u64->", entry.hash)
        end
    end
end

function Cs2Arena:_has_nearby_polling(queue: { any }, model: string, x: number, y: number, z: number): boolean
    for _, item in ipairs(queue) do
        if item.state == "polling" and item.model == model then
            if dist_sq(item.x, item.y, item.z, x, y, z) < INFLIGHT_MIN_SEP_SQ then
                return true
            end
        end
    end
    return false
end

-- Some stock walls have a pivot below the bounding box centre. Allow a vertical
-- spawn offset at the isolated staging point, but require a close horizontal match.
local function find_answer(item)
    -- Textured pieces carry no collision of their own: the game does not find
    -- them within a small radius, so a wide search follows (x/y must still match).
    for _, try in {{true, 32.0}, {false, 32.0}, {false, 400.0}} do
        local mission, radius = try[1], try[2]
        local ok, h = pcall(vise.native.call, "OBJECT::GET_CLOSEST_OBJECT_OF_TYPE", "v3,f32,u64,u64,b->h",
            item.x, item.y, item.ask_z, radius, item.hash, 0, mission)
        if ok and is_valid_handle(h) and does_entity_exist(h) then
            local x, y, z = get_entity_coords(h)
            -- Big pieces come up with their lowest point at the asked height, so their
            -- origin can be metres above it: match on x/y, place_piece sets the height.
            -- (skybox pieces are over 100 m tall: their origin can be far from the asked height)
            if x and (x-item.x)^2 + (y-item.y)^2 <= 0.20^2 and math.abs(z-item.ask_z) <= 300 then
                return h
            end
        end
    end
    return nil
end

function Cs2Arena:clear_layout()
    for _, item in self._pending_props do
        if item.state == "polling" then
            item.age = 0
            table.insert(self._retired, item)
        end
        self:_release_model_ref(item.model)
    end
    for _, p in self._props do
        delete_entity(p.handle)
        self._known_handles[p.handle] = nil
    end
    self._props, self._pending_props = {}, {}
    self._building, self._deployed = false, false
    if self._txd and self._txd.requested then
        pcall(vise.native.call, "TXD::SET_STREAMED_TXD_AS_NO_LONGER_NEEDED", "u64->", self._txd.hash)
    end
    self._txd = nil
end

function Cs2Arena:abort_build(reason)
    self:clear_layout()
    self._failure, self._status = reason, reason
end

function Cs2Arena:deploy(x, y, z, heading)
    if not native_ready() then return false, "Natives unavailable" end
    self:clear_layout()
    self._anchor = {x = x, y = y, z = z, heading = heading or 0}
    self._failure = nil
    self._skipped = 0
    local models = {}
    local substitutions = {}
    for _, spec in LAYOUT do
        if models[spec.model] == nil then
            local hash = hash64(spec.model)
            if not hash or not check_model_valid(hash) then
                local alternate = COVER_FALLBACK[spec.model]
                hash = if alternate then hash64(alternate) else nil
                if not hash or not check_model_valid(hash) then
                    self._failure = "Missing " .. MODEL_LABEL[spec.model]
                    self._status = self._failure
                    self:_emit(self._status .. " (" .. spec.model .. ")")
                    return false, self._status
                end
                substitutions[spec.model] = alternate
                self:_emit("Using " .. alternate .. " for unavailable " .. spec.model)
            end
            models[spec.model] = hash
        end
    end
    for _, spec in LAYOUT do
        local hash = models[spec.model]
        local model = substitutions[spec.model] or spec.model
        local pos = local_to_world(self._anchor, spec.x, spec.y, spec.z)
        local ask_z = pos.z + 6
        -- A cancelled request can answer later. Give the new request a different origin.
        for _, old in self._retired do
            if math.abs(old.x-pos.x) < 0.4 and math.abs(old.y-pos.y) < 0.4 then
                ask_z = math.max(ask_z, old.ask_z + 4)
            end
        end
        self:_acquire_model_ref(model, hash)
        table.insert(self._pending_props, { model = model, hash = hash, x = pos.x, y = pos.y,
            z = pos.z, ask_z = ask_z, heading = self._anchor.heading + spec.heading,
            state = "streaming", age = 0, poll_timer = 0 })
    end
    -- Pieces are requested one at a time in _tick_props (the full map is ~137 MB):
    -- asking for every piece at once stalled the game.
    -- The map's textures are in their own dictionary (mods/stream/addon/<txd>.ztd).
    -- It loads before the first piece, so the pieces find their textures.
    self._txd = nil
    if type(D2.txd) == "string" then
        local h = hash64(D2.txd)
        if h then
            self._txd = { name = D2.txd, hash = h, age = 0, requested = false, done = false }
        end
    end
    pcall(vise.native.call, "STREAMING::REQUEST_COLLISION_AT_COORD", "v3->", x, y, z)
    self._building = true
    self._status = "Loading de_dust2"
    self:_emit(string.format("Loading de_dust2 at (%.1f, %.1f, %.1f)", x, y, z))
    return true, self._status
end

function Cs2Arena:is_deployed()
    return self._deployed
end

function Cs2Arena:get_anchor()
    return self._anchor
end

function Cs2Arena:is_inside_map(wx, wy)
    local a = self._anchor
    local dx, dy = wx - a.x, wy - a.y
    local c, s = math.cos(a.heading), math.sin(a.heading)
    return math.abs(dx*c + dy*s) <= MAP_HALF_X and math.abs(dy*c - dx*s) <= MAP_HALF_Y
end

function Cs2Arena:map_top()
    return MAP_TOP
end

function Cs2Arena:map_half()
    return MAP_HALF_X, MAP_HALF_Y
end

function Cs2Arena:warp_to_landmark(entity, index)
    if not self._deployed or not does_entity_exist(entity) then return false, "Arena or player unavailable" end
    local idx = (index-1) % #Cs2Arena.LANDMARKS + 1
    local lm = Cs2Arena.LANDMARKS[idx]
    local wp = local_to_world(self._anchor, lm.x, lm.y, lm.z + 1.0)
    pcall(vise.native.call, "STREAMING::REQUEST_COLLISION_AT_COORD", "v3->", wp.x, wp.y, wp.z)
    local ok = pcall(vise.native.call, "ENTITY::SET_ENTITY_COORDS_NO_OFFSET", "h,v3,b,b,b,f32->",
        entity, wp.x, wp.y, wp.z, false, false, false, 0.0)
    if not ok then return false, "Warp failed" end
    pcall(vise.native.call, "ENTITY::SET_ENTITY_HEADING", "h,f32->", entity, self._anchor.heading + lm.heading)
    self._landmark_index, self._current_landmark = idx, lm.label
    self._status = lm.label
    self:_emit("Arrived at " .. lm.label)
    return true, self._status
end

function Cs2Arena:warp_to_next_landmark(entity)
    return self:warp_to_landmark(entity, self._landmark_index + 1)
end

function Cs2Arena:cycle_and_spawn_bike(ped: any): (boolean, string)
    if not native_ready() then
        self._status = "Natives unavailable"
        return false, self._status
    end

    local total_bikes = #Cs2Arena.BIKES
    self._bike_index = (self._bike_index % total_bikes) + 1
    local entry = Cs2Arena.BIKES[self._bike_index]
    self._current_bike_label = entry.label

    local bhash = hash64(entry.model)
    if bhash == nil or not check_model_valid(bhash) then
        self._status = "Invalid bike: " .. entry.model
        return false, self._status
    end

    while (#self._bikes + #self._pending_bikes) >= self._max_bikes and #self._bikes > 0 do
        local oldest = table.remove(self._bikes, 1)
        if oldest ~= nil then
            delete_entity(oldest.handle)
            self._known_handles[oldest.handle] = nil
        end
    end

    local ped_valid = does_entity_exist(ped)
    local sx, sy, sz, sh = self._anchor.x, self._anchor.y, self._anchor.z + 5.5, self._anchor.heading

    if not self._deployed and ped_valid then
        local px, py, pz = get_entity_coords(ped)
        local ph = get_entity_heading(ped)
        if px ~= nil and py ~= nil and pz ~= nil then
            sh = if ph ~= nil then ph else self._anchor.heading
            sx = px - math.sin(sh) * 2.5
            sy = py + math.cos(sh) * 2.5
            local hit, gz = probe_world_ground_z(sx, sy, pz)
            sz = if hit and math.abs(gz - pz) <= 4.0 then gz + 0.35 else pz + 0.35
        end
    else
        local bay = local_to_world(self._anchor, LOCAL_BIKE_BAY.x, LOCAL_BIKE_BAY.y, LOCAL_BIKE_BAY.z + 0.5)
        sx, sy, sz, sh = bay.x, bay.y, bay.z, self._anchor.heading
    end

    pcall(vise.native.call, "STREAMING::REQUEST_COLLISION_AT_COORD", "v3->", sx, sy, sz)
    self:_acquire_model_ref(entry.model, bhash)
    table.insert(self._pending_bikes, {
        model = entry.model,
        label = entry.label,
        hash = bhash,
        x = sx,
        y = sy,
        z = sz,
        heading = sh,
        ped = if ped_valid then ped else nil,
        state = "streaming",
        age = 0.0,
        poll_timer = 0.0,
        requested = false,
        retries = 0,
    })

    self._status = "Spawning " .. entry.label
    return true, self._status
end

function Cs2Arena:clear_bikes(): number
    for _, item in ipairs(self._pending_bikes) do
        self:_release_model_ref(item.model)
    end
    self._pending_bikes = {}

    local deleted = 0
    for _, entry in ipairs(self._bikes) do
        if delete_entity(entry.handle) then
            deleted += 1
        end
        self._known_handles[entry.handle] = nil
    end
    self._bikes = {}
    self._status = string.format("Cleared %d bike(s)", deleted)
    return deleted
end

function Cs2Arena:cleanup()
    self:clear_layout()
    self:clear_bikes()
    self._status = "Idle [M]"
    self._failure = nil
end

function Cs2Arena:_replace_cover(model, reason)
    local alternate = COVER_FALLBACK[model]
    local hash = if alternate then hash64(alternate) else nil
    if not hash or not check_model_valid(hash) then return false end
    for _, item in self._pending_props do
        if item.model == model and (item.state == "polling" or item.state == "streaming") then
            if item.state == "polling" then
                local old = table.clone(item)
                old.age = 0
                table.insert(self._retired, old)
            end
            self:_acquire_model_ref(alternate, hash)
            self:_release_model_ref(model)
            item.model, item.hash = alternate, hash
            item.state, item.age, item.poll_timer = "streaming", 0, 0
        end
    end
    pcall(vise.native.call, "STREAMING::REQUEST_MODEL", "u64->", hash)
    self:_emit(string.format("%s: using %s for remaining %s pieces", reason, alternate, model))
    return true
end

local function place_piece(h, item)
    local call = vise.native.call
    local held = pcall(call, "ENTITY::SET_ENTITY_AS_MISSION_ENTITY", "h,b,b->", h, true, true)
    local frozen = pcall(call, "ENTITY::FREEZE_ENTITY_POSITION", "h,b->", h, true)
    local placed = pcall(call, "ENTITY::SET_ENTITY_COORDS_NO_OFFSET", "h,v3,b,b,b,f32->",
        h, item.x, item.y, item.z, false, false, false, 0.0)
    local turned = pcall(call, "ENTITY::SET_ENTITY_HEADING", "h,f32->", h, item.heading)
    local solid = pcall(call, "ENTITY::SET_ENTITY_COLLISION", "h,b,b,b->", h, true, true, false)
    local visible = pcall(call, "ENTITY::SET_ENTITY_VISIBLE", "h,b->", h, true)
    pcall(call, "ENTITY::RESET_ENTITY_ALPHA", "h->", h)
    return held and frozen and placed and turned and solid and visible
end

function Cs2Arena:_tick_txd(dt: number)
    local t = self._txd
    t.age += dt
    if not t.requested then
        t.requested = true
        local ok_e, exists = pcall(vise.native.call, "TXD::DOES_STREAMED_TXD_EXIST", "u64->b", t.hash)
        vise.log(string.format("[cs2_arena] Texture dictionary %s: registered=%s", t.name, tostring(ok_e and exists)))
        pcall(vise.native.call, "TXD::REQUEST_STREAMED_TXD", "u64->", t.hash)
        self._status = "Loading de_dust2 textures"
    end
    local ok, loaded = pcall(vise.native.call, "TXD::HAS_STREAMED_TXD_LOADED", "u64->b", t.hash)
    if ok and loaded == true then
        t.done, t.loaded = true, true
        vise.log(string.format("[cs2_arena] Texture dictionary %s loaded after %.1fs", t.name, t.age))
        self._status = "Loading de_dust2"
    elseif t.age >= 15 then
        t.done = true
        vise.log(string.format("[cs2_arena] Texture dictionary %s did not load in 15s (call ok=%s); building without it",
            t.name, tostring(ok)))
        self._status = "Loading de_dust2"
    end
end

function Cs2Arena:_tick_props(dt, budget)
    -- Limit the number of asynchronous creates in flight. Time spent waiting
    -- for an earlier piece does not count against the next piece's timeout.
    local i = 1
    while i <= #self._pending_props and i <= 1 do
        local item = self._pending_props[i]
        item.age += dt
        item.poll_timer -= dt
        local failure = nil
        local remove = false
        local can_replace = COVER_FALLBACK[item.model] and (item.state == "polling" or item.state == "streaming")
        if can_replace and item.age >= 4 and self:_replace_cover(item.model, "Cover request stalled") then
            continue
        elseif item.age >= self._timeout_sec and (item.state == "polling" or item.state == "streaming") then
            local label = MODEL_LABEL[item.model] or item.model
            if not item.retried then
                item.retried = true
                vise.log(string.format("[cs2_arena] %s still not there after %ds (%s): asking again", label, self._timeout_sec, item.state))
                item.state, item.age, item.requested = "streaming", 0, false
                item.ask_z += 3
            else
                vise.log(string.format("[cs2_arena] Skipped %s (%s): the game never made it", label, item.model))
                self._skipped = (self._skipped or 0) + 1
                self:_release_model_ref(item.model)
                remove = true
            end
        elseif item.age >= self._timeout_sec then
            failure = "Timeout " .. MODEL_LABEL[item.model] .. " (" .. item.state .. ")"
        elseif item.poll_timer <= 0 then
            item.poll_timer = POLL_INTERVAL_SEC
            if item.state == "placed" then
                local x, y, z = get_entity_coords(item.handle)
                if x and dist_sq(x,y,z,item.x,item.y,item.z) < 0.3^2 then
                    self:_release_model_ref(item.model)
                    remove = true
                end
            elseif item.state == "polling" then
                if item.age > 12 and not item.diag then
                    item.diag = true
                    local ok, far = pcall(vise.native.call, "OBJECT::GET_CLOSEST_OBJECT_OF_TYPE", "v3,f32,u64,u64,b->h",
                        item.x, item.y, item.ask_z, 400.0, item.hash, 0, false)
                    if ok and is_valid_handle(far) and does_entity_exist(far) then
                        local fx, fy, fz = get_entity_coords(far)
                        vise.log(string.format("[cs2_arena] %s: nearest one is at (%.2f, %.2f, %.2f), asked for (%.2f, %.2f, %.2f)",
                            item.model, fx or 0, fy or 0, fz or 0, item.x, item.y, item.ask_z))
                    else
                        vise.log(string.format("[cs2_arena] %s: no object of this model within 400 m yet", item.model))
                    end
                end
                local h = find_answer(item)
                if h and not self._known_handles[h] then
                    self._known_handles[h] = true
                    table.insert(self._props, { handle = h, model = item.model })
                    item.state = "claimed"
                    if place_piece(h, item) then
                        item.state, item.handle = "placed", h
                        item.age = 0
                        vise.log(string.format("[cs2_arena] Placed %s (%s)", MODEL_LABEL[item.model] or item.model, item.model))
                    else
                        failure = "Placement failed " .. item.model
                    end
                end
            elseif budget.left > 0 then
                if not item.requested then
                    item.requested = true
                    vise.log(string.format("[cs2_arena] Streaming %s (%s)", MODEL_LABEL[item.model] or item.model, item.model))
                    pcall(vise.native.call, "STREAMING::REQUEST_MODEL", "u64->", item.hash)
                end
                local ok, loaded = pcall(vise.native.call, "STREAMING::HAS_MODEL_LOADED", "u64->b", item.hash)
                if ok and loaded then
                    local left = find_answer(item)
                    if left and not self._known_handles[left] then
                        -- a piece left over from an earlier build that stopped half way
                        -- (map pieces have models of their own): take it away, make it again
                        delete_entity(left)
                        vise.log(string.format("[cs2_arena] %s: removed a leftover from an earlier build", item.model))
                    elseif left then
                        failure = "Spawn point occupied"
                    else
                        local sent, accepted = pcall(vise.native.call, "VISE::_CREATE_OBJECT", "u64,v3,b->i32",
                            item.hash, item.x, item.y, item.ask_z, false)
                        budget.left -= 1
                        if sent and type(accepted) == "number" and accepted > 0 then
                            item.state, item.age = "polling", 0
                        end
                    end
                end
            end
        end
        if failure then
            self:_emit(string.format("%s at (%.2f, %.2f, %.2f), %d/%d confirmed",
                failure, item.x, item.y, item.z, #LAYOUT - #self._pending_props, #LAYOUT))
            self:abort_build(failure)
            return
        end
        if remove then table.remove(self._pending_props, i) else i += 1 end
    end
    if #self._pending_props == 0 then
        self._building, self._deployed = false, true
        self._status = "de_dust2 ready"
        if (self._skipped or 0) > 0 then
            self:_emit(string.format("Ready: de_dust2 placed, %d of %d parts missing (see vise.log)", self._skipped, #LAYOUT))
        else
            self:_emit("Ready: de_dust2 placed with its own collision")
        end
    else
        self._status = string.format("Building %d/%d - %s", #LAYOUT - #self._pending_props,
            #LAYOUT, MODEL_LABEL[self._pending_props[1].model])
    end
end

function Cs2Arena:_tick_bikes(dt: number, budget: { left: number })
    local radius = math.max(10.0, self._poll_radius)

    local i = 1
    while i <= #self._pending_bikes do
        local item = self._pending_bikes[i]
        item.age += dt
        local remove = false

        if item.age >= self._timeout_sec then
            self:_release_model_ref(item.model)
            self._status = "Bike timeout: " .. item.label
            remove = true
        elseif item.state == "streaming" then
            if not item.requested then
                pcall(vise.native.call, "STREAMING::REQUEST_MODEL", "u64->", item.hash)
                item.requested = true
            end
            local ok_load, loaded = pcall(vise.native.call, "STREAMING::HAS_MODEL_LOADED", "u64->b", item.hash)
            if ok_load and loaded == true and budget.left > 0 then
                if not self:_has_nearby_polling(self._pending_bikes, item.model, item.x, item.y, item.z) then
                    pcall(vise.native.call, "STREAMING::REQUEST_COLLISION_AT_COORD", "v3->", item.x, item.y, item.z)
                    local ok_spawn, accepted = pcall(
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
                        budget.left -= 1
                    else
                        item.retries += 1
                        if item.retries >= 3 then
                            self:_release_model_ref(item.model)
                            self._status = "Bike create failed: " .. item.label
                            remove = true
                        end
                    end
                end
            end
        elseif item.state == "polling" then
            item.poll_timer -= dt
            if item.poll_timer <= 0.0 then
                item.poll_timer = POLL_INTERVAL_SEC
                local found_handle: string? = nil
                for _, flag in ipairs(BIKE_SEARCH_FLAGS) do
                    local ok_veh, h = pcall(
                        vise.native.call,
                        "VEHICLE::GET_CLOSEST_VEHICLE",
                        "v3,f32,u64,i32->h",
                        item.x,
                        item.y,
                        item.z,
                        radius,
                        item.hash,
                        flag
                    )
                    if ok_veh and is_valid_handle(h) and not self._known_handles[h] and does_entity_exist(h) then
                        found_handle = h
                        break
                    end
                end

                if found_handle ~= nil then
                    -- Worker 2 bike unfreeze invariant: ALWAYS explicitly unfreeze bike & ped!
                    pcall(vise.native.call, "ENTITY::FREEZE_ENTITY_POSITION", "h,b->", found_handle, false)
                    pcall(vise.native.call, "ENTITY::SET_ENTITY_HEADING", "h,f32->", found_handle, item.heading)
                    if not self._deployed then
                        pcall(vise.native.call, "VEHICLE::SET_VEHICLE_ON_GROUND_PROPERLY", "h,b,i32,b->b", found_handle, true, 0, true)
                    end
                    pcall(vise.native.call, "VEHICLE::SET_VEHICLE_FIXED", "h->", found_handle)
                    pcall(vise.native.call, "VEHICLE::SET_VEHICLE_DIRT_LEVEL", "h,f32->", found_handle, 0.0)
                    pcall(vise.native.call, "VEHICLE::SET_VEHICLE_ENGINE_HEALTH", "h,f32->", found_handle, 1.0)
                    pcall(vise.native.call, "VEHICLE::SET_VEHICLE_BODY_HEALTH", "h,f32->", found_handle, 1.0)
                    pcall(vise.native.call, "VEHICLE::SET_VEHICLE_ENGINE_ON", "h,b,b,b->", found_handle, true, true, false)

                    if item.ped ~= nil and does_entity_exist(item.ped) then
                        pcall(vise.native.call, "ENTITY::FREEZE_ENTITY_POSITION", "h,b->", item.ped, false)
                        pcall(vise.native.call, "PED::SET_PED_INTO_VEHICLE", "h,h,i32->", item.ped, found_handle, -1)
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
            end
        end

        if remove then
            table.remove(self._pending_bikes, i)
        else
            i += 1
        end
    end
end

function Cs2Arena:_prune_dead_entities()
    local i = 1
    while i <= #self._props do
        local entry = self._props[i]
        if not does_entity_exist(entry.handle) then
            self._known_handles[entry.handle] = nil
            table.remove(self._props, i)
        else
            i += 1
        end
    end
    local j = 1
    while j <= #self._bikes do
        local entry = self._bikes[j]
        if not does_entity_exist(entry.handle) then
            self._known_handles[entry.handle] = nil
            table.remove(self._bikes, j)
        else
            j += 1
        end
    end
end

function Cs2Arena:tick(dt: number)
    if not native_ready() then
        return
    end
    local step = if type(dt) == "number" and dt >= 0 then math.min(dt, 0.5) else 0.016
    if #self._retired > 0 then
        self._retire_timer -= step
        if self._retire_timer <= 0 then
            self._retire_timer = 0.25
            for i = #self._retired, 1, -1 do
                local old = self._retired[i]
                old.age += 0.25
                local h = find_answer(old)
                if h then delete_entity(h) end
                if h or old.age >= 300 then table.remove(self._retired, i) end
            end
        end
    end
    local budget = { left = self._max_spawns_per_tick }
    if self._txd and not self._txd.done then
        self:_tick_txd(step)
    elseif #self._pending_props > 0 then
        self:_tick_props(step, budget)
    end
    if #self._pending_bikes > 0 then
        self:_tick_bikes(step, budget)
    end
    if #self._props > 0 or #self._bikes > 0 then
        self._prune_timer += step
        if self._prune_timer >= PRUNE_INTERVAL_SEC then
            self._prune_timer = 0.0
            self:_prune_dead_entities()
            if self._deployed and #self._props ~= #LAYOUT - (self._skipped or 0) then
                self._deployed = false
                self._status = "Arena piece lost"
                self:_emit(self._status)
            end
        end
    end
end

function Cs2Arena:get_spawn_points()
    local function point(x,y,z) return local_to_world(self._anchor,x,y,z+0.9) end
    local ct = {}
    for _, pos in CT_POSITIONS do table.insert(ct, point(pos[1],pos[2],pos[3])) end
    return { t_spawn = point(T_POSITION.x,T_POSITION.y,T_POSITION.z), ct_spawns = ct,
        site_a = point(D2.site_a[1],D2.site_a[2],D2.site_a[3]), site_b = point(D2.site_b[1],D2.site_b[2],D2.site_b[3]),
        bike_bay = point(LOCAL_BIKE_BAY.x,LOCAL_BIKE_BAY.y,LOCAL_BIKE_BAY.z) }
end

function Cs2Arena:get_state()
    return {
        deployed = self._deployed, building = self._building, active_props = #self._props,
        pending_props = #self._pending_props, active_bikes = #self._bikes,
        current_bike_label = self._current_bike_label, current_landmark = self._current_landmark,
        anchor = self._anchor, status = self._status, failure = self._failure,
    }
end

return Cs2Arena
