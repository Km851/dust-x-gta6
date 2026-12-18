# Wiring CS2 movement into cs2_dust2.luau (do this later, with the game closed)

Staged file: `staging/movement/cs2_movement.luau`. Nothing here is live yet.

VISE hot-reloads anything saved under `10_Vodka/scripts/`, so make these edits only when the
game is closed (or when you are fine with the main script reloading mid-session).

The module has no top-level native calls and no side effects at load, and it starts **OFF**. So
even a half-finished wiring cannot change how Lucia moves until "CS2 movement" is switched on.

Line numbers below are from `cs2_dust2.luau` as of 2026-12-19 (904 lines). Each step quotes the
anchor text, so use that if the numbers have moved.

---

## 0. Copy the module

```
copy staging\movement\cs2_movement.luau  10_Vodka\scripts\lib\cs2_movement.luau
```

`require("cs2_movement")` resolves only inside `scripts/lib/`.

## 1. Require line: after line 6

Anchor:
```lua
local ViseHelpers = require("vise_helpers")
```
Add below it:
```lua
local Cs2Movement = require("cs2_movement")
```

## 2. Create the instance: after the `combat` block (lines 88-92)

Anchor (ends at line 92):
```lua
local combat = Cs2Combat.new({
    log = function(msg: string)
        vise.log("[cs2_combat] " .. msg)
    end,
})
```
Add below it:
```lua
-- CS2 movement (OFF by default; toggled from the UI / R1+Square / K)
local movement = Cs2Movement.new({
    log = function(msg: string)
        vise.log("[cs2_movement] " .. msg)
    end,
    arena = arena,
    combat = combat,
    -- debug = true,            -- logs commanded vs measured speed every 2 s (use when testing)
    -- jump_mode = "scripted",  -- if GTA's own jump fights the CS2 arc (see notes)
    -- crouch_mode = "hold",    -- if GTA VI crouch turns out to be hold, not toggle
})
```

## 3. Cleanup call: inside `execute_full_cleanup()` (line 476)

Anchor (inside `execute_full_cleanup`, **not** the identical line in `start_build` at line 325):
```lua
    set_fly_roam(false, ped)
    combat:cleanup()
    arena:cleanup()
```
Change to:
```lua
    set_fly_roam(false, ped)
    combat:cleanup()
    movement:cleanup(ped)
    arena:cleanup()
```
`execute_full_cleanup` already runs on `vise.on_unload` and `vise.mods.restore_all`, so this
covers reloads too. `cleanup` restores the anim rate if it was changed and leaves `enabled` as it was.

## 4. Tick call: after step 6 (lines 819-822)

Anchor:
```lua
    -- 6. Roam physics (auto-disengages Fly-Roam on bikes!)
    if ped ~= nil and pending_build == nil then
        update_roam_physics(ped, safe_dt)
    end
```
Add below it:
```lua
    -- 6b. CS2 movement (no-op unless enabled; steps aside in vehicles / ragdoll / fly-roam / building)
    movement:tick(safe_dt, ped, {
        fly_roam = fly_roam_enabled,
        busy = pending_build ~= nil,
    })
```
Call it every tick, even when `ped` is nil. That way it can hand control back cleanly.

## 5. Action handler: in step 5 (line 749)

Anchor:
```lua
        if act == "cleanup" then
            execute_full_cleanup()
```
Change to:
```lua
        if act == "cleanup" then
            execute_full_cleanup()
        elseif act == "toggle_movement" then
            local on = movement:toggle(ped)
            vise.log("[cs2_dust2] CS2 movement: " .. (if on then "ON" else "OFF"))
```
This goes before the `pending_build ~= nil` guard, so the toggle also works while the map builds.

## 6. Controller toggle suggestion: R1 + Square (R1 branch, lines 706-717)

Free combos today: L1+Cross, L1+Circle, R1+Square, R1+Triangle, R1+Cross. R1+Left is kept free
for Kerosene. R1+Square is a good pick: Square (jump) and R1 (cover) are both already in
`COMBO_MODIFIER_BLOCK_CONTROLS`, so the press won't make Lucia jump or take cover.

Anchor:
```lua
            elseif pad_pressed("DPAD_DOWN") then
                pending_action = "cleanup"
                combo_block_grace = 0.25
            end
        end
```
(the one inside `elseif pad_down("R1") and not pad_down("L1") then`). Change to:
```lua
            elseif pad_pressed("DPAD_DOWN") then
                pending_action = "cleanup"
                combo_block_grace = 0.25
            elseif pad_pressed("SQUARE") then
                pending_action = "toggle_movement"
                combo_block_grace = 0.25
            end
        end
```

Keyboard mirror (step 4, lines 721-742). Add one more `elseif` before the `DELETE` line:
```lua
        elseif vise.input.just_pressed("K") then
            pending_action = "toggle_movement"
```

## 7. UI checkbox: in `vise.ui.on_menu` (after lines 843-844)

Anchor:
```lua
        local next_vis, vis_ch = vise.ui.checkbox("Show CS2 HUD Overlay", hud_visible)
        if vis_ch then hud_visible = next_vis end
```
Add below it:
```lua
        local ms = movement:get_state() -- pure read, no natives
        local mv_on, mv_ch = vise.ui.checkbox("CS2 movement (R1+Sq / K)", ms.enabled)
        if mv_ch and mv_on ~= ms.enabled then
            pending_action = "toggle_movement" -- natives only run on the tick thread
        end
        if ms.enabled then
            vise.ui.text(string.format("Move: %s | %s | %.0f / %.0f u/s%s", ms.mode, ms.weapon,
                ms.speed_ups, ms.max_ups, if ms.crouched then " | crouched" else ""))
        end
```
The UI callback must not call natives. That's why the checkbox queues an action instead of
calling `movement:set_enabled` directly. Also bump the window height at line 890 from
`h = 330` to `h = 370` so the new lines fit.

---

## What the module does (controls while ON)

| Input | Effect |
|---|---|
| WASD / left stick | CS2 accel 5.5, friction 5.2, stopspeed 80. The stick is analog: partial tilt means a slower wish speed |
| Shift (keyboard) | walk, 52 % of weapon max |
| Crouch (game duck control / Ctrl) | 34 % of weapon max. Toggle by default, mirroring GTA's crouch |
| Jump (game jump control / Space) | CS2 arc: 301.99 u/s up, 800 u/s² gravity (~57 u apex, 0.75 s airtime) |
| In the air | air accel 12, wish cap 30 u/s, so air-strafing works |
| Aim with AWP | 100 u/s (scoped speed) |
| Sprint, cover, dive | blocked while active (CS2 has none of them) |

Max speed by weapon (u/s): knife/unarmed 250, Deagle 230, P90 230, XM1014 (Combat Shotgun) 215,
AK 215, M4 225, AWP 200 (100 scoped), grenades 245, C4 250. Unknown weapons fall back to the
cs2_combat category (Pistol 240, SMG 240, Rifle 220, ...) and then to 230. CS2's real Deagle and
P90 speed is 230, so those two differ from the blanket "pistols 240 / SMGs 240".

The module steps aside (writes nothing) when any of these is true:
- disabled, or the map is not deployed
- outside the map footprint or height band
- in a vehicle, or not on foot
- dead, ragdolled, climbing, vaulting or swimming
- fly-roam is on, or the map is building
- standing idle on the ground
- for 2 s after the enter-vehicle press, 0.8 s after melee/context, 1 s after interact,
  0.6 s after an unarmed or knife attack (GTA lunge)
- for 0.75 s after an outside shove (measured speed well above the commanded speed two ticks in a row)

---

## Uncertainties and testing notes (read before the first test)

**Native signatures.** Every native the module calls is in `natives.1.0.2.1.json`, and the
validator passes with 0 errors and 0 warnings, strict mode included. Signatures, though, fall into two groups.

*Copied from shipped scripts (known good):*

| Native | Signature |
|---|---|
| ENTITY::SET_ENTITY_VELOCITY | `h,v3->` |
| ENTITY::GET_ENTITY_VELOCITY | `h,i32->v3`, bone -1 |
| ENTITY::GET_ENTITY_COORDS | `h,b->v3` |
| ENTITY::GET_ENTITY_HEADING | `h->f32`, radians |
| ENTITY::IS_ENTITY_DEAD | `h->b` |
| ENTITY::IS_ENTITY_IN_AIR | `h->b` |
| CAMERA::GET_GAMEPLAY_CAM_ROT | `i32->v3`, order 2, radians |
| PED::IS_PED_IN_ANY_VEHICLE | `h,b,b,b->b` |
| PED::IS_PED_ON_FOOT / IS_PED_JUMPING / IS_PED_FALLING | `h->b` |
| PED::SET_PED_MOVE_RATE_OVERRIDE | `h,f32->` |
| PAD::IS_CONTROL_PRESSED | `i32,u32->b` |
| PAD::DISABLE_CONTROL_ACTION | `i32,u32,b->` |

*Not called by any shipped script yet (unverified):*
- **PED::IS_PED_RAGDOLL, PED::IS_PED_CLIMBING, PED::IS_PED_VAULTING, PED::IS_PED_SWIMMING**,
  assumed `h->b`, the same shape as IS_PED_ON_FOOT. These are on by default (`use_unverified_state`).
  `ragetools-pr-patches.json` has no entry for any of them. That file does show other upstream
  `-> int` predicates that are const-0 stubs in 1.0.2.1 (for example IS_PED_DUCKING and
  IS_PED_GOING_INTO_COVER, so the module does not use those). If one of these four is a stub, its
  gate just never fires; the shove backoff still catches knock-downs. Turn them off with
  `use_unverified_state = false` if they ever misbehave.
- **WEAPON::GET_SELECTED_PED_WEAPON**, assumed `h->u32` (GTA V shape). **Off by default**
  (`read_weapon_native`). By default the weapon comes from `combat.active_weapon_hash`, which
  goes stale if you switch weapons with GTA's weapon wheel instead of the buy menu. Enable it to
  test; a result is only used if it matches a known weapon hash.
- **PAD::GET_CONTROL_NORMAL**, assumed `i32,u32->f32`. **Off by default** (`native_stick`). Only
  needed if `vise.input.pad_axis` reads 0 for your pad. Which of the move hashes 0x4D8FB4C1 /
  0xFDA83190 is X and which is Y is also unknown. Example to try:
  `native_stick = { x = 0x4D8FB4C1, y = 0xFDA83190, invert_y = true }`.
- There is **no IS_PED_IN_COVER** in this build's native list. Cover is handled by blocking the
  cover control (0xDE794E3E) while active, so Lucia can't enter cover in the first place.

**Behaviour risks to watch in the first test (turn on `debug = true`):**
1. **GTA locomotion vs velocity.** GTA moves peds by animation root motion, so a per-tick
   SET_ENTITY_VELOCITY may only partly win. The debug line prints commanded vs measured speed.
   If measured stays far below commanded, the wall-blocked feedback will keep resetting to GTA's
   speed and the module will feel like vanilla. If so, try `anim_rate_match = true`, which scales
   the run animation to the CS2 speed (tune `gta_run_speed`, default 5.5 m/s).
2. **Facing.** GTA turns Lucia toward her movement direction unless aiming. CS-style side-strafing
   looks right while aiming (GTA strafe anims) but not while running unaimed. No native is used to
   force strafe locomotion.
3. **Jump.** `jump_mode = "native"` (the default) keeps GTA's jump animation and overrides the arc.
   GTA's standing jump has a wind-up, so liftoff can look early. `"scripted"` disables GTA's jump
   control and launches with velocity only (no jump anim). In scripted mode the pad jump may read
   as not pressed because the control is disabled every frame; Space still works.
4. **Crouch.** IS_PED_DUCKING is a const-0 stub in 1.0.2.1, so the module cannot read GTA's real
   crouch state. It mirrors a toggle on each duck press. If the two drift apart, press crouch
   twice, or switch to `crouch_mode = "hold"`.
5. **Stick on DualSense.** `vise.input.pad_axis` (SDL, DualSense supported per vise.d.luau) is the
   main source. If it reads 0 while the game sees the move controls, the module passes through to
   GTA for that tick instead of stopping her.
6. Shift is CS walk on keyboard. On a pad, walk comes from tilting the stick partway (analog wish
   speed).
