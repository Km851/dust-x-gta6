# CS2 Phoenix -> GTA VI character: feasibility findings (2026-12-19)

Nothing was written to the game or the Vodka folder. Everything here is read-only analysis.

## 1. GTA VI skinned clothing piece (Lucia)

Piece used: `packs.rpf/packs/base/models/metapeds_player.rpf/player_story000_00_shortschinos_fr1_000_slim_hw_high_full.#dd`
(copy in `gta_raw/`). RSC8 sizes come from the encrypted RPF9 table (`scripts/rsc_sizes.py`): sys 22960, gfx 188160,
flags `0x59bb / 0x2df01`, so the version nibbles are **B,1**, the same as static drawables. The body fragments are `.#ft` with nibbles 6,2.

**Container.** A drawable dictionary: name hashes at +32, drawables at +48, counts at +40/42/56/58. It holds **1 drawable**
(hash `0x800c1d88`). At +64 it has a count (51) of 80-byte **garment bone records** starting at sys 0x50.
`zdr.Drawable` reads the drawable unchanged (LOD0 1367 verts, 1238 tris; LOD1 678 verts). OpenRAGE decodes it fully:
"1367/1367 vertices ready". glb export: `gta_glb/lucia_shorts.glb`.

**Vertex layout** (de-interleaved, each slot is a block in one buffer; header at buffer+96: bias xyz, +108 axis order, +112 scale xyz, +124 UV scale):

| slot | size | enc | meaning |
|---|---|---|---|
| 0 | 8 | 16 | position, fixed point 24/24/16 bits, bias+scale (same as static) |
| 4 | 4 | 41 | normal, packed ~10:10:10 (unorm*2-1 gives length about 1, not exact; exact packing **unknown**) |
| 9, 11 | 4 | 24 | tangent frame? (both slots hold identical bytes; **unknown**) |
| 16, 17 | 4+4 | 28 | **blend weights**, 8 x u8, sum = 255 exactly |
| 20, 21 | 4+4 | 30 | **blend indices**, 8 x u8, an index into the model's bone-hash list |
| 24, 25, 26 | 4 | 28 | vertex colours (24 = shading, as on static meshes) |
| 28, 29, 31 | 4 | 38 | UVs, snorm16 x2 * scale(+124) |
| 30 | 8 | 16 | UV as float2 |
| 33 | 16 | 2 | **unknown** (not plain floats; possibly cloth or morph data) |

Up to 8 influences per vertex (mean 6.0, histogram 3..8). The enc-62 variant (one u8 bone, no weight) also exists.

**How bones are referenced.** Model+20 is the bone count it uses (42) and model+40 is a **list of u32 joaat(bone name)**, sorted.
Blend indices point into that list, **not** into a skeleton. All 42 hashes resolve in the body skeleton. Notably they are almost
all **helper bones** (`BM_*`, `MH_*`, `RB_*`: e.g. BM_L_Thigh, MH_L_Butt, RB_L_Thigh02, BM_Stomach). Not one `SKEL_*` bone is
weighted directly. Those helpers are driven at runtime from the SKEL bones.

**Skeleton.** The skeleton is **external**. The drawable's own skeleton pointer (+24) holds only 16 local `GM_L01_*` garment bones
(parent -1; bone+44 = hash of the body bone they attach to, e.g. SKEL_L_Calf). OpenRAGE's "612 bones" = 596 body bones + those 16.
Bone record (80 bytes): quat, translation +16, joaat(name) +28, scale +32, attach-hash +44, name ptr +48, sibling/parent +68/+70,
index +72, tag (16-bit) +74. **bone hash = joaat(name)**, verified.

**Where the ped skeleton comes from.** It comes from `packs.rpf/packs/base/data/metapeds.#mt` (2714 metaped items; XML in
`gta_raw/metapeds_mt.xml`). Field `hash_93124EBD` = mm3_64(body fragment name) in
`packs/base/models/metaped_fragments.rpf`:
- Lucia `player_story000_00` -> `ambient_femalebody.#ft` (596 bones)
- Jason `player_story000_01` -> `ambient_malebody.#ft` (560 bones)
- 1491 peds use malebody and 906 use femalebody. Only a few use others (xxl, bb, kid, infant).

Bone lists: `gta_skeleton_femalebody.txt`, `gta_skeleton_malebody.txt` (name, joaat, tag, parent, bind world pos).
Male prefixes: 131 BM, 129 MH, 78 SKEL, 51 PH, 46 FB (face), 40 OH, 23 HH, 22 RB, plus IK/EO/etc.
The core chain matches GTA V: SKEL_ROOT, Pelvis, Thigh/Calf/Foot/Toe0, Spine_Root, Spine0-6 (7 spine bones),
Clavicle/UpperArm/Forearm/Hand, Finger00-43, Neck0-2, Head. The skeleton origin is at the hips (feet at z of about -0.96), Z-up.

**Differences from static drawables.** Same resource version, same LOD/model/geometry/cluster layout, same position encoding
(`drawable_write.py` concepts carry over). The new parts are: the dictionary root, the per-model bone-hash list (+40) and bone count
(+20), the weight/index slots, extra UV/tangent/unknown slots, local garment bones, and the garment-record table.

## 2. CS2 Phoenix

Note: `characters/models/tm_phoenix/*.vmdl_c` are 4.8 KB **stubs** (an orange cube). The real models are `agents/models/tm_phoenix/*.vmdl_c`.
Exported `agents/models/tm_phoenix/tm_phoenix_varianta.vmdl_c` with materials and animations ->
`cs2_phoenix/agents/models/tm_phoenix/tm_phoenix_varianta.gltf` (189 MB plus a 112 MB .bin, because of the animations). Summary: `cs2_phoenix/phoenix_summary.txt/.json`.

- **Skeleton:** 86 joints (glTF skin 65). root_motion, pelvis, spine_0-3 (4 spine bones), neck_0, head_0, clavicle/arm_upper/arm_lower/hand,
  5 fingers x (meta, 0, 1, 2), leg_upper/leg_lower/ankle/ball, twist bones (arm_upper/lower _TWIST/_TWIST1, leg_upper_TWIST/1, head_0_TWIST),
  scapula_L/R, scap_AIMUP, scap_L/R_AIMAT, jiggle_primary, wpnPivot/wpn (weapon attach), eyeballs, eye_target. Y-up, metres, faces +Z, A-pose.
- **Meshes** (all on that skin, at most 4 weights, so they fit GTA's 8): thirdperson_body = 4 parts: bare_arm_103 (622 v),
  balaclava_varianta_103 (1395 v), legs_variantc (3248 v), body_varianta (4072 v); thirdperson_default_gloves (2125 v);
  first-person arms/sleeves (not needed). About 11.5k verts / 17.7k tris for the third-person set.
- **Textures:** color/normal/AO/metal PNGs for body_varianta, legs_variantc, balaclava_varianta_103, bare_arm_103, glove_fullfinger (in the same folder).
- **Animations: yes, they came with it.** 2192 clips are embedded: world (third-person) rifle 347, pistol 250, knife 267, shared 76
  (deaths, flinches, defuse, flashed), grenade 16, equipment 19; viewmodel and UI clips too. Every world clip animates the same 86-joint skeleton
  (172 channels = rotation and translation per joint; weapon clips add weapon-bone channels). Verified: walk_n_rifle, run_n_rifle,
  crouch_n_rifle, jump_n_rifle, shoot_ak, reload_ak.
  Full list of animation resources: `cs2_phoenix/cs2_world_animation_list.txt` (1444 .vnmclip, 71 .vnmgraph, 70 .vnmskel).
  Per gun: draw/idle/idle_crouch/reload/reload_crouch/shoot (e.g. rifle_ak/*). Shared locomotion is in `_default_rifle|pistol|knife`:
  walk/run/crouch x 8 directions, jump/inair, turns, ladder, "planted" foot transitions.
  **There is no aim-pose clip.** CS2 aims procedurally through its AnimGraph2 (`worldmodel_*.vnmgraph`) using the scap_AIM* bones.
  So aim and the blend logic would need to be rebuilt; only the clips export.

## 3. CS2 -> GTA bone map and proportions

Full table with bind-pose positions: `bone_map_cs2_to_gta.txt` (made by `scripts/skeleton_compare.py`). Core mapping:
root_motion->SKEL_ROOT, pelvis->SKEL_Pelvis, spine_0..3 -> SKEL_Spine0/2/4/6 (4 to 7 bones; distribute rotation), neck_0->SKEL_Neck0,
head_0_TWIST->SKEL_Neck2, head_0->SKEL_Head, clavicle/arm_upper/arm_lower/hand -> SKEL_x_Clavicle/UpperArm/Forearm/Hand,
leg_upper/leg_lower/ankle/ball -> SKEL_x_Thigh/Calf/Foot/Toe0, finger_thumb_0..2 -> Finger00..02, index->Finger1x, middle->2x, ring->3x, pinky->4x,
arm twists -> RB_x_Shoulder02/03 and RB_x_Wrist02/01, leg twists -> RB_x_Thigh02/03, scapula -> SKEL_x_Scapula, wpn -> PH_R_Hand.
Right side mirrors left. CS2 finger "meta" bones have no GTA match (fold them into the hand).

Proportions (metres; the GTA root is at the hips, so compare segments):

| | thigh | shin | upper arm | forearm | shoulder width | hip width | pelvis->neck |
|---|---|---|---|---|---|---|---|
| GTA male body | 0.446 | 0.425 | 0.300 | 0.259 | 0.372 | 0.186 | 0.470 |
| GTA female body | 0.418 | 0.415 | 0.272 | 0.263 | 0.314 | 0.183 | 0.452 |
| CS2 Phoenix | 0.455 | 0.430 | 0.299 | 0.281 | 0.365 | 0.188 | **0.571** |

Phoenix is close to the GTA **male** body in limbs and width (within about 2-8%). The real difference is the torso: Phoenix's neck sits about 10 cm higher,
and he is about 1.88 m tall against roughly 1.73 m for GTA male. Both bind poses are A-poses with similar arm angles, which suits retargeting. Use ambient_malebody (Jason's) as the base, not Lucia's.

## 4. Verdict and the two routes for "moves like CS2"

**Decoded:** the skinned piece container, bone-hash binding, skin weights/indices, positions/UVs, the skeleton record layout,
which skeleton a ped uses (metapeds.#mt -> body .#ft), and the full CS2 model + skeleton + all third-person clips as glTF.
**Unknown:** exact normal/tangent encodings (slots 4/9/11), slot 33, the garment-record table semantics, how pieces are listed per
ped (the .#kit is opaque binary; we also have no new-entry path for metapeds.#mt), and **the GTA VI clip format for writing**
(.#cd/.#pm). OpenRAGE can *list* clips; its track ids are bone ids "fitting" ambient_male/femalebody. Nobody we have writes them.

**Route (a): CS2 mesh skinned to GTA's skeleton, CS2 clips retargeted onto that skeleton. More workable.**
- Mesh side, which is realistic: write a `.#dd` like the shorts, with a bone-hash list of SKEL_* bones (plus RB_ twist bones) and
  CS2 weights remapped through the table above. A piece may weight SKEL bones directly, since the list is arbitrary joaat names.
  This reuses drawable_write.py (clusters, positions) plus new weight/index slots. Leave out the unknown slots or copy them from the donor. Textures go through the existing pool-hijack path.
  Replacing an existing piece of a male ped in place, as was done for map textures, avoids needing new metaped entries.
  Rough size: 1-2 sessions to get a static-but-skinned Phoenix showing on Jason/a male ped in GTA's own poses.
- Animation side, which is the hard part: retargeting the CS2 clips to SKEL_* offline is easy (we have both rest poses).
  But then we must either (1) **write GTA VI .#cd clip dictionaries** (format not decoded; a full RE job: compressed tracks,
  bone-id scheme, then playing them via TASK_PLAY_ANIM-style natives from Luau). Or (2) **drive the bones from script every frame**:
  sample the retargeted CS2 clips in Luau and set bone rotations, if VISE or the natives expose per-bone overrides (not checked yet).
  That is CPU-heavy for 5-10 bots but avoids the clip format. CS2's state logic (walk/run/crouch blends by direction, jump,
  per-gun shoot/reload, procedural aim) has to be re-implemented in our script either way. Expect several sessions.

**Route (b): keep CS2's own skeleton in GTA. Possible in principle, worse in practice.**
- The skeleton is per ped, chosen by metapeds.#mt -> a `.#ft` fragment, so a "phoenix.#ft" with an 86-bone skeleton is conceptually allowed.
  Pieces can even add their own bones (GM_ records attached to a parent hash).
- But it needs: writing a whole fragment (skeleton plus physics/ragdoll bounds, not decoded), adding a new metaped entry (an unknown way to add),
  and the game's systems (locomotion .#pm motions, combat, IK, ragdoll, weapon attach PH_R_Hand) all expect GTA bone names/ids.
  A ped with no SKEL_* bones would likely break or crash those systems. **And** we would still have to write clip dictionaries for the CS2
  skeleton, so it does not avoid the clip problem. It adds a second, larger unknown.

**Recommendation:** route (a) on the **male** skeleton. First milestone: a skinned Phoenix piece replacing one male ped's body piece
(check mesh + weights in game with GTA anims). Second: find out whether we can override bone transforms from script (cheap test)
before committing to reverse-engineering the .#cd writer. The CS2 clip data is already in hand (glTF).

## Files
- `scripts/gta_skin_dump.py`: dumps a .#dd/.#ft (dictionary, skeleton, bone-hash lists, vertex slots) to JSON
- `scripts/rsc_sizes.py`: sys/gfx sizes of extracted resources from the RPF9 table
- `scripts/cs2_gltf_info.py`: glTF skeleton/mesh/animation summary
- `scripts/skeleton_compare.py`: GTA bind-pose world positions, CS2->GTA map, proportions
- `gta_raw/`: extracted shorts .#dd, watch .#dd, ambient_female/malebody .#ft, Lucia .#kit, metapeds.#mt XML
- `gta_glb/`: OpenRAGE glb exports (shorts, female body, male body) for viewing
- `shorts_dump.json`, `femalebody_dump.json`, `malebody_dump.json`, `gta_skeleton_*.txt`, `bone_map_cs2_to_gta.txt`
- `cs2_phoenix/`: Phoenix variant A glTF with textures and 2192 clips, summary, CS2 animation resource list
