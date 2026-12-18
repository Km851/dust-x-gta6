"""Atomic patcher:
1. Switch default venue to Gellhorn Open Asphalt (-6711.5, 2320.0, fallback_z=18.6) — zero cross-map warp!
2. Stagger streaming in cs2_arena.luau: load & spawn Dust 2 custom mesh ALONE first, then enqueue the 22 hitbox props
   after Dust 2 is claimed (zero simultaneous multi-model burst!).
3. Increase remote venue streaming probe timeout from 2.5s -> 6.0s for Boone / Leaf Links switches.
"""
import os

VODKA = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka"


def patch_file(rel_path: str, replacements):
    full_path = os.path.join(VODKA, rel_path)
    raw = open(full_path, "r", encoding="utf-8", newline="").read()
    use_crlf = "\r\n" in raw
    txt = raw.replace("\r\n", "\n")
    for idx, item in enumerate(replacements, 1):
        old, new = item[0], item[1]
        exp = item[2] if len(item) > 2 else 1
        old_n = old.replace("\r\n", "\n")
        new_n = new.replace("\r\n", "\n")
        cnt = txt.count(old_n)
        if cnt != exp:
            raise RuntimeError(f"[{rel_path}] Patch #{idx} expected {exp} match(es), got {cnt}: {old_n[:100]!r}")
        txt = txt.replace(old_n, new_n)
    out = txt.replace("\n", "\r\n") if use_crlf else txt
    with open(full_path, "w", encoding="utf-8", newline="") as f:
        f.write(out)
    print(f"[OK] {rel_path}: {len(replacements)} patches applied ({len(txt.splitlines())} lines)")


patch_file(
    r"scripts\lib\cs2_arena.luau",
    [
        # 1. Gellhorn Open Asphalt default (-6711.5, 2320.0, fallback_z=18.6)
        (
            """Cs2Arena.VENUES = {
    gellhorn = { name = "Gellhorn Raceway", x = -6733.3, y = 2325.4, fallback_z = 22.0 },
    boone = { name = "Boone Speedway", x = -3097.1, y = -3362.1, fallback_z = 16.0 },
    leaflinks = { name = "Leaf Links Golf", x = 577.8, y = 2486.7, fallback_z = 12.0 },
}

-- Main Dust 2 floor (Long A, Site A, Site B, Mid, CT-Spawn after Strategy A leveling) sits at local Z ~ 4.75-4.90m.
-- Ground-flush mode offsets anchor.z = ground_z - 4.70 so the arena floor sits +0.05m to +0.20m flush on real asphalt!
Cs2Arena.FLUSH_Z_OFFSET = -4.70
Cs2Arena.ELEVATED_Z_OFFSET = 0.05

Cs2Arena.PRIMARY_ANCHOR = {
    x = Cs2Arena.VENUES.boone.x,
    y = Cs2Arena.VENUES.boone.y,
    z = Cs2Arena.VENUES.boone.fallback_z + Cs2Arena.FLUSH_Z_OFFSET,
    heading = 0.0,
}""",
            """Cs2Arena.VENUES = {
    gellhorn = { name = "Gellhorn Open Asphalt", x = -6711.5, y = 2320.0, fallback_z = 18.6 },
    boone = { name = "Boone Speedway", x = -3097.1, y = -3362.1, fallback_z = 16.0 },
    leaflinks = { name = "Leaf Links Golf", x = 577.8, y = 2486.7, fallback_z = 12.0 },
}

-- Main Dust 2 floor (Long A, Site A, Site B, Mid, CT-Spawn after Strategy A leveling) sits at local Z ~ 4.75-4.90m.
-- Ground-flush mode offsets anchor.z = ground_z - 4.70 so the arena floor sits +0.05m to +0.20m flush on real asphalt!
Cs2Arena.FLUSH_Z_OFFSET = -4.70
Cs2Arena.ELEVATED_Z_OFFSET = 0.05

Cs2Arena.PRIMARY_ANCHOR = {
    x = Cs2Arena.VENUES.gellhorn.x,
    y = Cs2Arena.VENUES.gellhorn.y,
    z = Cs2Arena.VENUES.gellhorn.fallback_z + Cs2Arena.FLUSH_Z_OFFSET,
    heading = 0.0,
}""",
        ),
        # 2. Track _hitboxes_enqueued on self (both _clear_props and cleanup)
        (
            """    self._custom_mesh_loaded = false
    self._fallback_enqueued = false""",
            """    self._custom_mesh_loaded = false
    self._hitboxes_enqueued = false
    self._fallback_enqueued = false""",
            2,
        ),
        # 3. Stagger streaming in deploy(): spawn custom Dust 2 mesh ALONE first!
        (
            """        -- Layer real colliding GTA VI crates, bullet-blocking cover walls & bike ramps onto Dust 2!
        local hb_count = self:_enqueue_tactical_hitboxes()
        self._deployed = true
        self._status = string.format("Loading Dust 2 + %d hitboxes...", hb_count)
        return true, self._status""",
            """        -- Stagger streaming: load & spawn Dust 2 ALONE first; enqueue 22 colliding hitboxes right after claim!
        self._hitboxes_enqueued = false
        self._deployed = true
        self._status = "Loading Dust 2 (" .. custom_name .. ")..."
        return true, self._status""",
        ),
        # 4. Enqueue 22 hitboxes right after custom Dust 2 mesh is spawned & claimed!
        (
            """                        if item.is_custom then
                            self._custom_mesh_loaded = true
                            self._status = "REAL DUST 2 LIVE (" .. item.model .. ")"
                            local ex, ey, ez = get_entity_coords(h)
                            self:_emit(string.format("REAL DUST 2 SPAWNED (%s)! anchor=(%.1f, %.1f, %.1f) actual=(%.1f, %.1f, %.1f)", item.model, item.x, item.y, item.z, ex or 0, ey or 0, ez or 0))""",
            """                        if item.is_custom then
                            self._custom_mesh_loaded = true
                            local ex, ey, ez = get_entity_coords(h)
                            self:_emit(string.format("REAL DUST 2 SPAWNED (%s)! anchor=(%.1f, %.1f, %.1f) actual=(%.1f, %.1f, %.1f)", item.model, item.x, item.y, item.z, ex or 0, ey or 0, ez or 0))
                            if not self._hitboxes_enqueued then
                                self._hitboxes_enqueued = true
                                local hb_n = self:_enqueue_tactical_hitboxes()
                                self._status = string.format("DUST 2 LIVE + %d hitboxes...", hb_n)
                            else
                                self._status = "REAL DUST 2 LIVE (" .. item.model .. ")"
                            end""",
        ),
    ],
)

patch_file(
    r"scripts\cs2_dust2.luau",
    [
        (
            'local ground_flush_mode = true\nlocal active_venue_key = "boone"\n',
            'local ground_flush_mode = true\nlocal active_venue_key = "gellhorn"\n',
        ),
        (
            '                elseif pw.elapsed >= 2.5 then\n                    vise.log("[cs2_dust2] ground probe timed out; using fallback_z=" .. tostring(pw.fallback_z))',
            '                elseif pw.elapsed >= 6.0 then\n                    vise.log("[cs2_dust2] ground probe timed out (6s); using fallback_z=" .. tostring(pw.fallback_z))',
        ),
        (
            """        if vise.ui.button("Boone Speedway (L1+Up)") then
            pending_action = "deploy_boone"
        end
        vise.ui.same_line()
        if vise.ui.button("Leaf Links") then
            pending_action = "deploy_leaflinks"
        end
        vise.ui.same_line()
        if vise.ui.button("Gellhorn") then
            pending_action = "deploy_gellhorn"
        end""",
            """        if vise.ui.button("Gellhorn Open (L1+Up)") then
            pending_action = "deploy_gellhorn"
        end
        vise.ui.same_line()
        if vise.ui.button("Boone Speedway") then
            pending_action = "deploy_boone"
        end
        vise.ui.same_line()
        if vise.ui.button("Leaf Links") then
            pending_action = "deploy_leaflinks"
        end""",
        ),
    ],
)

print("\nALL STAGGER + OPEN-ASPHALT FIXES APPLIED CLEANLY!")
