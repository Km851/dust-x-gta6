# CS2 x GTA VI: findings and project status

Notes collected while building CS2's de_dust2 inside GTA VI (Xbox port 1.0.2.1 on PC, Vodka launcher, VISE Luau scripting).
Paused on 2026-12-19. Other findings: skin_re/FINDINGS.md (CS2 character on the GTA skeleton), anim_re/FINDINGS.md (animation formats), cs2_map_import/README.md (map pipeline).

---


It is "CS x GTA6", not "GTA6 x CS": mostly Counter-Strike (real de_dust2, rounds, buy menu), with only the player-controlled character (Lucia), GTA guns, bikes and that character's physics from GTA VI. User explicitly hated self-designed arenas and spawned "army cops" from earlier AI attempts. User chose the "perfect collision" route over approximate prop colliders (2026-12-17). User wants more visual detail; they installed CS2 + Source 2 Viewer (2026-12-18) so the official map is the source now.

**Why:** stated by the user in the first sessions.
**How to apply:** never substitute a made-up layout for the real map; keep map geometry untouched. Since 2026-12-18 the map comes from the user's CS2 install (official de_dust2.vpk, exported with the Source 2 Viewer CLI in cs2_x_gta6/tools/s2v_cli) and is built by build_dust2_cs2.py into cs2_d2_* tiles with CS2's own world_physics as collision. Ask before downloading anything new (they approved the S2V CLI zip only). Related: `gta6-collision-format`.

---

Decoded 2026-12-17 and implemented in `cs2_map_import/bn6_write.py` (writer) + `bn6_check.py` (validator, passes on stock files). Reverse-engineering scratch in `bounds_re/`.

Key facts: drawable bound pointer at +0xC8; composite kind 6 (flags 16 B/child at 0x88, count 0x98); geometry kind 5 always has BVH at 0x130 (0x70 B header, nodes ptr 0x50, GTA V/Bullet node rules, no subtree headers); polygon bytes 0-2 = convex dihedral angle * 255/180 (0 flat/concave, 0xFF open edge), byte 3 kind. Donor for unknown fields: `donor_colliders/prefab_am_Chickee_part005.#dr` (3 mesh children = collision roles). OpenRAGE source (github Two-Play/openrage, rage-formats/src/collision/bn6.rs, ybn_write.rs) was the starting point.

**Why:** user wants the real Dust 2 with "perfect hitbox"; earlier ChatGPT/Gemini attempts gave up and built fake prop arenas (user hated that). Also found: archetype copied from donor kept donor `physicsDictionary` — must point to the model itself or the new collision is ignored.

**How to apply:** limits per bound: at most 32767 polygons and 32767 vertices (i16 neighbours), drawable geometry at most ~65535 verts/tris. Current map build: `python build_dust2_cs2.py` in cs2_x_gta6 (official CS2 export, 32 tiles cs2_d2_00..31, per-tile collision, all archetypes via map_types.add_many). Older single-model build_dust2_real.py is superseded. In-game collision was confirmed working on 2026-12-17 (user: "it's good"); the tiled build was not yet tested in game as of 2026-12-18 — see `cs2-x-gta6-goals`.

---


Decoded 2026-12-18 while making the CS2 Dust 2 map textured (`cs2-x-gta6-goals`).

- Model texture refs: shader texture record +48 -> asset; asset-16 kind (6 = by key), asset-8 = joaat(texture name), asset+8 = mm3_64(name) (lowercase). No GTA VI model embeds pixel data (shader group +8 holds an empty dictionary).
- `.#td` layout + writer: `cs2_x_gta6/cs2_map_import/td_write.py` (BC1/BC3 via Pillow DDS encoder, 4 KiB GPU tiles, mips). Tiling port: `gpu_tiles.py` — untile verified byte-exact vs OpenRAGE DDS export on BAN_SAFE.#td.
- RSC8 version nibbles (sys, gfx): drawable B,1; .#typ 0,3; .#td 0,3. Read from the encrypted RPF9 table with `cs2_x_gta6/tex_re/rpf9_flags.py <archive> <nested archive offset> <sys size> <gfx size>` (offsets from OpenRAGE's index sqlite in %LOCALAPPDATA%/openrage).
- Script natives: TXD::REQUEST_STREAMED_TXD / HAS_STREAMED_TXD_LOADED / DOES_STREAMED_TXD_EXIST take u64 mm3_64(dict name).
- OpenRAGE refuses loose GTA VI .ztd ("unsupported texture dictionary version 3"); use td_write.read_back to check.

**Status (2026-12-18), CONFIRMED IN GAME:** Replacing pixels of an EXISTING pool texture works (`cs2_map_import/ttpf_patch.py`, in place, backup json; restore: `python ttpf_patch.py restore <json>`). Test: palette key 0xe017892000799099 in data/ttdb/weapons/ttdb_weapons.ttpf (256� BC1_SRGB, 7 mips, mode 4 = 4 KiB tiles, 2 zlib chunks) -> map showed test colours. Currently patched; backup cs2_x_gta6/backups/weapons_palette_patch.json.
Did NOT work: loose .ztd (loads, never used, even with archetype +116 = textureDictionary); textures APPENDED to a pool with new keys (ttpf_write.py; ignored, maybe the 24-byte/texture block after keys is a checked hash). platform.ttpf restored to original.
Plan: hijack existing pool textures (zlib codec only, packed result must fit the chunk's file range) as a CS2 texture atlas; keep CS2 UVs.

**Textured build (2026-12-18):** `python build_dust2_cs2.py --textured` (game must be closed). CS2 export with materials: cs2_map_import/cs2_export_mat (S2V `--gltf_export_format gltf --gltf_export_materials`). Non-repeating materials -> 2048 atlases, repeating -> own texture; textures written into stock slots from tex_re/hijack/candidates.json (ttpf_scan.py; interiors/maps/terrain only), softened (fewer colours / half detail) when the zlib result doesn't fit the slot's room. Pool backups: cs2_x_gta6/backups/texture-pools (restored automatically on rebuild; `hijack.restore_all`). Body shader: diffuse -> slot key (check value 0 unless known in pairs.json), normal 1E77BF4C -> shader 1's flat 4x4, spec from palette. Vertex buffer +124 = texture-coordinate scale (widened per buffer). First run: 125 textures, 156 pieces (16 collision-only cXX, 140 picture vXXX). In-game result pending.

**In-game findings (2026-12-18):** check value (joaat at asset-8) does NOT matter (0 works). Textures in maps/terrain/interiors pools are NOT found (white) at the map's location; weapon_liveries and props pools are (tested with stock camo + prop textures). hijack.PREFER = weapon_liveries, props. Textured pieces need collision spanning their bounds (two 1 cm triangles at bbox corners) or the game culls them / GET_CLOSEST_OBJECT_OF_TYPE r=32 misses them; arena falls back to r=400. Build limit BUILD_LIMIT_SEC=360 in cs2_dust2.luau. VISE hot-reloads scripts on save (don't edit mid-build).

**Map build findings (2026-12-18, later):** ttpf chunk word pad (bits 52-63) must be updated when a replacement stream is longer than the old one (else noise/white). vehicles/ pools work as extra slots (bike textures excluded via tex_re/hijack/bike_keys.json; untested in game until this build). CS2 csgo_effects materials (dust_001 haze) render as solid tan slabs: skip by shader. Drawables must hold the mesh in LOD0 only (lod dist 9000+): 4 identical LODs quadrupled VRAM and made textures unload (white). Full CS2 detail = 5.5M tris incl. back sides, 280 MB of pieces.

---


State at end of 2026-12-19 session (user went to sleep frustrated: "nothing is working out after the map").

**White textures** (`gta6-texture-format`):
- Some surfaces white at ALL distances: truck (atlas 19, props_0_3), its wheels (50), T-spawn upper floor + corridor/room floors (texture unconfirmed; asphalt 67 suspected). Truck looked pale blue far, white close -> only full-size level fails?
- Others just stream in late (car white->yellow approaching) = normal.
- Fixed one real bug: chunk word pad max 4095 so the game read up to 290 KB of zeros after zlib streams. `ttpf_patch.fill_stream` pads streams with empty stored deflate blocks; `cs2_map_import/refill.py` re-packed 392 chunks in place. Did NOT fix the white surfaces.
- Tools: `check_levels.py` (decodes every mip as stored, strict zlib), `mip_probe.py paint/restore` (per-level solid colours + per-texture pattern; backups in backups/mip_probe). Probe was painted then RESTORED untested - next step is to repaint (19 67 140 88 120 39) and get in-game screenshots.
- Pool record fields c>>21 and d differ by slot size (2048 slots: 0/0; 1024: 0x503/0x00b00106; 512: 0x41/0x00b800d4) - unexplained.

**CS2 movement**: now its own script `10_Vodka/scripts/cs2_move.luau` (+ lib/cs2_movement.luau), so editing it mid-game reloads only it, never the map. SET_ENTITY_VELOCITY on foot is overridden by GTA (measured = GTA's speed). DualSense stick read via PAD::GET_CONTROL_NORMAL(0, 0x4D8FB4C1 / 0xFDA83190, y inverted) works; WEAPON::GET_SELECTED_PED_WEAPON("h->u32") works. GTA default on-foot gait was walk (~1.8 m/s). Latest untested change: ground_mode "rate" = SET_PED_MIN_MOVE_BLEND_RATIO(run) + SET_PED_MOVE_RATE_OVERRIDE feedback to weapon speed.

**Keys**: Insert = VISE menu, F1/F2 = Kerosene cams, R1+Left = VISE menu; with VISE menu open, pad buttons toggle scripts on/off (reloads the map). Movement: R1+Square / Z. Guns: R1+Triangle or 1/2/3.

**Why:** pick up here next session without re-deriving.
**How to apply:** never edit cs2_dust2.luau or its libs while the game runs (map reload); cs2_move is safe to edit live.

---

## Where it stopped (2026-12-19)

- Working: the real de_dust2 (367 pieces, 206 textures, 5.6M triangles) with CS2's own collision, skybox, round timer, money, buy menu, HUD, GTA SWAT bots, bike, gun swap (1/2/3).
- Not solved: some map textures stay white at every distance (truck atlas, T-spawn upper floor, corridor floors). Files decode cleanly (`check_levels.py`), so the game rejects something we don't know yet. `mip_probe.py paint` was the next test: each mip level a different colour, to see which level the game refuses.
- Not solved: CS2-style movement. On foot GTA's locomotion overrides SET_ENTITY_VELOCITY (measured speed = GTA's own). Last idea, untested: hold the run gait with SET_PED_MIN_MOVE_BLEND_RATIO and trim speed with SET_PED_MOVE_RATE_OVERRIDE (`vodka_scripts/lib/cs2_movement.luau`, ground_mode "rate").
- Hard limit: the game shows at most 379 map pieces.
- Not started: CS2 gun models, T vs CT gameplay, CS2 character skin in game, CS2 animations (see the FINDINGS files for routes and estimates).
