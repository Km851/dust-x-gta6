import pathlib

base = pathlib.Path(r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka")
for rel in ("scripts/cs2_dust2.luau", "scripts/lib/cs2_arena.luau"):
    ls = (base / rel).read_text(encoding="utf-8").splitlines()
    print(f"=== {rel} ({len(ls)} lines) ===")
    for idx, l in enumerate(ls, 1):
        if any(k in l for k in (
            "pending_venue_warp",
            "finish_venue_deploy",
            "start_venue_deploy",
            "execute_deploy_here",
            "probe_ground_z_streaming",
            "floor_clamp",
            "sample_floor_world_z",
            "warp_to_landmark",
            "SET_ENTITY_COORDS",
            "FREEZE_ENTITY",
        )):
            s = max(1, idx - 2)
            e = min(len(ls), idx + 6)
            print(f"-- L{idx} --")
            for k in range(s, e + 1):
                print(f"{k:4d}: {ls[k-1]}")
