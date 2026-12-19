-- scripts/lib/cs2_hud.luau
-- Pure render-thread CS2 Dust 2 x GTA VI HUD (vise.ui.* ONLY — ZERO native calls)
-- Updated for Roam-First workflow with zero-conflict laptop keybinds.

local Cs2Hud = {}

local FALLBACK_WEAPONS = {
    { slot = 1, name = "Kalinga .50 (Deagle)", price = 700, category = "Pistol", kind = "weapon" },
    { slot = 2, name = "PD-90 SMG (P90)", price = 2350, category = "SMG", kind = "weapon" },
    { slot = 3, name = "Combat Shotgun", price = 2000, category = "Heavy", kind = "weapon" },
    { slot = 4, name = "Kozlov KZ-59 (AK-47)", price = 2700, category = "Rifle", kind = "weapon" },
    { slot = 5, name = "Carbine Rifle (M4)", price = 3100, category = "Rifle", kind = "weapon" },
    { slot = 6, name = "Heavy Sniper (AWP)", price = 4750, category = "Sniper", kind = "weapon" },
    { slot = 7, name = "Frag Grenade (HE)", price = 300, category = "Utility", kind = "utility" },
    { slot = 8, name = "Flash + Molotov", price = 600, category = "Utility", kind = "utility" },
    { slot = 9, name = "C4 + Armor + Focus", price = 600, category = "Gear", kind = "kit" },
}

local KEYBIND_TEXT = "PS5 L1:[Up]Arena [R]Spot [L]Bike [Dn]Wave | R1:[Up]Focus [R]Buy [Tri]Gun [Sq]CS2move [Dn]Clear"

local function clamp01(v: number): number
    if type(v) ~= "number" or v ~= v then
        return 0.0
    end
    if v < 0.0 then
        return 0.0
    elseif v > 1.0 then
        return 1.0
    end
    return v
end

local function format_timer(sec: any): string
    local n = tonumber(sec) or 0
    if n < 0 then
        n = 0
    end
    local total = math.ceil(n)
    local mins = math.floor(total / 60)
    local secs = total % 60
    return string.format("%02d:%02d", mins, secs)
end

local function format_cash(amount: any): string
    local n = math.floor(tonumber(amount) or 0)
    local s = tostring(math.abs(n))
    local out = string.reverse(s):gsub("(%d%d%d)", "%1,")
    out = string.reverse(out)
    if string.sub(out, 1, 1) == "," then
        out = string.sub(out, 2)
    end
    if n < 0 then
        return "-$" .. out
    end
    return "$" .. out
end

local function truncate(text: string, max_chars: number): string
    if #text <= max_chars then
        return text
    end
    if max_chars <= 3 then
        return string.sub(text, 1, max_chars)
    end
    return string.sub(text, 1, max_chars - 2) .. ".."
end

local function resolve_arena_info(arena_state: any): (boolean, string, boolean, string)
    if type(arena_state) ~= "table" then
        return false, "YARD: IDLE [M]", false, "[U] Bike: Ready"
    end

    local loaded = arena_state.deployed == true
    local prop_count = if type(arena_state.active_props) == "number" then arena_state.active_props else 0
    local arena_text
    if type(arena_state.status) == "string" and arena_state.status ~= "" then
        arena_text = "YARD: " .. arena_state.status
    elseif loaded then
        arena_text = string.format("YARD: LIVE (%d)", prop_count)
    else
        arena_text = "YARD: OFF [M]"
    end

    local bike_count = if type(arena_state.active_bikes) == "number" then arena_state.active_bikes else 0
    local bike_active = bike_count > 0
    local bike_text
    if type(arena_state.current_bike_label) == "string" and arena_state.current_bike_label ~= "" then
        bike_text = "[U] " .. arena_state.current_bike_label
    elseif bike_active then
        bike_text = string.format("[U] Bikes: %d", bike_count)
    else
        bike_text = "[U] Bike"
    end

    return loaded, arena_text, bike_active, bike_text
end

local function kind_accent(kind: string?): (number, number, number)
    if kind == "win" then
        return 0.25, 0.90, 0.45
    elseif kind == "loss" then
        return 0.95, 0.30, 0.30
    elseif kind == "focus" then
        return 0.72, 0.38, 1.00
    elseif kind == "buy" then
        return 0.28, 0.85, 0.82
    elseif kind == "info" then
        return 0.50, 0.72, 0.96
    end
    return 1.00, 0.70, 0.18
end

function Cs2Hud.render(hud_state: any, arena_state: any, opts: any?)
    if type(vise) ~= "table" or type(vise.ui) ~= "table" then
        return
    end
    local ui = vise.ui
    local raw_rect = ui.draw_rect
    local raw_text = ui.draw_text
    local raw_line = ui.draw_line

    local function rect(x: number, y: number, w: number, h: number, r: number, g: number, b: number, a: number)
        if type(raw_rect) ~= "function" or w <= 0 or h <= 0 then
            return
        end
        pcall(raw_rect, x, y, w, h, clamp01(r), clamp01(g), clamp01(b), clamp01(a))
    end

    local function rect_outline(x: number, y: number, w: number, h: number, t: number, r: number, g: number, b: number, a: number)
        rect(x, y, w, t, r, g, b, a)
        rect(x, y + h - t, w, t, r, g, b, a)
        rect(x, y + t, t, h - t * 2, r, g, b, a)
        rect(x + w - t, y + t, t, h - t * 2, r, g, b, a)
    end

    local function text(x: number, y: number, str: string, r: number, g: number, b: number, a: number)
        if type(raw_text) ~= "function" or str == "" then
            return
        end
        pcall(raw_text, x, y, str, clamp01(r), clamp01(g), clamp01(b), clamp01(a))
    end

    local function line(x1: number, y1: number, x2: number, y2: number, r: number, g: number, b: number, a: number, thickness: number)
        if type(raw_line) ~= "function" then
            return
        end
        pcall(raw_line, x1, y1, x2, y2, clamp01(r), clamp01(g), clamp01(b), clamp01(a), thickness)
    end

    local cfg = if type(opts) == "table" then opts else {}
    local vp_w, vp_h = nil, nil
    if type(ui.viewport_size) == "function" then
        local ok_vp, w_val, h_val = pcall(ui.viewport_size)
        if ok_vp and type(w_val) == "number" and w_val >= 640 and type(h_val) == "number" and h_val >= 480 then
            vp_w, vp_h = math.floor(w_val), math.floor(h_val)
        end
    end
    local sw = vp_w or (if type(cfg.screen_w) == "number" and cfg.screen_w >= 640 then math.floor(cfg.screen_w) else 1920)
    local sh = vp_h or (if type(cfg.screen_h) == "number" and cfg.screen_h >= 480 then math.floor(cfg.screen_h) else 1080)
    local cx = math.floor(sw * 0.5)
    local cy = math.floor(sh * 0.5)
    local pad = math.max(16, math.min(28, math.floor(sw * 0.015)))

    local roam_mode = cfg.roam_mode == true

    local st = if type(hud_state) == "table" then hud_state else {}
    local phase = if type(st.phase) == "string" then st.phase else "idle"
    local round_num = tonumber(st.round) or 0
    local round_timer = tonumber(st.round_timer) or 115.0
    local alive_cts = math.floor(tonumber(st.alive_cts) or 0)
    local pending_cts = math.floor(tonumber(st.pending_cts) or 0)
    local hp = math.max(0, math.floor(tonumber(st.hp) or 0))
    local max_hp = math.max(100, math.floor(tonumber(st.max_hp) or 200))
    local armor = math.clamp(math.floor(tonumber(st.armor) or 0), 0, 100)
    local cash = math.floor(tonumber(st.cash) or 0)
    local focus = math.clamp(tonumber(st.focus) or 0, 0, 100)
    local focus_active = st.focus_active == true
    local active_weapon = if type(st.active_weapon) == "string" and st.active_weapon ~= ""
        then st.active_weapon
        else "Unarmed"
    local kills_round = math.floor(tonumber(st.kills_round) or 0)
    local buy_menu_open = st.buy_menu_open == true
    local owned_slots = if type(st.owned_slots) == "table" then st.owned_slots else {}
    local weapons = if type(st.weapons) == "table" and #st.weapons > 0 then st.weapons else FALLBACK_WEAPONS
    local killfeed = if type(st.killfeed) == "table" then st.killfeed else {}

    local arena_live, arena_text, bike_active, bike_text = resolve_arena_info(arena_state)

    -- 1. Focus Slow-Mo Purple Vignette Border
    if focus_active then
        local t1 = 4
        local t2 = 14
        rect(0, 0, sw, t1, 0.72, 0.25, 1.0, 0.62)
        rect(0, sh - t1, sw, t1, 0.72, 0.25, 1.0, 0.62)
        rect(0, t1, t1, sh - t1 * 2, 0.72, 0.25, 1.0, 0.62)
        rect(sw - t1, t1, t1, sh - t1 * 2, 0.72, 0.25, 1.0, 0.62)
        rect(t1, t1, sw - t1 * 2, t2, 0.56, 0.16, 0.90, 0.22)
        rect(t1, sh - t1 - t2, sw - t1 * 2, t2, 0.56, 0.16, 0.90, 0.22)
        rect(t1, t1 + t2, t2, sh - (t1 + t2) * 2, 0.56, 0.16, 0.90, 0.22)
        rect(sw - t1 - t2, t1 + t2, t2, sh - (t1 + t2) * 2, 0.56, 0.16, 0.90, 0.22)
    end

    -- 2. Top-Center Bar (compact CS2 + Roam Status)
    local rb_w = 348
    local rb_h = 56
    local rb_x = cx - math.floor(rb_w * 0.5)
    local rb_y = pad

    rect(rb_x, rb_y, rb_w, rb_h, 0.06, 0.08, 0.12, 0.84)
    rect_outline(rb_x, rb_y, rb_w, rb_h, 1, 0.30, 0.36, 0.44, 0.72)

    if roam_mode then
        rect(rb_x, rb_y, rb_w, 3, 0.22, 0.88, 1.0, 0.95)
    elseif focus_active then
        rect(rb_x, rb_y, rb_w, 3, 0.74, 0.35, 1.0, 0.95)
    elseif phase == "round_won" then
        rect(rb_x, rb_y, rb_w, 3, 0.25, 0.92, 0.48, 0.95)
    elseif phase == "round_lost" then
        rect(rb_x, rb_y, rb_w, 3, 0.95, 0.30, 0.30, 0.95)
    else
        rect(rb_x, rb_y, rb_w, 3, 0.96, 0.68, 0.18, 0.95)
    end

    rect(rb_x + 8, rb_y + 9, 88, 38, 0.18, 0.15, 0.08, 0.80)
    text(rb_x + 20, rb_y + 12, "ROUND", 0.95, 0.74, 0.28, 0.90)
    text(rb_x + 38, rb_y + 28, "R" .. tostring(round_num), 1.0, 0.96, 0.88, 1.0)

    local timer_str = format_timer(round_timer)
    local timer_r, timer_g, timer_b = 0.96, 0.97, 0.98
    if phase == "active" and round_timer <= 20.0 then
        timer_r, timer_g, timer_b = 1.0, 0.32, 0.28
    elseif phase == "round_won" then
        timer_r, timer_g, timer_b = 0.35, 0.95, 0.55
    end
    rect(rb_x + 104, rb_y + 9, 128, 38, 0.10, 0.12, 0.17, 0.88)
    text(rb_x + 146, rb_y + 18, timer_str, timer_r, timer_g, timer_b, 1.0)

    rect(rb_x + 240, rb_y + 9, 100, 38, 0.08, 0.14, 0.22, 0.85)
    text(rb_x + 255, rb_y + 12, "CT ALIVE", 0.48, 0.75, 1.0, 0.92)
    local ct_label = tostring(alive_cts)
    if pending_cts > 0 then
        ct_label = ct_label .. "+" .. tostring(pending_cts)
    end
    text(rb_x + 282, rb_y + 28, ct_label, 0.92, 0.97, 1.0, 1.0)

    local badge_text = nil
    local br, bg, bb = 0.25, 0.90, 1.0
    if type(arena_state) == "table" and arena_state.failure then
        badge_text = "Arena stopped - " .. arena_state.failure .. "  [M] retry"
        br, bg, bb = 0.95, 0.45, 0.22
    elseif cfg.streaming_warp == true then
        badge_text = if type(arena_state) == "table" and arena_state.building
            then arena_state.status else "Loading venue..."
        br, bg, bb = 0.98, 0.78, 0.22
    elseif roam_mode then
        badge_text = "FLY-ROAM ON [L1+TRIANGLE / O] (AUTO-OFF ON BIKE)"
        br, bg, bb = 0.25, 0.90, 1.0
    elseif focus_active then
        badge_text = "FOCUS 0.3x"
        br, bg, bb = 0.74, 0.35, 1.0
    elseif phase == "round_won" then
        badge_text = "TERRORISTS WIN - JASON CLEARS"
        br, bg, bb = 0.25, 0.90, 0.45
    elseif phase == "round_lost" then
        badge_text = "ROUND LOST - [P] RETRY"
        br, bg, bb = 0.95, 0.32, 0.32
    elseif phase == "spawn_error" then
        badge_text = "BOT SPAWN FAILED"
        br, bg, bb = 0.95, 0.45, 0.22
    end
    if badge_text ~= nil then
        local bw = math.max(150, #badge_text * 8 + 24)
        local bx = cx - math.floor(bw * 0.5)
        local by = rb_y + rb_h + 6
        rect(bx, by, bw, 22, 0.08, 0.08, 0.14, 0.88)
        rect_outline(bx, by, bw, 22, 1, br, bg, bb, 0.92)
        text(bx + 12, by + 4, badge_text, br, bg, bb, 1.0)
    end

    -- 3. Top-Right Killfeed
    local kf_w = if sw >= 1600 then 376 else 336
    local kf_h = 25
    local kf_gap = 4
    local kf_x = sw - kf_w - pad
    local kf_y = pad
    local max_rows = math.min(4, #killfeed)

    for i = 1, max_rows do
        local entry = killfeed[i]
        local msg = ""
        local kind = "kill"
        local alpha = 1.0
        if type(entry) == "table" then
            msg = if type(entry.text) == "string" then entry.text else ""
            kind = if type(entry.kind) == "string" then entry.kind else "kill"
            local ttl = tonumber(entry.ttl) or 1.0
            local max_ttl = math.max(0.5, tonumber(entry.max_ttl) or 5.5)
            alpha = if ttl < 1.5 then clamp01(ttl / 1.5) else clamp01(ttl / max_ttl * 4.0 + 0.75)
        end
        local shown = truncate(msg, if sw >= 1600 then 46 else 40)
        local ry = kf_y + (i - 1) * (kf_h + kf_gap)
        local ar, ag, ab = kind_accent(kind)
        rect(kf_x, ry, kf_w, kf_h, 0.06, 0.08, 0.11, 0.78 * alpha)
        rect(kf_x, ry, 3, kf_h, ar, ag, ab, 0.95 * alpha)
        rect_outline(kf_x, ry, kf_w, kf_h, 1, ar, ag, ab, 0.35 * alpha)
        text(kf_x + 10, ry + 5, shown, 0.95, 0.96, 0.98, alpha)
    end

    -- 4. Bottom-Left: HP, Armour, Cash, Focus Bar
    local bl_w = 272
    local bl_h = 108
    local bl_x = pad
    local bl_y = sh - bl_h - 14

    rect(bl_x, bl_y, bl_w, bl_h, 0.06, 0.08, 0.12, 0.84)
    rect_outline(bl_x, bl_y, bl_w, bl_h, 1, 0.28, 0.34, 0.42, 0.72)

    local hp_frac = clamp01(hp / max_hp)
    local hp_r, hp_g, hp_b = 0.28, 0.92, 0.46
    if hp_frac < 0.35 then
        hp_r, hp_g, hp_b = 0.96, 0.28, 0.26
    elseif hp_frac < 0.65 then
        hp_r, hp_g, hp_b = 0.98, 0.78, 0.22
    end
    text(bl_x + 12, bl_y + 10, "HP " .. tostring(hp), 0.96, 0.97, 0.98, 1.0)
    rect(bl_x + 74, bl_y + 14, 62, 8, 0.15, 0.17, 0.22, 0.90)
    rect(bl_x + 74, bl_y + 14, math.floor(62 * hp_frac), 8, hp_r, hp_g, hp_b, 0.95)

    local arm_frac = clamp01(armor / 100)
    text(bl_x + 148, bl_y + 10, "ARM " .. tostring(armor), 0.72, 0.88, 1.0, 1.0)
    rect(bl_x + 208, bl_y + 14, 52, 8, 0.15, 0.17, 0.22, 0.90)
    rect(bl_x + 208, bl_y + 14, math.floor(52 * arm_frac), 8, 0.28, 0.68, 1.0, 0.95)

    rect(bl_x + 12, bl_y + 34, bl_w - 24, 1, 0.30, 0.36, 0.44, 0.45)

    text(bl_x + 12, bl_y + 42, format_cash(cash), 0.38, 0.95, 0.46, 1.0)
    text(bl_x + 188, bl_y + 42, "KILLS " .. tostring(kills_round), 0.96, 0.76, 0.28, 0.95)

    local focus_frac = clamp01(focus / 100)
    local f_label = if focus_active
        then string.format("FOCUS 0.3x  %d%%", math.floor(focus + 0.5))
        else string.format("FOCUS  %d%%", math.floor(focus + 0.5))
    text(bl_x + 12, bl_y + 68, f_label, 0.84, 0.62, 1.0, 1.0)
    local fb_x = bl_x + 12
    local fb_y = bl_y + 88
    local fb_w = bl_w - 24
    local fb_h = 10
    rect(fb_x, fb_y, fb_w, fb_h, 0.14, 0.10, 0.20, 0.92)
    rect(fb_x, fb_y, math.floor(fb_w * focus_frac), fb_h, if focus_active then 0.82 else 0.62, if focus_active then 0.40 else 0.28, 1.0, 0.98)

    -- 5. Bottom-Right: Weapon, Real Dust 2 Status, Bike Label
    local br_w = 278
    local br_h = 108
    local br_x = sw - br_w - pad
    local br_y = sh - br_h - 14

    rect(br_x, br_y, br_w, br_h, 0.06, 0.08, 0.12, 0.84)
    rect_outline(br_x, br_y, br_w, br_h, 1, 0.28, 0.34, 0.42, 0.72)

    text(br_x + 12, br_y + 10, "WEAPON", 0.62, 0.68, 0.76, 0.90)
    text(br_x + 12, br_y + 27, truncate(active_weapon, 30), 1.0, 0.96, 0.84, 1.0)

    rect(br_x + 12, br_y + 49, br_w - 24, 1, 0.30, 0.36, 0.44, 0.45)

    local ar_dot_r, ar_dot_g, ar_dot_b = if arena_live then 0.25 else 0.65, if arena_live then 0.92 else 0.65, if arena_live then 0.45 else 0.70
    rect(br_x + 12, br_y + 62, 8, 8, ar_dot_r, ar_dot_g, ar_dot_b, 0.95)
    text(br_x + 26, br_y + 58, truncate(arena_text, 28), 0.92, 0.94, 0.96, 0.95)

    local bk_r, bk_g, bk_b = if bike_active then 0.32 else 0.78, if bike_active then 0.86 else 0.82, if bike_active then 1.0 else 0.88
    rect(br_x + 12, br_y + 84, 8, 8, bk_r, bk_g, bk_b, 0.95)
    text(br_x + 26, br_y + 80, truncate(bike_text, 28), bk_r, bk_g, bk_b, 0.95)

    -- 6. Bottom-Center Keybind Bar (clamped cleanly to viewport width)
    local kb_text = KEYBIND_TEXT
    local kb_w = math.min(sw - 600, math.max(520, #kb_text * 7 + 32))
    local kb_h = 28
    local kb_x = cx - math.floor(kb_w * 0.5)
    local kb_y = sh - kb_h - 14

    if kb_w >= 420 then
        rect(kb_x, kb_y, kb_w, kb_h, 0.05, 0.07, 0.10, 0.82)
        rect_outline(kb_x, kb_y, kb_w, kb_h, 1, 0.30, 0.36, 0.44, 0.62)
        text(kb_x + 14, kb_y + 6, truncate(kb_text, math.floor((kb_w - 24) / 7)), 0.88, 0.92, 0.96, 0.95)
    end

    -- 7. Centered Buy Menu Panel (slots 1..9)
    if buy_menu_open then
        local bm_w = 540
        local bm_h = 414
        local bm_x = cx - math.floor(bm_w * 0.5)
        local bm_y = cy - math.floor(bm_h * 0.5)

        rect(bm_x, bm_y, bm_w, bm_h, 0.05, 0.07, 0.10, 0.94)
        rect_outline(bm_x, bm_y, bm_w, bm_h, 2, 0.96, 0.68, 0.16, 0.92)

        rect(bm_x, bm_y, bm_w, 38, 0.12, 0.14, 0.19, 0.96)
        rect(bm_x, bm_y + 38, bm_w, 2, 0.96, 0.68, 0.16, 0.88)
        text(bm_x + 18, bm_y + 11, "CS2 BUY MENU", 1.0, 0.82, 0.32, 1.0)
        local cash_str = "CASH " .. format_cash(cash)
        text(bm_x + bm_w - (#cash_str * 8) - 22, bm_y + 11, cash_str, 0.38, 0.95, 0.46, 1.0)

        local row_h = 31
        local row_gap = 4
        local start_y = bm_y + 52
        for idx = 1, 9 do
            local item = weapons[idx]
            if type(item) == "table" then
                local slot_num = item.slot or idx
                local price = tonumber(item.price) or 0
                local owned = owned_slots[slot_num] == true
                local is_weapon = (item.kind == "weapon")
                local affordable = cash >= price
                local ry = start_y + (idx - 1) * (row_h + row_gap)
                local rx = bm_x + 14
                local rw = bm_w - 28

                local bg_r, bg_g, bg_b, bg_a = 0.10, 0.13, 0.18, 0.85
                local bar_r, bar_g, bar_b = 0.32, 0.80, 0.68
                local name_r, name_g, name_b = 0.96, 0.97, 0.98
                local price_r, price_g, price_b = 0.40, 0.94, 0.48
                local tag = ""

                if owned and is_weapon then
                    bg_r, bg_g, bg_b, bg_a = 0.10, 0.22, 0.16, 0.90
                    bar_r, bar_g, bar_b = 0.28, 0.92, 0.48
                    name_r, name_g, name_b = 0.88, 1.0, 0.92
                    tag = "OWNED"
                elseif not affordable then
                    bg_r, bg_g, bg_b, bg_a = 0.10, 0.09, 0.12, 0.72
                    bar_r, bar_g, bar_b = 0.72, 0.24, 0.24
                    name_r, name_g, name_b = 0.56, 0.58, 0.62
                    price_r, price_g, price_b = 0.86, 0.34, 0.34
                end

                local selected_slot = if type(cfg.selected_buy_slot) == "number" then math.floor(cfg.selected_buy_slot) else 0
                local is_selected = (slot_num == selected_slot)

                rect(rx, ry, rw, row_h, bg_r, bg_g, bg_b, bg_a)
                rect(rx, ry, 4, row_h, bar_r, bar_g, bar_b, 0.95)
                if is_selected then
                    rect(rx, ry, rw, row_h, 0.24, 0.19, 0.08, 0.42)
                    rect_outline(rx, ry, rw, row_h, 2, 1.0, 0.80, 0.24, 0.98)
                    text(rx + 2, ry + 8, ">", 1.0, 0.86, 0.28, 1.0)
                else
                    rect_outline(rx, ry, rw, row_h, 1, 0.28, 0.34, 0.42, 0.55)
                end

                rect(rx + 12, ry + 5, 26, 21, 0.18, 0.21, 0.28, 0.92)
                text(rx + 20, ry + 8, tostring(slot_num), 1.0, 0.84, 0.34, 1.0)
                text(rx + 46, ry + 8, truncate(tostring(item.name or "Item"), 28), name_r, name_g, name_b, 1.0)
                local cat = tostring(item.category or "")
                if cat ~= "" then
                    text(rx + 292, ry + 8, cat, 0.62, 0.68, 0.78, 0.85)
                end
                if tag ~= "" then
                    text(rx + rw - 118, ry + 8, tag, 0.35, 0.96, 0.54, 1.0)
                end
                local p_str = format_cash(price)
                text(rx + rw - (#p_str * 8) - 14, ry + 8, p_str, price_r, price_g, price_b, 1.0)
            end
        end

        rect(bm_x, bm_y + bm_h - 36, bm_w, 36, 0.10, 0.12, 0.16, 0.96)
        rect(bm_x, bm_y + bm_h - 36, bm_w, 1, 0.32, 0.38, 0.46, 0.65)
        local footer = "PS5: [D-Pad] Move  [Cross] Buy  [Circle] Close  |  KB: [1-9] [B/ESC]"
        text(bm_x + math.floor((bm_w - #footer * 8) * 0.5), bm_y + bm_h - 25, footer, 0.88, 0.90, 0.94, 0.95)
    else
        -- 8. Subtle CS2 Green Crosshair
        local gap = 4
        local arm = 7
        line(cx - gap - arm - 1, cy, cx - gap + 1, cy, 0.0, 0.0, 0.0, 0.65, 4)
        line(cx + gap - 1, cy, cx + gap + arm + 1, cy, 0.0, 0.0, 0.0, 0.65, 4)
        line(cx, cy - gap - arm - 1, cx, cy - gap + 1, 0.0, 0.0, 0.0, 0.65, 4)
        line(cx, cy + gap - 1, cx, cy + gap + arm + 1, 0.0, 0.0, 0.0, 0.65, 4)
        line(cx - gap - arm, cy, cx - gap, cy, 0.18, 1.0, 0.25, 0.94, 2)
        line(cx + gap, cy, cx + gap + arm, cy, 0.18, 1.0, 0.25, 0.94, 2)
        line(cx, cy - gap - arm, cx, cy - gap, 0.18, 1.0, 0.25, 0.94, 2)
        line(cx, cy + gap, cx, cy + gap + arm, 0.18, 1.0, 0.25, 0.94, 2)
        rect(cx - 1, cy - 1, 2, 2, 0.18, 1.0, 0.25, 0.88)
    end
end

return Cs2Hud
