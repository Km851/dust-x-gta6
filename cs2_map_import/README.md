# CS2 `de_dust2` Custom Mesh Pipeline (`cs2_map_import/`)

Right now `cs2_arena.luau` deploys a playable greybox Dust 2 layout immediately using stock GTA VI props so you can play gunfights and ride bikes with zero CS2 download needed.

Once you have a `de_dust2.obj` (exported from CS2 via Source 2 Viewer / Blender, scaled in metres, `+Z` up, origin centered at T-Spawn or Mid):

1. Place `de_dust2.obj` in this folder (`C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import\de_dust2.obj`).
2. Extract a donor prop (`.#dr` and `.#typ`) from your own GTA VI copy using **OpenRAGE** (`https://github.com/Two-Play/openrage`):
   ```powershell
   openrage --game "<GTA_VI_GAME_DIR>" extract "levels.rpf/levels/americas/props/electronics/am_electronics.rpf/Prop_Am_Camera_Action_01a.#dr" -o donor
   openrage --game "<GTA_VI_GAME_DIR>" extract "levels.rpf/levels/americas/props/electronics/am_electronics_metadata.rpf/am_electronics.#typ" -o donor
   ```
3. Grab `scripts/stream-prop/stream_prop.py` from `letilav0/VISE` (not bundled in Runner zip, or run `gh api`) and convert `de_dust2.obj` into `cs2_dust2_custom.zdr` + `cs2_dust2_custom.ztyp` straight inside:
   ```text
   C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream\addon\
   ```
4. Launch VODKA — `vise-vfs.asi` registers `cs2_dust2_custom` automatically on startup, and `cs2_arena.luau` automatically detects `STREAMING::IS_MODEL_VALID(vise.mm3_64("cs2_dust2_custom"))` and switches from greybox fallback to your custom mesh!

Tip: Keep your RTX 4060 (8 GB VRAM) happy by decimating props/foliage and baking sand/wall palette swatches via `--palette` (or supplying lightweight LODs via `--lod-obj`).
