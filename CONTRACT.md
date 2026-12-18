# CS2 Dust 2 x GTA VI (VISE v0.7.1) - Shared Module Contract (v1)

Target: GTA VI Xbox Series `1.0.2.1` on VODKA + **VISE v0.7.1** (C ABI 1.1, Luau 0.748) + Kerosene v0.13.0-alpha.
Workspace: `C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\`
Live Runner Scripts: `C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\scripts\`
Shared Modules Folder: `C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\scripts\lib\`

## File Ownership (Strict - Zero Overlap)
- **Lead Orchestrator**: `CONTRACT.md`, `10_Vodka\scripts\cs2_dust2.luau`, `10_Vodka\` runtime setup, integration, validation.
- **Worker 1 (Map & Bikes)**: `scripts\lib\cs2_arena.luau` + `cs2_map_import\` staging docs/converter wrapper.
- **Worker 2 (Combat, Focus & HUD)**: `scripts\lib\cs2_combat.luau` + `scripts\lib\cs2_hud.luau`.

## Hard VISE v0.7.1 / GTA VI 1.0.2.1 ABI Rules
1. **Tick-thread only natives**: Call `vise.native.call` ONLY inside functions called from `vise.on_tick`. NEVER at module load top-level, NEVER inside `vise.ui.on_hud` or `vise.ui.on_menu`.
2. **Offline guard + pcall**: Gate native calls on `vise.native.available()` and wrap EVERY `vise.native.call` in `pcall(...)`.
3. **16-byte entity handles (`"h"`)**: Opaque 16-byte Luau string. Validate with `vise.native.handle_valid(h)`. NEVER compare to `0` or cast to number.
4. **Radians everywhere**: `ENTITY::GET_ENTITY_HEADING` (`h->f32`), `ENTITY::SET_ENTITY_HEADING` (`h,f32->`), `CAMERA::GET_GAMEPLAY_CAM_ROT` (`i32->v3`) use RADIANS. Do NOT call `math.rad()` on their output! Use `math.deg()` only for display.
5. **Time scale clamp**: `MISC::SET_TIME_SCALE` (`f32->`) MUST be clamped to `[0.05, 1.0]`. NEVER pass `0.0` (locks `g_TimeScaleLocked`).
6. **Hashing**:
   - Vehicles, peds, props/objects: `vise.mm3_64("model_name")` -> `"0x%016llX"` string (`u64`).
   - Weapons, audio, weather, persChar: `vise.joaat("name")` -> `u32` number.
7. **Key bindings (non-overlapping with Kerosene F4, VISE Menu Insert, vise-mnk F2)**:
   - `F5` (or `Z`): Toggle Jason Focus Slow-Mo (`0.3x` timescale)
   - `F6`: Deploy / Rebuild Dust 2 Arena at player's current position (Shift+F6 or `M`: warp to VCIA Runway anchor `-2860.3, -273.3, 18.0` and deploy)
   - `F7`: Start / Next CS2 Round (spawn SWAT/CT wave, reset timer)
   - `F8`: Spawn / Cycle GTA VI Bike at current spawn bay (always-available Bike Rack)
   - `F9`: Clear spawned bikes only
   - `F10`: Full Cleanup (delete arena props, bikes, bots; restore timescale `1.0`, restore wanted/invincibility)
   - `B`: Toggle CS2 Buy Menu (drawn via `vise.ui.on_hud` so no Insert menu needed); keys `1`-`9` buy, `0`/`ESCAPE`/`B` close.
   - `J`: Check/Switch note & quick-equip AK (`Kozlov KZ-59`, `0x5DD5E66D`)

## Verified 1.0.2.1 Native Signatures
- `PLAYER::PLAYER_PED_ID` : `"->h"`
- `PLAYER::CLEAR_PLAYER_WANTED_LEVEL` : `"h->"`
- `PLAYER::SET_PLAYER_WANTED_LEVEL` : `"h,i32->"`
- `PLAYER::_GET_PLAYER_CHARACTER_HASH` : `"i32->u32"` (`player_jason = 0x072B3FF4`, `player_lucia = 0xD058819F`)
- `ENTITY::DOES_ENTITY_EXIST` : `"h->b"`
- `ENTITY::GET_ENTITY_COORDS` : `"h,b->v3"` (returns `ok, x, y, z`)
- `ENTITY::SET_ENTITY_COORDS_NO_OFFSET` : `"h,v3,b,b,b,f32->"`
- `ENTITY::GET_ENTITY_HEADING` : `"h->f32"` (radians)
- `ENTITY::SET_ENTITY_HEADING` : `"h,f32->"` (radians)
- `ENTITY::SET_ENTITY_ROTATION` : `"h,v3,i32,b->"`
- `ENTITY::FREEZE_ENTITY_POSITION` : `"h,b->"`
- `ENTITY::DELETE_ENTITY` : `"buf->"` (pass 16-byte Luau `buffer` containing the handle bytes)
- `ENTITY::GET_ENTITY_FORWARD_VECTOR` : `"h->v3"`
- `ENTITY::GET_ENTITY_HEALTH` : `"h->i32"`
- `ENTITY::SET_ENTITY_HEALTH` : `"h,i32,h,b,b->"`
- `ENTITY::SET_ENTITY_INVINCIBLE` : `"h,b->"`
- `ENTITY::IS_ENTITY_DEAD` : `"h->b"`
- `STREAMING::IS_MODEL_VALID` : `"u64->b"`
- `STREAMING::REQUEST_MODEL` : `"u64->"`
- `STREAMING::HAS_MODEL_LOADED` : `"u64->b"`
- `STREAMING::SET_MODEL_AS_NO_LONGER_NEEDED` : `"u64->"`
- `STREAMING::REQUEST_COLLISION_AT_COORD` : `"v3->"`
- `VISE::_CREATE_OBJECT` : `"u64,v3,b->i32"` (queued async; returns i32 accepted/slot count)
- `VISE::_CREATE_VEHICLE` : `"u64,v3,f32->i32"` (queued async)
- `VISE::_CREATE_PED` : `"u64,v3,f32->i32"` (queued async)
- `VISE::_GIVE_ITEM_TO_PED` : `"h,u32,i32->i32"`
- `OBJECT::GET_CLOSEST_OBJECT_OF_TYPE` : `"v3,f32,u64,b,b->h"`
- `VEHICLE::GET_CLOSEST_VEHICLE` : `"v3,f32,u64,i32->h"`
- `VEHICLE::SET_VEHICLE_ON_GROUND_PROPERLY` : `"h,b,i32,b->b"`
- `VEHICLE::SET_VEHICLE_FIXED` : `"h->"`
- `VEHICLE::SET_VEHICLE_DIRT_LEVEL` : `"h,f32->"` (`0.0` clean)
- `VEHICLE::SET_VEHICLE_ENGINE_HEALTH` : `"h,f32->"` (`1.0` full)
- `VEHICLE::SET_VEHICLE_BODY_HEALTH` : `"h,f32->"` (`1.0` full)
- `VEHICLE::SET_VEHICLE_ENGINE_ON` : `"h,b,b,b->"`
- `VEHICLE::SET_VEHICLE_FORWARD_SPEED` : `"h,f32,b->"`
- `PED::SET_PED_INTO_VEHICLE` : `"h,h,i32->"` (`-1` driver)
- `PED::GET_VEHICLE_PED_IS_USING` : `"h,b->h"`
- `WEAPON::SET_CURRENT_PED_WEAPON` : `"h,u32,b,i32,b,b,i32->"`
- `WEAPON::_SET_PED_INFINITE_AMMO_ALL` : `"h,b->"`
- `WEAPON::_SET_PED_INFINITE_AMMO_CLIP` : `"h,b->"`
- `MISC::SET_TIME_SCALE` : `"f32->"` (clamp `[0.05, 1.0]`)
- `CLOCK::SET_CLOCK_TIME` : `"i32,i32,i32,b->"`
- `FIRE::ADD_EXPLOSION` : `"v3,i32,f32,b,b,f32->"`
- `TASK::TASK_COMBAT_PED` : `"h,h,u32,i32,i32,i32->"`
- `CAMERA::GET_GAMEPLAY_CAM_COORD` : `"->v3"`
- `CAMERA::GET_GAMEPLAY_CAM_ROT` : `"i32->v3"` (radians)

Note: `VISE::_CREATE_*` are async queue calls returning `i32` (not handles). Use `GET_CLOSEST_OBJECT_OF_TYPE` / `GET_CLOSEST_VEHICLE` / `npc_director` to claim spawned handles.

## Verified Assets (from Kerosene `weapons.txt`, `vehicles.txt`, `peds.txt`)
- **Weapons (`u32` hashes)**:
  - `0x5DD5E66D` = Kozlov KZ-59 (AK-47, `$2700`)
  - `0xB4CEB6BD` = Carbine Rifle (M4A4, `$3100`)
  - `0x83E01A9B` = Kalinga .50 Pistol (Desert Eagle, `$700`)
  - `0xBD56DB74` = Heavy Sniper Rifle (AWP, `$4750`)
  - `0xE8200B5D` = PD-90 SMG (P90, `$2350`)
  - `0xF83634D3` = Combat Shotgun (XM1014, `$2000`)
  - `0xC24E18BF` = Frag Grenade (HE, `$300`)
  - `0x82ACE2D4` = Flash Grenade (`$200`)
  - `0x517AB3F0` = Molotov (`$400`)
  - `0x25EAE03C` = Sticky Bomb (C4 Proxy, `$600`)
  - `0x4969611C` = Combat Knife (`$0`)
- **Bikes (`vehicles.txt`, MM3-64 via `vise.mm3_64`)**:
  - `alvinov1`, `sfb1000`, `sanchez`, `manchez`, `lectro`, `cliffhanger`, `carbonrs`, `double`
- **CT / SWAT Ped Models (`peds.txt`, MM3-64 via `vise.mm3_64`)**:
  - `s_m_x_aa_armoredswat_00`
  - `s_m_x_aa_lightarmoredswat_00`
  - `s_m_x_lx_policelighttactical_00`
  - Fallback: `a_m_y_skater_01`

## Module API Signatures (Required for Integration)

### 1. `scripts/lib/cs2_arena.luau` (Worker 1)
Must return table `Cs2Arena`:
- `Cs2Arena.VCIA_ANCHOR = { x = -2860.3, y = -273.3, z = 18.0, heading = 0.0 }`
- `Cs2Arena.BIKES = { { model = "alvinov1", label = "Principe Burnished Alvino" }, ... }`
- `Cs2Arena.new(opts?) -> arena`
- `arena:deploy(x, y, z, heading_rad?) -> (boolean, string)` -- spawns modular Dust 2 cover/walls/bombsite props anchored around `(x, y, z)` (non-blocking queue + async claim in `:tick(dt)`), builds zones (`t_spawn`, `ct_spawn`, `long_a`, `mid`, `site_a`, `site_b`, `bike_bay`). Must keep prop count <= 48 for RTX 4060 / pool hygiene and resolve prop models gracefully from candidate list via `STREAMING::IS_MODEL_VALID` (including optional `cs2_dust2_custom` addon prop if present in `mods/stream/addon/`!).
- `arena:warp_to_vcia(ped) -> boolean`
- `arena:cycle_and_spawn_bike(ped) -> (boolean, string)` -- spawns next bike from `BIKES` at `bike_bay` (or 4m ahead of player if arena not deployed), puts player on bike optionally or parks right next to player.
- `arena:clear_bikes() -> number`
- `arena:cleanup() -> ()` -- deletes all spawned props & bikes, releases models.
- `arena:tick(dt: number) -> ()` -- resolves pending async object & vehicle spawns cleanly.
- `arena:get_spawn_points() -> { t_spawn: Vec3, ct_spawns: {Vec3}, site_a: Vec3, site_b: Vec3, bike_bay: Vec3 }`
- `arena:get_state() -> { deployed: boolean, active_props: number, pending_props: number, active_bikes: number, current_bike_label: string, anchor: Vec3, custom_mesh_loaded: boolean, status: string }`

### 2. `scripts/lib/cs2_combat.luau` (Worker 2)
Must return table `Cs2Combat`:
- `Cs2Combat.WEAPONS` (array of the 9 buyable slots matching `1`-`9` + knife/defaults)
- `Cs2Combat.new(opts?) -> combat`
- `combat:start_round(ped, ct_spawns: {Vec3}) -> (boolean, string)` -- increments round, resets timer (115.0s), spawns 4-6 armed SWAT/CT bots using `npc_director` (with `pcall` fallback to direct `VISE::_CREATE_PED` if needed), awards round cash.
- `combat:toggle_focus() -> boolean` -- toggles Jason's Focus slow-mo (`0.3x` via `MISC::SET_TIME_SCALE`, clamped `[0.05, 1.0]`).
- `combat:set_focus(on: boolean) -> boolean`
- `combat:buy_slot(ped, slot_index: number) -> (boolean, string)` -- checks CS2 cash, calls `VISE::_GIVE_ITEM_TO_PED` + `WEAPON::SET_CURRENT_PED_WEAPON`, handles slot 9 (C4 + armour + Focus refill).
- `combat:equip_weapon_hash(ped, hash_u32: number, ammo: number?) -> boolean`
- `combat:toggle_buy_menu() -> boolean`
- `combat:is_buy_menu_open() -> boolean`
- `combat:set_buy_menu_open(open: boolean) -> ()`
- `combat:give_knife(ped) -> boolean`
- `combat:cleanup() -> ()` -- deletes bots, restores timescale to `1.0`, clears infinite ammo flags if set.
- `combat:tick(dt: number, ped: string?, ct_spawns: {Vec3}?) -> ()` -- updates Focus meter drain/regen, round timer, tracks alive/dead bots (detects kills, adds `$300` cash, pushes killfeed entry, auto-triggers round win/next-round banner), keeps `MISC::SET_TIME_SCALE` synced.
- `combat:get_hud_state() -> table` -- PURE READ (safe for `vise.ui.on_hud`, zero natives!): `{ round, phase, timer_s, cash, hp, armour, focus_pct, focus_active, bots_alive, bots_total, kills, deaths, active_weapon, buy_menu_open, buy_items, killfeed, notice, is_jason }`

### 3. `scripts/lib/cs2_hud.luau` (Worker 2)
Must return table `Cs2Hud`:
- `Cs2Hud.render(hud_state, arena_state) -> ()` -- PURE `vise.ui.*` render-thread callback (ZERO `vise.native.call`!):
  - Top-center CS2 round scoreboard bar (Round #, `T` vs `CT` alive dots, countdown timer `MM:SS`, Focus active badge)
  - Top-right classic CS2 killfeed (fade entries)
  - Bottom-left HP, Armour, Cash (`$800`..`$16000`), Jason Focus purple bar (`0..100%`)
  - Bottom-right active weapon, Arena status & active Bike name (`[F8] Bike`)
  - Center subtle CS2 green crosshair + purple Focus vignette border when `focus_active`
  - Clean centered Buy Menu card when `hud_state.buy_menu_open == true` listing slots `1`-`9` with `$price`, owned/affordable color coding, and `[B / ESC]` hint
  - Compact keybind ribbon along bottom-center: `[F5] Focus  [F6] Dust2  [F7] Wave  [F8] Bike  [B] Buy  [F10] Clear`
