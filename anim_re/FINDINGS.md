# CS2 animations on GTA VI peds: feasibility findings (animations only)

Build: GTA VI Xbox 1.0.2.1. Nothing was installed or written into the game. All output is under `anim_re/`.

## TL;DR

* **The GTA clip format is decoded.** A `.#cd` clip dictionary is an RDR2-style crClipDictionary inside an RSC8 resource. Bones are identified by `joaat(lowercase bone name)`. Compression uses a GTA V/RDR2-style "sequence block" with 11 channel kinds. `gta_cd_decode.py` reads real files correctly: 8,580 decoded rotation samples are within 7e-5 of unit length, and every block's parameter area ends exactly at its frame data. OpenRAGE 0.9 evaluates every track of the same files with 0 errors.
* **Writing a `.#cd` looks doable.** The simple channel kinds (static, quantized, cached-quaternion) are enough, and real files use them. Two header values are unknown (a per-block hash and a per-animation track-set signature). The safest way round them is to **reuse a donor animation's exact track list** and only re-encode the values.
* **GTA VI has no GTA V clipset natives.** `SET_PED_MOVEMENT_CLIPSET`, `SET_PED_WEAPON_MOVEMENT_CLIPSET`, `SET_PED_STRAFE_CLIPSET`, `SET_WEAPON_ANIMATION_OVERRIDE`, `TASK_PLAY_ANIM` and `TASK_MOVE_NETWORK*` are all absent. Locomotion is **motion matching**: `.#pm` motion dictionaries plus `.#mmd` motion-matcher databases, picked through motion types, walk styles and emotional presets. The clip set table is compiled and its names are hashed. **Swapping in a "CS2 clipset" the GTA V way is not possible.**
* **CS2 side works.** Source2Viewer-CLI exports CS2 AnimGraph2 clips (`.vnmclip_c`) straight to glTF on the 75-bone CS2 worldmodel skeleton. The locomotion clips are in-place loops at 30 fps.
* **Recommended route:** a **script-puppeted bot**. Turn off the bot's GTA locomotion and AI animation, move it from script, and play our own CS2 clips (converted to one custom `.#cd`) with `PLAY_ENTITY_SCRIPTED_ANIM` and anim filters for the upper/lower body. That way no GTA movement animation shows. The alternative (overwriting GTA locomotion clips in place) would also change every NPC that uses those clips, and GTA transitions you did not replace would still show.

---

## 1. GTA side: clip dictionaries

### Where they are
`anim.rpf` holds 52,923 `.#cd` clip dicts, 8,440 `.#pm` motion dicts, 142 `.#mmd` motion-matcher DBs, 16,491 `.#ascd` and 6,332 `.#as` (anim scenes), 324 `.mrf` (MoVE networks, `anim/networkdefs.rpf`), plus `.#rd` rigs and `.#mt` PSO metadata.
Archives that matter:

| archive | what |
|---|---|
| `anim/ingame/gameplay/locomotion/clip_male_generic.rpf` (2,245 dicts) | `gameplay@locomotion@male_generic@{normal,combat}@{standing,crouching,prone}@{idle,walk,run,…}` |
| `anim/ingame/gameplay/clip_ai_combat.rpf` (1,893) | `gameplay@ai_combat@{gang_m,cop_m,amb_m,…}@{longarm,shortarm,shotgun,smg_*}@base@{standing,crouch_low}@{aim,hold,ready_fire,reload,…}` |
| `anim/ingame/gameplay/clip_combat.rpf` (2,306) | player/generic weapon clips, e.g. `gameplay@combat@weapon@autorifle@carbine_01@reload@…` |
| `anim/ingame/gameplay/traversal/clip_generic_jump.rpf` | jumps (`gameplay@traversal@generic@jump@…`) |
| `anim/motions/gameplay/...` | the matching `.#pm` motion dicts (same names) |
| `anim/motionmatchers/gameplay_locomotion.rpf` etc. | `.#mmd` motion-matcher DBs |

Dict names use `@` where GTA V used `/`. All 10,413 weapon, combat, crouch, jump and strafe dict/motion names (with sizes) are in `gta/gta_weapon_loco_dicts.txt`. The gang ai_combat set is in `gta/ai_combat_gang_longarm_shortarm.txt`.
OpenRAGE can list clips: `openrage clips <vpath>` (set `OPENRAGE_GAME_DIR` to the game folder). It can also evaluate them: `openrage verify --animations <vpath>`.

### Container
`openrage extract` writes the decompressed system section. Pointers are 64-bit with base `0x50000000`, and there are no vtables. Re-packing works like the project's other RSC8 files (`cs2_map_import/rsc8.py`). The layout below matches OpenRAGE `rage-formats/src/anim/clip6.rs` + `clip.rs` (GPL, read on GitHub), and was checked on real files with `gta_cd_decode.py`.

**Dictionary (root, offset 0):** `+0x00` u64 = 0, `+0x38` ptr to name, `+0x48` ptr to clip hash buckets, `+0x50` u16 bucket count, `+0x70` ptr to anim-dict table, `+0x78` u16 count.
Bucket entry: `+0` u32 hash, `+8` ptr object, `+0x10` ptr next. Anim-dict table entry (16 B): `+0` ptr to embedded anim dict (0 means external `.#ad`), `+8` u32 hash. The embedded anim dict has its own buckets at `+0x48/+0x50`.

**Clip (kind 2 = "parts"):** `+0x20` u32 kind = 2, `+0x28` ptr to name (`pack:/move_ref.clip`) or ≤24 B inline, `+0x68` ptr to parts, `+0x70` u16 count.
Part (0x18): `+0` ptr layers, `+8` u16 n, `+0x10` f32 duration. Layer (0x38): `+0` ptr anim (0 means external, then `+8` hash), `+0x28` start, `+0x2C` end, `+0x30` rate.
Clip tags and properties (phase/foot tags and so on) are **not decoded** yet.

**Animation:** `+0x10` u32 (refcount-like), `+0x18` ptr back to the anim dict, `+0x20` flags (0x140 or 0x150), `+0x24` u16 frames, `+0x26` u16 frames/block, `+0x28` f32 duration, `+0x2C` u32 **track-set signature?** (identical in every dict for the same track list; unknown how it is computed), `+0x30` ptr path, `+0x48` u32 total block bytes, `+0x50` ptr block-pointer array, `+0x58` u16 n, `+0x60` ptr track table, `+0x68` u16 n.
Track (12 B): `bone hash, track-type hash, format` (0 = quat, 2 = vec3, 3 = vec2, 4 = float).
Track types: `boneRotation 0x98E1750C`, `boneTranslation 0xF791A95F`, `boneScale 0x7AAA9F60`, `genericControl 0x2DEEFADD`, `genericTranslation 0xF5C3A5B6`, `cameraTranslation 0x6DDEF121`. Mover and other tracks (0x103CA38A, 0x60D0644C, 0x7E58C0A0, …) are on bone 0 and their names are unknown.

**Bones:** the bone id is `joaat(lowercase name)`. Checked against the 619-bone skeleton exported from `packs.rpf/.../metaped_fragments.rpf/ambient_malebody.#ft`: all body tracks resolve. The unresolved ones are facial bones and generic controls. Bone list: `gta/gta_skeleton_nodes.txt`. Core bones: `SKEL_ROOT, SKEL_Pelvis, SKEL_Spine_Root, SKEL_Spine0..6, SKEL_Neck0..2, SKEL_Head, SKEL_{L,R}_{Clavicle,UpperArm,Forearm,Hand,Finger00..43,Thigh,Calf,Foot,Toe0}`. Clips also animate **many helper bones** that engine systems read: `OH_Mover, OH_FacingDir, OH_TorsoDir, OH_PrimaryAimDirection_01/02, OH_HipsDirection_*, IK_{L,R}_{Hand,Foot}, PH_{L,R}_Hand, WH_*_Hand, PH_*_GroundReference`, and others.

**Clips are time-ranges over shared "streams".** Each dict packs all its clips into up to 3 animations: `biped_q5@biped@0@30_0.anim` (body, 30 fps, about 110–180 tracks), `…_1.anim` (6 tracks, 15 fps) and `…_2.anim` (38 tracks, 10 fps). A clip's part has one layer per stream with its own start, end and rate (1, 2 or 3). In other words: animation LOD by sample rate. OpenRAGE notes a part with one layer plays that animation directly, so a custom dict could use a single 30 fps stream.

**Sequence block** (one per `frames/block` frames; the last frame of a block repeats as the first of the next):
`+0x00` u32 unknown hash (not CRC32 of the data), `+0x04` data_len, `+0x0C` frame_offset, `+0x10` data_len+0x20, `+0x14` u16 = 2, `+0x16` u16 frames, `+0x18` u16 frame_len (bytes per frame = ceil(frame_bits/32)*4), `+0x1A..0x1D` unknown, `+0x1E` u8 = 11 (kind count). Data starts at `+0x20`.
Data = [parameters, kind-major] [per-frame bitstream at frame_offset, stride frame_len, LSB-first] [channel list: 11 × u16 counts, then u16 items `track<<2 | component`, each kind padded to a multiple of 4].
Channel kinds: 0 static quat (xyz f32, w = +sqrt(1-x²-y²-z²)), 1 static vec3, 2 static float, 3 raw float (32 frame bits), 4 quantized (`bits,quantum,offset`, value = q*quantum+offset), 5 indirect quantized (table of values + per-frame index), 7/8 cached quaternion (three stored components; the missing one is derived and goes at the index given by the item's low bits), 10 packed (GTA VI only, delta-coded; not implemented in my reader), and 6/9 unused in GTA VI.
Kinds seen in the sampled files: 0, 1, 2, 4, 5, 7. Frame rate is 30 fps for the main stream.

## 2. Clip sets, motion sets, and which natives control a ped's animation

* `anim/clip_sets/runtime_clip_sets.#mt` (PSO, 9 MB) is a **compiled** clip set table: 66,908 hash-keyed entries plus fallback and indirection tables. There are no readable clipset names. `motion_sets.#mt`, `motionmatcher_sets.#mt`, `posematcher_sets.#mt`, `rig_sets.#mt` and `retargetdatas.#mt` are the same kind of table. XML dumps are in `gta/meta/`.
* `common.rpf/data/ai/weaponactionindices.meta` (`CWeaponActionHashToIndexMappings`, RDR2-style weapon "action" system: `WACV_GUN_ARM_*` clipset slots and so on) and `common.rpf/data/ai/aimupperbodydata.meta` (aim upper body) are readable text. Extracted to `gta/common/`.
* **I could not list real GTA VI clipset names for rifle/pistol strafing.** GTA VI does not expose them as strings, and there is no `SET_PED_*_CLIPSET` native to pass them to. The usable names are **dictionary names** (hashed with joaat when passed to natives), e.g. `gameplay@ai_combat@gang_m@longarm@base@standing@aim@run@stance_lw`, `…@hold@…`, `…@shortarm@base@standing@aim@idle@stance_lw`, `gameplay@locomotion@male_generic@combat@standing@walk@crossing@stance_neutral`.
* Natives (from `10_Vodka/profiles/natives.1.0.2.1.json`; full filtered list in `gta/natives_anim.txt`, signatures in `gta/native_sigs_anim.txt`):

| purpose | native (hash) |
|---|---|
| stream a dict / clip set (**arg is a u32 joaat hash, not a string**) | `STREAMING::REQUEST_ANIM_DICT 0xCDE06B4B579D5D52`, `HAS_ANIM_DICT_LOADED 0xFF64BF35D8009017`, `DOES_ANIM_DICT_EXIST 0xF280EAF2AC80BB34`, `REMOVE_ANIM_DICT`, `REQUEST_CLIP_SET 0x857DFED91089EE4A`, `HAS_CLIP_SET_LOADED 0x25E33C4DE0DC2949`, `_REQUEST_COMPOSITE_CLIP_SET 0x8C866061FC2240D2` |
| play a clip (replaces TASK_PLAY_ANIM[_ADVANCED]) | `TASK::PLAY_ENTITY_SCRIPTED_ANIM 0xB818030E885E113A` (takes a ScriptedAnimParams struct; layout not mapped yet, Vodka notes say pos at +0x58, rot at +0x68) plus anim node builders `_CREATE_ANIM_CLIP_NODE 0xBEE6BB07F211EB2A`, `_CREATE_ANIM_CLIP_NODE_FROM_DICTIONARY 0x2D63BC57552DFC2E`, `_CREATE_ANIM_MOTION_NODE 0xE977B07DE268D581`, `_CREATE_ANIM_MOTION_PARAMS`, `SET_ANIM_FILTER 0x4EF83194F9141FBD`, `SET_ANIM_RATE 0xA69487C411F10BD8`, `STOP_ANIM_TASK 0x2BF15FF56800C95E`, `STOP_ANIM_PLAYBACK`, `IS_ENTITY_PLAYING_ANIM 0x593B6EB7211B62A3`, `GET_ENTITY_ANIM_CURRENT_TIME`, `STOP_ENTITY_ANIM` |
| locomotion style (motion matching) | `PED::_SET_PED_DESIRED_LOCO_MOTION_TYPE 0x13334B63760A1852` / `_CLEAR_… 0x2705DD77A70824A4`, `_REQUEST_PED_VIA_MOTION_TYPE_ASSET 0x656E61FC0815DAF4`, `HAS_MOTION_TYPE_ASSET_LOADED 0x5E332FCB7AB4364E`, `_SET_PED_WALK_STYLE 0x8FF7D24E3A0C8899`, `_PED_EMOTIONAL_PRESET_LOCO_MOTION 0xB74A8687554FAF25`, `_PED_CLEAR_LOCO_MOTION 0xD45080B26CA3091B`, `FORCE_PED_MOTION_STATE 0xB0A8F2350D769A2F`, `TASK_FORCE_MOTION_STATE 0x0010E854B0FA91E5`, `TASK_SET_CROUCH_MOVEMENT 0x19790927DA74AB5D`, `_ENABLE_PED_COMBAT_STANCE 0xD7E6EB2F7F2ABEB3`, `SET_PED_MOVE_RATE_OVERRIDE`, ped blackboard setters (`_SET_PED_BLACKBOARD_BOOL/FLOAT/HASH`) |
| combat actions | `TASK_SHOOT_WITH_WEAPON 0xD675188DF7556A17`, `TASK_RELOAD_WEAPON 0xA94632D29D2D6E90`, `_TASK_PLAY_JUMP_VARIANT 0xD55E176AFBCE32A7`, `TASK_GO_TO_COORD_WHILE_AIMING_AT_ENTITY 0x152651B84D5E9BBB`, `_SET_PED_FORCE_AIM` |
| **absent in 1.0.2.1** | `SET_PED_MOVEMENT_CLIPSET`, `SET_PED_WEAPON_MOVEMENT_CLIPSET`, `SET_PED_STRAFE_CLIPSET`, `SET_WEAPON_ANIMATION_OVERRIDE`, `SET_PED_ALTERNATE_MOVEMENT_ANIM`, `TASK_PLAY_ANIM`, `TASK_MOVE_NETWORK_BY_NAME` |

**Three ways to replace a ped's whole locomotion:**
1. **Overwrite clips in place.** Re-encode CS2 poses into existing GTA dicts (same dict and clip names, durations and track lists), so motion matching still picks clips by the original `.#mmd` features but plays CS2 poses. The catch: locomotion is spread over thousands of dicts (starts, stops, turns, reversals, stances, slopes), so anything not replaced still shows GTA motion. It also changes every ped that uses those dicts. `.#pm` and `.#mmd` formats are unknown (OpenRAGE: "what [motions] hold besides their name and length is not known").
2. **Swap the motion type or matcher.** That would need new `.#mmd` databases (precomputed pose and trajectory features). The format is unknown, so this is not feasible now.
3. **Script puppet (recommended).** The bot ped gets no GTA locomotion or AI animation tasks. Script moves it (coords/velocity along our Dust2 nav), picks the CS2 state (idle, walk or run in 8 directions, crouch-walk, jump/inair/land, turn-in-place), and plays our clips: the lower body from the locomotion clip, and the upper body (aim, shoot, reload, draw) through `SET_ANIM_FILTER` layers. This is the same split CS2's own animgraph uses. No GTA animation shows, and NPCs are untouched. To do first: map the `PLAY_ENTITY_SCRIPTED_ANIM`/ScriptedAnimParams layout (by disassembling a game script that calls it), and find a way to ship one new `.#cd` (for example by hijacking an unused dict name, as the map work does).

## 3. CS2 side

* CS2 uses AnimGraph2: clips are `.vnmclip_c`, graphs are `animation/graphs/worldmodel/worldmodel*.vnmgraph_c` (`worldmodel_locomotion.vnmgraph+{rifle,pistol,knife}`, `worldmodel_gun.vnmgraph+<weapon>`, `worldmodel_knife…`, `worldmodel_grenade…`), and the skeleton is `animation/skeletons/characters/worldmodel.vnmskel_c`. T and CT share one third-person animation set; the agent models are `characters/models/tm_*` and `agents/models/tm_*`.
* Full list: `cs2/cs2_world_anim_list.txt` (1,444 world-model clips). The complete VPK listing is in `cs2/pak01_list.txt`.
  * **Locomotion, per class** `_default_{rifle,pistol,knife}` (about 195 each): `idle`, `idle_crouch`, `idles`, `walk_{n,ne,e,se,s,sw,w,nw}` (+ `_fwd/_bck/_mir` variants), `run_*` (8 directions + variants), `crouch_*` (8 directions), `jump_{n,e,s,w,stand}` (+`_trnch`), `jump_crouch_*`, `inair_*`, `inair_crouch_*`, `turn_{left,right}_{23,34,45}[_crouch]`, `turn_*_loop_{23,45,90,180}[_fast][_crouch]`, `planted_*` (foot-plant direction changes), `ladder_*`. Knife adds `frontstab/backstab/frontswing…`.
  * **Per weapon** (`rifle_ak`, `rifle_awp`, `pistol_glock`, `pistol_deagle`, … 26 rifles/SMGs/shotguns/MGs and 12 pistols): `draw`, `draw_crouch`, `idle`, `idle_crouch`, `shoot`, `reload`, `reload_crouch`, `reload_empty*`, `*_silent`. Some have `+non_additive` variants, meaning the base files are additive.
  * **Shared:** `jump_additive*` (start/land, crouch, per class), `flinch_*` (by hit zone, per class), `death_*`, `death_poses_*`, `defuse_*`, `flashed`, `breathing`. Also `equipment/c4` and `grenade/*`.
  * **Aim:** there are no aim-pose clips. CS2 aims procedurally in the graph (spine/arm IK toward the aim target), so on GTA aim pitch and yaw would also have to be procedural (script-driven additive spine rotation or bone override), or we bake a few pitch poses ourselves.
* **Export works.** `Source2Viewer-CLI -i pak01_dir.vpk -f <clip path> --gltf_export_format glb --gltf_keep_all_keyframes -o anim_re/cs2/gltf/` wrote `run_n_rifle`, `crouch_n_rifle`, `idle_rifle`, `jump_n_rifle` (from `_default_rifle`), `reload_ak` and `shoot_ak` (from `rifle_ak`) to `cs2/gltf/animation/anims/world/rifle/...`. Each has the full 75-bone worldmodel skeleton: `root_motion, pelvis, spine_0..3, neck_0, head_0, clavicle/arm_upper/arm_lower/hand_{L,R}`, 15 finger bones per hand, `leg_upper/leg_lower/ankle/ball_{L,R}`, `wpn*`, `attach*`, `camera`. The exports have 150 TRS channels, 30 fps, meters (pelvis about 0.97 m high), and the locomotion loops are **in place** (root_motion constant). Durations: run_n 0.733 s, crouch_n 0.8 s, jump_n 0.4 s, reload_ak 2.43 s, shoot_ak 0.77 s.

**Bone mapping (CS2 → GTA), first pass:** root_motion→OH_Mover / mover track, pelvis→SKEL_Pelvis, spine_0..3 spread over SKEL_Spine_Root+Spine0..6 (GTA has 8 spine bones against CS2's 4), neck_0→SKEL_Neck0..2, head_0→SKEL_Head, clavicle→SKEL_*_Clavicle, arm_upper→SKEL_*_UpperArm, arm_lower→SKEL_*_Forearm, hand→SKEL_*_Hand, finger_thumb_0..2→Finger00..02, index/middle/ring/pinky (meta,0,1,2)→Finger10..13/20..23/30..33/40..43, leg_upper→SKEL_*_Thigh, leg_lower→SKEL_*_Calf, ankle→SKEL_*_Foot, ball→SKEL_*_Toe0, wpnHand_R/wpn→PH_R_Hand/WH_R_Hand. Rest poses differ, so the retarget has to work in world or model space and convert back to GTA local rotations. The helper bones (IK_*, OH_*Direction*, PH_*) need values too, e.g. copied from a matching GTA clip or derived from the hands and feet.

## 4. Verdict

**Decoded:** dictionary, clip, part/layer, animation, track table and block header fields that matter; bone ids (joaat names); all channel kinds except packed (10) in my Python reader (OpenRAGE decodes 10 too); the multi-stream LOD scheme; 30 fps. CS2 clip export with skeleton works.

**Unknown or risky:**
* the per-block hash (`+0x00`) and per-animation `+0x2C` signature; avoid computing them by reusing a donor animation's track list;
* the anim `flags` and the block bytes `+0x1A..0x1D`;
* clip tags and properties (foot phases, events);
* `.#pm` motion dicts and `.#mmd` matcher DBs (needed only for route 1 or 2);
* the `PLAY_ENTITY_SCRIPTED_ANIM` param struct;
* how to add a new dict to the game versus hijacking an existing name;
* procedural aim.

**Estimate for one retargeted CS2 clip dictionary written in GTA format** (single 30 fps stream, kinds 0/1/2/4/7, donor track list): about **2–4 days** for the writer with round-trip checks against `gta_cd_decode.py`, plus **2–4 days** for the CS2→GTA retarget (rest-pose fix, spine distribution, fingers, helper bones). A first in-game test of one looping clip on one ped through `PLAY_ENTITY_SCRIPTED_ANIM` (struct RE plus hijack install) adds **3–7 days** and is the least certain part. A full CS2 bot set (rifle and pistol locomotion, jump, crouch, per-weapon shoot/reload/draw, aim) on top of that is **2–3 more weeks**. This is a moderate risk, mostly integration rather than format. Overwriting GTA's own locomotion so stock AI uses CS2 motion is a much larger and riskier job, because of motion matching.

## Files made
* `anim_re/gta_cd_decode.py`: `.#cd` reader (dict, clips, anims, tracks, blocks, channel decode). `python gta_cd_decode.py <extracted .#cd> [--bones]`
* `anim_re/gta/raw/`: 2 extracted sample dicts and 1 `.#pm`. `gta/meta/`: anim PSO metadata (+XML). `gta/common/`: extracted `common.rpf` (text metas).
* `anim_re/gta/ambient_malebody.glb` and `gta_skeleton_nodes.txt`: GTA male ped and its 619-bone skeleton.
* `anim_re/gta/natives_anim.txt`, `native_sigs_anim.txt`, `gta_weapon_loco_dicts.txt`, `ai_combat_gang_longarm_shortarm.txt`, `aim_def_front_tracks.txt`.
* `anim_re/cs2/cs2_world_anim_list.txt`, `pak01_list.txt`, `cs2/gltf/.../*.glb` (6 exported CS2 clips).
