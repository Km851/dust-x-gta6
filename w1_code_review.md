# Worker 1 - Fast Pre-Flight Code Review (CS2 Dust 2 x GTA VI)

Reviewed: `cs2_dust2.luau` (780L), `lib/cs2_arena.luau` (1093L), `lib/cs2_combat.luau` (1390L).

---

## 1. `cs2_dust2.luau` - Confirmed Bugs & Fixes

### [P1] 1A. `pending_venue_warp` Stuck-Freeze & Race Edge Cases (L330-376, L514-529, L632-684)
- **Stuck frozen at Z=160m:** `execute_deploy_here` (L362-368) clears `pending_venue_warp = nil` BEFORE `get_entity_transform(ped)` and returns early on failure without calling `unfreeze_entity_safe(ped)`.
- **Mid-warp action race:** L632-684 allow `spawn_bike`, `start_round`, `next_landmark`, `toggle_fly`, and `deploy_here` while Jason is staged at Z=160m, unfreezing him mid-air or deploying Dust 2 at Z=160m.
- **Ped-nil stall & bike warp:** L514 pauses timeout if `ped == nil`; L332-345 freeze/move `ped` instead of `get_active_entity(ped)` if on a bike.
- **Fix:** Ignore all actions except `cleanup` while `pending_venue_warp ~= nil`; call `unfreeze_entity_safe(ped)` right after clearing `pending_venue_warp` in `execute_deploy_here`; always tick `pw.elapsed` and abort cleanly after 5s if `ped == nil`.

### [P1] 1B. `floor_clamp_enabled` vs Lower Dust 2 Zones & Roof Spikes (L296, L372, L463-486)
- **Roof-launch bug:** L469 clamps `if pz < min_z - 0.18` with NO max step-up cap. `cs2_dust2_nav.luau` has 9.6-10.4m roof/parapet cells adjacent to 1.6-4.8m floors (e.g. Mid `ROWS[41][30]=10.20` next to `1.60`; Long A `ROWS[15][37]=9.60`), launching Jason +5m to +8.6m onto roofs.
- **Lower zones (Mid/CT-Spawn):** In Ground-Flush mode (`FLUSH_Z_OFFSET=-4.75`), Mid (lz=3.95 -> -0.80m) and CT-Spawn (lz=1.60 -> -3.15m) sit below Gellhorn asphalt; `floor_clamp` only clamps upward so it does not fight flat asphalt, but L296 forces `floor_clamp_enabled = true` in Ground-Flush while L372 sets `not ground_flush_mode`.
- **Fix:** Cap step-up on L469: `local dz = min_z - pz; if dz > 0.18 and dz <= 1.60 then`. Keep `floor_clamp_enabled = false` in Ground-Flush when solid collider ramps/floors handle elevation.

### [P1] 1C. DualSense `L1` Opens Weapon Wheel (`0xAC4BD4F1`) & Triggers Phone/Radar/Cover (L29-31, L532-605)
- **Confirmed:** L30 puts gameplay hash `0xAC4BD4F1` (Weapon Wheel) in `PAD_GAME_HASHES.L1` and L31 puts `0xDE794E3E` (Cover) in `R1`. Outside Buy Menu, zero gameplay actions are disabled while holding L1/R1, so L1 opens Weapon Wheel, L1+Up opens Phone (`0x4CF871D0`), L1+Down opens Radar/Char Wheel (`0x0F39B3D4/0x972F8D1E`), L1+Tri enters/exits vehicles (`0xCEFD9220/0xFEFAB9B4`), L1+Square jumps (`0xD9D0E1C0`), and R1 snaps into cover.
- **Fix:** Remove `0xAC4BD4F1` and `0xDE794E3E` from `PAD_GAME_HASHES` (keep only the 3 menu/script-pad hashes per `ui_kit_game.luau`). While `pad_down(L1)` or `pad_down(R1)` (or during a 0.25s post-combo grace timer), call `PAD::DISABLE_CONTROL_ACTION(0, h, false)` on Phone, Radar, Char Wheel, Radio (`0x22E0F7E7, 0x9785CE13`), Next/Prev Weapon, Vehicle Enter/Exit, Jump, Weapon Wheel (`0xAC4BD4F1`), and Cover (`0xDE794E3E`).

### [P2] 1D. Non-Standard Keyboard Names (L567, L611, L613, L626)
- `PGDN`, `PGUP`, `DEL`, `ESCAPE` are non-standard in VISE scripts; add `PAGEDOWN`/`PAGEUP`/`ESC` or a letter fallback (e.g. `H` for deploy_here).

---

## 2. `lib/cs2_arena.luau` - Spawning Custom Mesh + ~24 Solid Colliding Props Together

### [P1] 2A. `OBJECT::GET_CLOSEST_OBJECT_OF_TYPE` Signature & Missing Model Check (L841-859)
- **Confirmed wrong ABI:** L843 uses `v3,f32,u64,b,b->h` with `false, false`. Verified GTA VI 1.0.2.1 signature (`body_prop.luau:600`) is `v3,f32,u64,u64,b->h` passing `0, mission` (loop `mission` over `true, false`), then verify `ENTITY::GET_ENTITY_MODEL(h->u64)` == `string.upper(item.hash)`.

### [P1] 2B. `_has_nearby_polling` Starvation & Sibling Shadowing with ~24 Solid Props (L157, L160, L162, L428-437, L786-809)
- **Timeout starvation:** `INFLIGHT_MIN_SEP_SQ = 12*12` (12m) blocks same-model props within 12m from spawning concurrently, yet L786 increments `item.age += dt` while blocked! With 6-10 crates/walls of the same model inside 12m, queued props burn through the 10s `DEFAULT_TIMEOUT_SEC` before spawning.
- **Sibling shadowing on tight/stacked props:** `DEFAULT_POLL_RADIUS = 10.0` is wider than crate spacing (2.5m pairs or vertical stacks). `GET_CLOSEST_OBJECT_OF_TYPE` returns only the SINGLE closest object; an already-claimed sibling at the same XY can shadow the new top crate forever until timeout.
- **Fix:** (1) Pause `item.age` while deferred by `_has_nearby_polling` and reset `item.age = 0` on transition to `polling`. (2) Tighten solid-prop poll radius to `4.0m` (keep `35.0m` for `is_custom`) and shrink `INFLIGHT_MIN_SEP_SQ` to `5.0*5.0`. (3) Use distinct models for stacked bottom/top crates OR spawn at a 2m temporary offset then snap to exact `(item.x, item.y, item.z)` via `SET_ENTITY_COORDS_NO_OFFSET` once claimed.

### [P1] 2C. `SET_ENTITY_VISIBLE` vs Collision on Solid Props (L860-891)
- **Visible cover/crates/ramps:** Async-spawned GTA VI 1.0.2.1 objects can arrive hidden; explicitly call `ENTITY::SET_ENTITY_VISIBLE(h, true)` and `ENTITY::SET_ENTITY_ALPHA(h, 255, false)` when claiming visible solid props.
- **Invisible collider props (hidden inside Dust 2 visual mesh):** After `SET_ENTITY_COORDS_NO_OFFSET` and `FREEZE_ENTITY_POSITION(h, true)`, explicitly call `ENTITY::SET_ENTITY_COLLISION(h, true, true, false)` using the verified 4-arg 1.0.2.1 signature `h,b,b,b->` (`body_prop.luau:757`) alongside `SET_ENTITY_VISIBLE(h, false)` so physics and bullet collision stay active.
- **Status overwrite & collision Z-offset:** L887 overwrites `REAL DUST 2 v2 LIVE` with `Fallback Ready` when the last solid prop finishes; guard with `if not self._custom_mesh_loaded`. On L810 only add `+ 4.8` to `REQUEST_COLLISION_AT_COORD` when `item.is_custom`.

### [P1] 2D. Unchecked `VISE::_CREATE_*`, Mission-Entity Deletion & Bike Ground Snap (L261-269, L811, L930, L981)
- L811 (`_CREATE_OBJECT`) and L930 (`_CREATE_VEHICLE`) ignore `accepted == 1` return value, stalling 10-18s if rejected.
- `delete_entity` (L261) skips `ENTITY::SET_ENTITY_AS_MISSION_ENTITY(h, true, true)` before `DELETE_ENTITY` (leaks props/bikes on cleanup/redeploy; also add `OBJECT::DELETE_OBJECT` fallback for props).
- L981 passes `false, 0, false` to `VEHICLE::SET_VEHICLE_ON_GROUND_PROPERLY`; all 6 working VISE scripts pass `true, 0, true`.

---

## 3. `lib/cs2_combat.luau` - Confirmed Bugs & Fixes

### [P0 - CRITICAL] 3A. 5 of 9 Buy Menu Weapons & 2 of 3 Bot Weapons Use Bogus Hashes (L23-24, L57, L67, L77, L97, L107)
- Cross-checked against `Kerosene/weapons.txt`: 4 of 5 SWAT bots spawn UNARMED and buying slots 1/2/3/5/6 takes cash and gives NO weapon.
- **Verified replacements:** Slot 1 Deagle `0x83E01A9B -> 0x29EB8AE0` (Fairview Kalinga .50); Slot 2 P90 & `BOT_WEAPON_SMG` `0xE8200B5D -> 0x78F78BAD` (AdB PD-90); Slot 3 Shotgun `0xF83634D3 -> 0x8A47693C` (Goodwin Comshot 12); Slot 5 M4 & `BOT_WEAPON_M4` `0xB4CEB6BD -> 0x298D4E30` (Duke 556); Slot 6 AWP `0xBD56DB74 -> 0xF6F083A9` (Fairview FF-50).

### [P0 - CRITICAL] 3B. Direct Bot Spawn Fallback (`spawn_requested`) Wedges Rounds Permanently (L1212-1248)
- L1223 checks `type(req_id) == number` instead of `req_id == 1`; L1221 prematurely releases model ref while sibling bots still load; L1246-1247 never poll `PED::GET_CLOSEST_PED` and never time out, leaving `direct_pending > 0` forever so `round_won` never fires.
- **Fix:** Require `ok_create and req_id == 1`, hold model refs until `_despawn_bots()`, and poll `PED::GET_CLOSEST_PED` + `GET_ENTITY_MODEL` with `SPAWN_TIMEOUT_SEC` timeout.

### [P2] 3C. `SET_ENTITY_HEALTH` Signature, Invalid `a_m_y_skater_01` & Combat Reliability
- **`SET_ENTITY_HEALTH` (L920):** Replace `h,i32,h,b,b->` (passing `target_ped` as arg2) with `h,i32,u64,u64,b,b->` passing `0x0000000000000000, 0x0000000000000000` (`vise_helpers.luau:465`).
- **Invalid ped model (L31, L745):** Remove GTA V `a_m_y_skater_01` (not in `peds.txt`); replace with verified `s_m_x_lx_tacticalheavy_00` and use `#BOT_MODELS` instead of hardcoded `% 3`.
- **Stale `_cached_player_dead` (L973, L1060, L1109):** Reset `self._cached_player_dead = false` and `self._player_poll_timer = 0.0` in `start_round()` and `cleanup()` to prevent instant `round_lost` on quick retry.
- **Cleanup & debounce (L345, L983):** Call `SET_ENTITY_AS_MISSION_ENTITY(h, true, true)` in `delete_entity_safe`, add 1.0s debounce on `start_round`, and increment `self.round` only after `queued > 0`.
