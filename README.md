# Dust x GTA VI

Counter-Strike 2's **de_dust2** rebuilt inside **GTA VI**: the real map, CS2's own collision, rounds and a buy menu. You play as Lucia with GTA's guns, bikes and physics.

It's a fan experiment, paused on 2026-12-19. The code and the reverse-engineering notes are here for anyone who wants to continue it. **No game files are included.** Everything is built from your own copies of CS2 and GTA VI.

## What works

- The real de_dust2, exported from CS2 and converted into GTA VI models: 367 pieces, 5.6M triangles.
- CS2's own world collision, so walls, boxes, clips and stairs block you where they do in CS2.
- CS2's own textures, written into existing GTA VI texture slots, and the CS2 skybox.
- A round timer, money, a buy menu, a CS-style HUD, real spawns and bombsites.
- GTA SWAT bots as enemies, bike spawning, and gun swapping (AK / Deagle / knife).

## What doesn't (yet)

- **Some textures stay white** at every distance (a truck, some floors). The files decode cleanly, so the game rejects something we haven't found. `cs2_map_import/mip_probe.py` was the next test.
- **CS2-style movement.** GTA's on-foot locomotion overrides scripted velocity. The last idea (hold the run gait, trim it with the move-rate override) is in `vodka_scripts/lib/cs2_movement.luau` and is untested.
- **Not started:** CS2 gun models, full T-vs-CT gameplay, a CS2 character in game, CS2 animations. `skin_re/` and `anim_re/` contain the research and routes.
- The game draws at most **379 map pieces**, so one map at a time.

See **[docs/FINDINGS.md](docs/FINDINGS.md)** for the full write-up.

## Setup it was built on

- The GTA VI Xbox build 1.0.2.1 running on PC through the **Vodka** launcher.
- **VISE** (Luau scripting, for the scripts in `vodka_scripts/`).
- **Kerosene**, used for the free camera while testing.
- CS2 with **Source 2 Viewer CLI** to export the map (glTF with materials).
- Python 3 with numpy and Pillow.

## Layout

| Path | What it is |
|---|---|
| `build_dust2_cs2.py` | The map build: CS2 export → tiles + collision + textures → GTA VI stream files and script data |
| `cs2_map_import/` | Format writers and tools: drawables, collision (`bn6_write.py`), archetypes, texture pools (`ttpf_patch.py`, `hijack.py`), checkers |
| `vodka_scripts/` | VISE Luau scripts: map loader, rounds, HUD, buy menu, bots, CS2 movement |
| `bounds_re/` | Collision format reverse engineering (Rust and Python) |
| `skin_re/`, `anim_re/` | Research on putting a CS2 character and its animations on the GTA skeleton |
| `docs/FINDINGS.md` | Formats, findings, status |
| root `lead_*.py`, `diagnose_*.py`, `w1_*/w2_*` | Older diagnostics and specs from earlier attempts |

## Building (summary)

1. Export de_dust2 from your CS2 install with Source 2 Viewer CLI into `cs2_map_import/cs2_export/` (see the docstring at the top of `build_dust2_cs2.py`).
2. With the game **closed**, run:
   ```
   python build_dust2_cs2.py --textured
   ```
   This writes the map into Vodka's `mods/stream/addon/` and the script data into `scripts/lib/`.

   `--textured` writes into GTA VI's texture pools in place; backups go to `backups/texture-pools`, and `hijack.restore_all` puts the originals back.
3. Copy `vodka_scripts/` into Vodka's `scripts/` folder and launch.

**Back up your game files first.** The texture step edits them directly.

## Controls (PS5 pad, while the map script runs)

- **L1 +** Up: load the arena · Right: spot · Left: bike · Down: wave
- **R1 +** Up: focus · Right: buy · Triangle: next gun · Square: CS2 movement · Down: clear
- Keyboard: **1 / 2 / 3** picks AK / Deagle / knife, **Z** toggles CS2 movement

## Credits

- Map, textures and collision: Counter-Strike 2's de_dust2 by Valve, exported from your own install.
- [OpenRAGE](https://github.com/Two-Play/openrage) was the starting point for the collision format.
- Vodka, VISE and Kerosene belong to their respective authors.

Not affiliated with Valve or Rockstar Games. Code written with [Claude Code](https://claude.com/claude-code).
