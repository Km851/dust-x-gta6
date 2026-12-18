"""Official CS2 de_dust2 -> GTA VI, full detail, with CS2's own collision.

Source: the user's CS2 install, exported with Source 2 Viewer CLI
(tools/s2v_cli) into cs2_map_import/cs2_export:
  maps/de_dust2/world.glb                  the map as CS2 draws it (4.5M triangles)
  maps/de_dust2/world_physics_physics.glb  CS2's world collision (what players and bullets hit)
  ents/.../default_ents.vents              entities: spawns, callout places
  bomb/.../unnamed_2_233{16,26}_physics.glb  the two bombsite volumes

1. Both meshes get the same rigid transform: glTF (y up) -> Source axes,
   metres (1 unit = 0.0254 m, CS2's own scale), centred, the lowest real
   floor at z = 0.
2. The visible map is cut into tiles (k-d split) small enough for one
   GTA VI geometry each (<= 65535 vertices / triangles), coloured from the
   donor colour chart by what each surface is (plaster, sand, wood, metal...).
   Decals, wires, foliage cards and light cards are left out: without their
   textures they only make noise.
3. Each tile's drawable gets the CS2 collision triangles that fall in it
   (bn6_write.py): sky and grenade clips are left out, player clips stay,
   so Lucia is held in the playable area exactly like a CS player.
4. One archetype per tile in am_electronics.ztyp (physicsDictionary = itself).
5. Writes 10_Vodka/scripts/lib/cs2_dust2_map.luau: tiles, real spawns,
   bombsites, callout landmarks (floors measured on the collision).
"""
import argparse
import math
import os
import re
import shutil
import struct
import sys
import time

import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
IMP = os.path.join(BASE, 'cs2_map_import')
EXP = os.path.join(IMP, 'cs2_export')
WORLD = os.path.join(EXP, 'maps', 'de_dust2', 'world.glb')
PHYS = os.path.join(EXP, 'maps', 'de_dust2', 'world_physics_physics.glb')
ENTS = os.path.join(EXP, 'ents', 'maps', 'de_dust2', 'entities', 'default_ents.vents')
BOMB = os.path.join(EXP, 'bomb', 'maps', 'de_dust2', 'entities')
DONOR_DR = os.path.join(IMP, 'donor', 'Prop_Am_Camera_Action_01a.#dr')
DONOR_TYP = os.path.join(IMP, 'donor', 'am_electronics.#typ')
VODKA = os.path.join(os.path.dirname(BASE), '10_Vodka')
STREAM_OUT = os.path.join(VODKA, 'mods', 'stream')
GAME = os.path.join(os.path.dirname(BASE), '..', 'GTA6.Xbox.v1.0.2.1-CYBERLEEK')
TTDB = os.path.normpath(os.path.join(GAME, 'data', 'ttdb'))
WORLD_MAT = os.path.join(IMP, 'cs2_export_mat', 'maps', 'de_dust2', 'world.gltf')
# CS2's 3D skybox (distant buildings, ground): drawn at 1/16 around sky_camera
SKYBOX = os.path.join(IMP, 'cs2_skybox', 'maps', 'prefabs', 'de_dust2', 'de_dust2_skybox', 'world.gltf')
SKY_CAMERA = (-8.0, -308.0, 202.0)  # its sky_camera origin (Hammer units); scale 16
SKY_NEAR, SKY_FAR, SKY_SOFT = 400.0, 560.0, 1500.0  # beyond SKY_NEAR m, pulled in along the line of sight
NEAR_R = 100.0  # metres from the middle: textures with any triangle this close are the map's own
NEAR_POOLS = ('props/', 'weapons/')
MAX_TILE = 250.0  # metres: the parts of a piece are stored within 128 m of its centre
CANDIDATES = os.path.join(BASE, 'tex_re', 'hijack', 'candidates.json')
PAIRS = os.path.join(BASE, 'tex_re', 'hijack', 'pairs.json')
POOL_BACKUPS = os.path.join(BASE, 'backups', 'texture-pools')
LUA_OUT = os.path.join(VODKA, 'scripts', 'lib', 'cs2_dust2_map.luau')
PREFIX = 'cs2_d2_'
UNIT = 0.0254

sys.path.insert(0, IMP)
import bn6_write  # noqa: E402
import drawable_write  # noqa: E402
import glb  # noqa: E402
import map_types  # noqa: E402
import rsc8  # noqa: E402
import stream_prop  # noqa: E402
import ttpf_patch  # noqa: E402
from mesh import Mesh  # noqa: E402
from rhash import joaat, mm3_64  # noqa: E402

# tile limits (one GTA VI geometry: 16-bit vertex refs and triangle starts)
MAX_VIS_TRIS = 52000
MAX_VIS_VERTS = 60000
MAX_COL_TRIS = 30000  # a GTA VI bound holds at most 32767 polygons / vertices
MARGIN = 30.0  # scenery kept around the playable area, metres

DROP = ('wires', 'wire_attachments', 'decal', 'overlay', '_alpha', 'palm_frond', 'grape_leaves', 'weeds',
        'sumac', 'sagebrush', 'olive_branch', 'zebra_grass', 'agave', '_card', 'lightshaft', 'steam',
        'chainlink_fence_wire', 'black_simple', '_nsh', 'hammer_mesh', 'soccer_ball')

# donor colour chart swatches (column, row), as the earlier builds used them
SWATCH = {'sand_floor': (1, 4), 'ramp_sand': (2, 3), 'wall_base': (2, 3), 'wall_upper': (2, 4),
          'roof_stone': (1, 1), 'ceiling_dark': (0, 3), 'crate_wood': (2, 0), 'door_trim': (3, 0)}
BUCKETS = list(SWATCH)
DARK = ('metal', 'pole', 'lamp', 'lantern', 'ac_unit', 'satellite', 'dish', 'sign', '300d', 'car_', 'truck',
        'cylinder', 'drum', 'dumpster', 'garbage', 'bicycle', 'tire', 'rollupdoor', 'fence', 'bars', 'antenna',
        'cell_tower', 'powerbox', 'electric', 'vent', 'light', 'r5_', 'trash', 'insulator', 'bracket',
        'access_panel', 'glass', 'lifter', 'construction')
TRIM = ('door', 'window', 'frame', 'awning', 'tarp', 'fabric', 'cloth', 'umbrella', 'pottery', 'terracotta')
WOOD = ('crate', 'wood', 'pallet', 'plank', 'platform', 'forms', 'ladder', 'shelf', 'basket', 'bark', 'cart',
        'chair', 'grain', 'fruit', 'sacks', 'laundry', 'braces')
GROUND = ('ground', 'sand', 'asphalt', 'tile', 'sidewalk', 'curb', 'concrete', 'brick_ground')


def gltf_to_gta(p):
    """glTF (x, y up, z) as Source 2 Viewer writes it = Source (y, z, x) in metres; GTA = Source axes."""
    return np.c_[p[:, 2], p[:, 0], p[:, 1]]


def family(name):
    n = name.lower()
    if any(k in n for k in DARK):
        return 'dark'
    if any(k in n for k in TRIM):
        return 'trim'
    if any(k in n for k in WOOD):
        return 'wood'
    if any(k in n for k in GROUND):
        return 'ground'
    return 'wall'


def buckets_for(fam, nz, cz, stairs):
    """Per triangle bucket index from the prim family, face normal z and height."""
    up, down = nz > 0.7, nz < -0.7
    b = np.empty(len(nz), dtype=np.int8)
    idx = BUCKETS.index
    if fam == 'dark':
        b[:] = idx('ceiling_dark')
    elif fam == 'trim':
        b[:] = idx('door_trim')
    elif fam == 'wood':
        b[:] = idx('crate_wood')
    else:
        b[:] = np.where(cz < 3.5, idx('wall_base'), idx('wall_upper'))
        floor = idx('ramp_sand') if stairs else idx('sand_floor')
        b[up] = np.where(cz[up] > 6.5, idx('roof_stone'), floor)
        if fam == 'ground':
            b[up] = idx('sand_floor')
    b[down] = idx('ceiling_dark') if fam != 'dark' else b[down]
    return b


# ---------------------------------------------------------------- entities

def read_entities():
    txt = open(ENTS, encoding='utf-8', errors='ignore').read()
    ents = []
    for blk in re.split(r'\n====\d+====\n', txt):
        d = {}
        for line in blk.splitlines():
            m = re.match(r'(\S+)\s+(.*)', line)
            if m:
                d[m.group(1)] = m.group(2).strip().strip('"')
        if 'classname' in d:
            ents.append(d)
    return ents


def vec(s):
    return [float(x) for x in s.strip('[] ').replace(',', ' ').split()]


# ---------------------------------------------------------------- collision queries

class Floors:
    """Ray casts straight down on the collision triangles."""

    def __init__(self, P, T):
        self.a, self.b, self.c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
        self.lo = np.minimum(np.minimum(self.a, self.b), self.c)
        self.hi = np.maximum(np.maximum(self.a, self.b), self.c)

    def below(self, x, y, z_from):
        m = (self.lo[:, 0] <= x) & (self.hi[:, 0] >= x) & (self.lo[:, 1] <= y) & (self.hi[:, 1] >= y) & (self.lo[:, 2] <= z_from)
        a, b, c = self.a[m], self.b[m], self.c[m]
        if not len(a):
            return None
        v0, v1 = b - a, c - a
        d = v0[:, 0] * v1[:, 1] - v0[:, 1] * v1[:, 0]
        ok = np.abs(d) > 1e-9
        px, py = x - a[:, 0], y - a[:, 1]
        with np.errstate(divide='ignore', invalid='ignore'):
            u = (px * v1[:, 1] - py * v1[:, 0]) / d
            v = (v0[:, 0] * py - v0[:, 1] * px) / d
        ok &= (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
        z = a[:, 2] + u * v0[:, 2] + v * v1[:, 2]
        ok &= z <= z_from + 1e-6
        if not ok.any():
            return None
        return float(z[ok].max())

    def best(self, x, y, z_hint, headroom=1.9):
        """The floor at (x, y) a person can stand on (up-facing, `headroom` clear
        above it) nearest to z_hint: under a tunnel roof, not on it."""
        m = (self.lo[:, 0] <= x) & (self.hi[:, 0] >= x) & (self.lo[:, 1] <= y) & (self.hi[:, 1] >= y)
        a, b, c = self.a[m], self.b[m], self.c[m]
        if not len(a):
            return None
        v0, v1 = b - a, c - a
        d = v0[:, 0] * v1[:, 1] - v0[:, 1] * v1[:, 0]
        px, py = x - a[:, 0], y - a[:, 1]
        with np.errstate(divide='ignore', invalid='ignore'):
            u = (px * v1[:, 1] - py * v1[:, 0]) / d
            v = (v0[:, 0] * py - v0[:, 1] * px) / d
        ok = (np.abs(d) > 1e-9) & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
        z = (a[:, 2] + u * v0[:, 2] + v * v1[:, 2])[ok]
        n = np.cross(v0, v1)[ok]
        nz = n[:, 2] / np.maximum(np.linalg.norm(n, axis=1), 1e-12)
        order = np.argsort(z)
        z, nz = z[order], nz[order]
        cands = []
        for i in range(len(z)):
            if abs(nz[i]) < 0.5:
                continue
            above = z[i + 1:][z[i + 1:] > z[i] + 0.05]
            if nz[i] > 0 and (not len(above) or above[0] - z[i] >= headroom):
                cands.append(float(z[i]))
        if not cands:
            return None
        return min(cands, key=lambda f: abs(f - z_hint))


# ---------------------------------------------------------------- simplification

DENSITY = 1e9  # most triangles per square metre a part may keep: no thinning, CS2's full detail
CELLS = (0.03, 0.06, 0.10, 0.15, 0.22)


def _cluster(P, N, idx, cell):
    """Vertex clustering: positions snapped to `cell` merge (bevels and tiny
    detail collapse); a merged vertex keeps one copy per normal direction, so
    hard edges stay hard."""
    q = np.floor(P / cell).astype(np.int64)
    _, cl = np.unique(q, axis=0, return_inverse=True)
    cl = cl.ravel()
    t = cl[idx]
    ok = (t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])
    idx = idx[ok]
    if not len(idx):
        return P[:0], N[:0], idx
    nq = np.round(N * 2).astype(np.int64) + 2  # 0..4 per axis
    key = cl * 125 + nq[:, 0] * 25 + nq[:, 1] * 5 + nq[:, 2]
    used, inv = np.unique(key[idx.ravel()], return_inverse=True)
    newi = inv.reshape(-1, 3)
    # new vertex = mean position of its cluster, mean normal of its group
    ccount = np.bincount(cl).astype(np.float64)
    cpos = np.stack([np.bincount(cl, P[:, k]) / ccount for k in range(3)], 1)
    kv = key  # per old vertex
    pick = np.searchsorted(used, kv)
    pick = np.where((pick < len(used)) & (used[np.minimum(pick, len(used) - 1)] == kv), pick, -1)
    m = pick >= 0
    nsum = np.zeros((len(used), 3))
    np.add.at(nsum, pick[m], N[m])
    nn = nsum / np.maximum(np.linalg.norm(nsum, axis=1, keepdims=True), 1e-12)
    ncl = (used // 125).astype(np.int64)
    return cpos[ncl], nn, newi


def simplify(P, N, idx):
    """Thins parts denser than DENSITY triangles per m2 (ornaments, carvings)."""
    if not len(idx):
        return P, N, idx
    area = 0.5 * np.linalg.norm(np.cross(P[idx[:, 1]] - P[idx[:, 0]], P[idx[:, 2]] - P[idx[:, 0]]), axis=1).sum()
    if len(idx) <= DENSITY * max(area, 1e-3):
        return P, N, idx
    for cell in CELLS:
        p2, n2, i2 = _cluster(P, N, idx, cell)
        if len(i2) <= DENSITY * max(area, 1e-3) or cell == CELLS[-1]:
            return p2, n2, i2
    return P, N, idx


# ---------------------------------------------------------------- tiling

def kd_tiles(vc, vtri_verts, cc, col_tris, lo, hi):
    """Splits the rectangle lo..hi (x, y) until each tile fits one geometry.
    vc / cc: visual and collision triangle centres (x, y); vtri_verts: per visual
    triangle its three vertex keys. Returns [(lo, hi, vis_index, col_index)]."""
    out = []

    def fits(vi, ci):
        if len(vi) > MAX_VIS_TRIS or len(ci) > MAX_COL_TRIS:
            return False
        if len(ci) and len(np.unique(col_tris[ci].ravel())) > MAX_COL_TRIS:
            return False
        return len(np.unique(vtri_verts[vi].ravel())) <= MAX_VIS_VERTS

    def rec(lo, hi, vi, ci):
        if not len(vi) and not len(ci):
            return  # nothing here (a size-only split can leave empty halves)
        small = max(hi[0] - lo[0], hi[1] - lo[1]) <= MAX_TILE
        if (fits(vi, ci) and small) or max(hi[0] - lo[0], hi[1] - lo[1]) < 2.0:
            out.append((lo, hi, vi, ci))
            return
        ax = 0 if hi[0] - lo[0] >= hi[1] - lo[1] else 1
        pts = np.r_[vc[vi, ax], cc[ci, ax]]
        # split at the median, or across the middle when the split is only for size
        if fits(vi, ci):
            cut = (lo[ax] + hi[ax]) / 2
        elif len(ci):
            cut = float(np.median(pts))
        else:
            # pictures: the first piece takes as much as one piece holds, the rest goes on
            # (median cuts left pieces half empty, and the game takes only so many)
            order = np.sort(vc[vi, ax])
            ok_n, bad_n = 1, len(order)
            while bad_n - ok_n > 1:
                mid = (ok_n + bad_n) // 2
                if fits(vi[vc[vi, ax] < order[mid]], ci[:0]):
                    ok_n = mid
                else:
                    bad_n = mid
            cut = float(order[ok_n])
        cut = min(max(cut, lo[ax] + 0.01), hi[ax] - 0.01)
        l_hi, r_lo = list(hi), list(lo)
        l_hi[ax], r_lo[ax] = cut, cut
        rec(lo, tuple(l_hi), vi[vc[vi, ax] < cut], ci[cc[ci, ax] < cut])
        rec(tuple(r_lo), hi, vi[vc[vi, ax] >= cut], ci[cc[ci, ax] >= cut])

    rec(lo, hi, np.arange(len(vc)), np.arange(len(cc)))
    return out



# ---------------------------------------------------------------- textured build

def skybox_groups(textured, groups, shift):
    """CS2's 3D skybox around the map, as CS2 shows it from the middle of the map: what
    lies within SKY_NEAR m sits where CS2 puts it (16x its stored size), what lies further
    is pulled in along the line of sight from the middle (same direction, same height angle).
    Skybox parts under the map are left out (in CS2 the map is always drawn over them)."""
    if not os.path.exists(SKYBOX):
        return {}
    cam = np.array(SKY_CAMERA) * UNIT
    eye = np.array([0.0, 0.0, 1.7])
    cells = set()
    for g in groups.values():
        for P, N, UV, su, idx in g['parts']:
            c = np.floor(P[idx].mean(1)[:, :2] / 4.0).astype(np.int64)
            cells.update(map(tuple, np.unique(c, axis=0).tolist()))
    near = {(x + dx, y + dy) for x, y in cells for dx in (-1, 0, 1) for dy in (-1, 0, 1)}

    def to_local(p):
        q = 16.0 * (gltf_to_gta(p) - cam) - shift
        v = q - eye
        r = np.linalg.norm(v[:, :2], axis=1)
        far = r > SKY_NEAR
        r2 = SKY_NEAR + (SKY_FAR - SKY_NEAR) * (1 - np.exp(-(r[far] - SKY_NEAR) / SKY_SOFT))
        v[far] *= (r2 / r[far])[:, None]
        return eye + v

    def keep(c):
        cell = np.floor(c[:, :2] / 4.0).astype(np.int64)
        out = np.array([tuple(k) not in near for k in cell.tolist()], dtype=bool)
        return out & (np.abs(c[:, 2]) < 110.0)

    drop = tuple(k for k in DROP if k not in ('_nsh', 'black_simple')) + ('clouds',)  # cloud cards are see-through
    return {('sky',) + tuple(k): g for k, g in
            textured.collect(SKYBOX, to_local, gltf_to_gta, keep, drop, DENSITY, CELLS).items()}


def textured_pieces(a, CP, CT, shift, half, bdir):
    """CS2's own textures: collision pieces (no picture) and, per texture,
    visual pieces whose shader draws that texture. The textures are written
    into stock pool slots (hijack.py); the old ones are put back first."""
    import hijack
    import textured
    from PIL import Image
    t0 = time.time()
    for rel in () if a.no_pool_write else ('weapons/', 'props/', 'maps/', 'terrain/', 'interiors/'):  # open while the game runs
        for f in os.listdir(os.path.join(TTDB, rel)):
            try:
                open(os.path.join(TTDB, rel, f), 'r+b').close()
            except OSError:
                sys.exit(f'{rel}{f} is in use: close the game first')
    keep_lo, keep_hi = -half - MARGIN, half + MARGIN

    def keep(c):
        return (c[:, 0] >= keep_lo[0]) & (c[:, 0] <= keep_hi[0]) & (c[:, 1] >= keep_lo[1]) & (c[:, 1] <= keep_hi[1])

    groups = textured.collect(WORLD_MAT, lambda p: gltf_to_gta(p) - shift, gltf_to_gta, keep,
                              tuple(k for k in DROP if k not in ('_nsh', 'black_simple')), DENSITY, CELLS)
    sky = skybox_groups(textured, groups, shift)
    print(f'skybox: {len(sky)} CS2 materials, {sum(g["tris"] for g in sky.values()):,} triangles')
    groups.update(sky)
    textures, parts_of = textured.plan(groups)
    print(f'textured: {len(groups)} CS2 materials, {sum(g["tris"] for g in groups.values()):,} triangles, '
          f'{len(textures)} textures ({sum(t["kind"] == "atlas" for t in textures)} atlases) ({time.time() - t0:.0f} s)')

    # --- slots for the textures (nothing is written yet)
    slots = hijack.Slots(TTDB, CANDIDATES, PAIRS)
    chosen, keys = [], {}
    # the textures that cover the most surface choose first; the few big (2048) slots have far
    # more room than any 1024 one, so the largest surfaces get those, pictures doubled up to fit
    area = {ti: sum(float(textured.tri_area(P, T).sum()) for P, N, UV, T in parts) for ti, parts in parts_of.items()}
    big_left = sum(1 for r in slots.rows if r['size'] == 2048) - sum(t['kind'] == 'atlas' for t in textures)
    # textures on the map itself go only where the game loads them at once (props and weapon
    # files): at the map, vehicle files load late or not at all (white walls and floors).
    # The far skybox may use the vehicle files.
    near = {ti: any(bool((np.linalg.norm(P[T].mean(1)[:, :2], axis=1) < NEAR_R).any()) for P, N, UV, T in parts)
            for ti, parts in parts_of.items()}
    print(f'  {sum(near.values())} textures on the map itself (props and weapon files only), '
          f'{len(textures) - sum(near.values())} on the far skybox only')
    soft_count = {}
    for ti in sorted(range(len(textures)), key=lambda t: (not near.get(t), textures[t]["kind"] != "atlas", -area.get(t, 0))):
        tex = textures[ti]
        image = textured.picture(tex)
        row = None
        for pools in ((NEAR_POOLS, None) if near.get(ti) else (None,)):
            size = tex['size']
            if tex['kind'] == 'tile' and big_left > 0 and size < 2048:
                row, data, soft = slots.take(f'{PREFIX}t{ti:03d}', hijack.doubled(image, 2048), 2048, pools=pools)
                if row is not None:
                    big_left -= 1
                    size = 2048
            while row is None and size >= 256:
                pic = image if image.size[0] == size else image.resize((size, size), Image.LANCZOS)
                row, data, soft = slots.take(f'{PREFIX}t{ti:03d}', hijack.softer(pic), size,
                                             tight=tex['kind'] == 'atlas', pools=pools)
                if row is None:
                    size //= 2
            if row is not None:
                break
            print(f'  texture {ti}: no room in the props and weapon files, a vehicle file after all')
        if row is None:
            sys.exit(f'no free slot takes texture {ti}')
        chosen.append((row, data))
        keys[ti] = (row['key'], slots.pairs.get(row['key'], 0))
        soft_count[soft] = soft_count.get(soft, 0) + 1
        print(f'  texture {ti:3d}: {tex["kind"]:5} {tex["size"]:4d} -> {size:4d} slot (softened {soft}), '
              f'{area.get(ti, 0):7.0f} m2 -> {row["pool"]} {row["key"]:016x}')
    print(f'  softening (0 = none): {dict(sorted(soft_count.items()))}')

    # --- pieces
    donor = open(DONOR_DR, 'rb').read()
    drf, drg = stream_prop.DEFAULT_DR_FLAGS
    body = stream_prop.body_shader(donor, drf)
    addon = os.path.join(STREAM_OUT, 'addon')
    for f in os.listdir(addon):
        if f.endswith('.zdr') and (f.startswith(PREFIX) or f.startswith('cs2_dust2')):
            os.remove(os.path.join(addon, f))
    for f in os.listdir(addon):
        if f.startswith(PREFIX) and f.endswith('.ztd'):
            os.remove(os.path.join(addon, f))
    names, specs, total = [], [], 0
    none2 = np.zeros((0, 2))
    none3 = np.zeros((0, 3), dtype=np.int64)

    def write(name, m, o, col=None):
        nonlocal total
        # the mesh in the nearest level only, drawn at every distance: the other three levels hold
        # one triangle of no size (four copies of the mesh were 3/4 of the map's video memory)
        out = drawable_write.transplant(donor, drf, drg, [[(body, m)], [(body, drawable_write.nothing_at(m))]],
                                        body, [9000, 9500, 9800, 9998])
        if col is None:  # a picture piece: its texture, a flat normal map, no collision of its own
            out = drawable_write.share_textures(out, stream_prop.PALETTE_SHADER, body, [drawable_write.SPECULAR_TEX])
            out = drawable_write.share_textures(out, 1, body, [drawable_write.NORMAL_TEX])
            out = drawable_write.point_keys(out, body, {drawable_write.DIFFUSE_TEX: keys[m.texture]})
            # the donor's own collision must go: a 1 cm triangle on the piece's own surface
            # (far away, it would stretch the piece's bounds and the game would not find it)
            # (two 1 cm triangles at opposite corners: the game takes the piece's size from its
            # collision when it decides what is on screen, so one dot made pieces vanish)
            lo, hi = np.array(m.pos).min(0), np.array(m.pos).max(0)
            a, b = lo.tolist(), hi.tolist()
            dots = [tuple(a), (a[0] + 0.01, a[1], a[2]), (a[0], a[1] + 0.01, a[2]),
                    tuple(b), (b[0] - 0.01, b[1], b[2]), (b[0], b[1] - 0.01, b[2])]
            out, _ = bn6_write.patch_zdr(out, dots, [(0, 1, 2), (3, 4, 5)])
        else:
            out, g = bn6_write.patch_zdr(out, col[0], col[1])
            lo, hi = np.array(g.lo), np.array(g.hi)
        open(os.path.join(addon, name + '.zdr'), 'wb').write(out)
        total += len(out)
        names.append(name)
        specs.append((name, o[0], o[1], lo.tolist(), hi.tolist()))

    # collision: pieces of collision only, as the colour chart build made them
    cc = CP[CT].mean(1)[:, :2]
    ctiles = kd_tiles(none2, none3, cc, CT, tuple(cc.min(0) - 0.01), tuple(cc.max(0) + 0.01))
    for k, (tlo, thi, _, ci) in enumerate(ctiles):
        o = np.array([(tlo[0] + thi[0]) / 2, (tlo[1] + thi[1]) / 2, 0.0])
        used, cinv = np.unique(CT[ci].ravel(), return_inverse=True)
        m = Mesh()
        c0 = tuple((CP[used[0]] - o).tolist())
        for _ in range(3):  # one invisible triangle keeps the drawable valid
            m.pos.append(c0)
            m.nrm.append((0.0, 0.0, 1.0))
            m.uv.append((0.5, 0.5))
        m.tris = [(0, 1, 2)]
        write(f'{PREFIX}c{k:02d}', m, o, ([tuple(p) for p in (CP[used] - o).tolist()],
                                         [tuple(t) for t in cinv.reshape(-1, 3).tolist()]))
    print(f'  {len(ctiles)} collision pieces, most {max(len(t[3]) for t in ctiles):,} triangles')

    # pictures
    nvis = 0
    for ti, parts in parts_of.items():
        P, N, UV, T = textured.merge(parts)
        vc = P[T].mean(1)[:, :2]
        for tlo, thi, vi, _ in kd_tiles(vc, T, none2, none3, tuple(vc.min(0) - 0.01), tuple(vc.max(0) + 0.01)):
            if not len(vi):
                continue
            o = np.array([(tlo[0] + thi[0]) / 2, (tlo[1] + thi[1]) / 2, 0.0])
            used, inv = np.unique(T[vi].ravel(), return_inverse=True)
            m = Mesh()
            m.pos = [tuple(p) for p in (P[used] - o).tolist()]
            m.nrm = [tuple(n) for n in N[used].tolist()]
            m.uv = [tuple(u) for u in UV[used].tolist()]
            m.tris = [tuple(t) for t in inv.reshape(-1, 3).tolist()]
            m.texture = ti
            write(f'{PREFIX}v{nvis:03d}', m, o)
            nvis += 1
    print(f'  {nvis} picture pieces; drawables {len(names)} files, {total / 1e6:.1f} MB ({time.time() - t0:.0f} s)')

    if a.no_pool_write:
        print('  texture pools left as they are')
        return names, specs
    # --- textures into the pools: the old ones back first
    for f in (os.path.join(BASE, 'backups', 'weapons_palette_patch.json'),):
        if os.path.exists(f):
            print('  colour chart test put back:', ttpf_patch.restore(f), 'ranges')
    print('  earlier map textures put back:', hijack.restore_all(POOL_BACKUPS), 'pools')
    for rel, n, chunks in hijack.apply(TTDB, chosen, POOL_BACKUPS):
        print(f'  {rel}: {n} textures, {chunks} chunks written')
    # read every texture back as the game would: whole streams, the same bytes
    bad = 0
    pools = {}
    for row, data in chosen:
        p = pools.setdefault(row['pool'], ttpf_patch.Pool(os.path.join(TTDB, row['pool'])))
        try:
            ok = p.allocation(row['key']) == data
        except Exception:
            ok = False
        bad += not ok
    print(f'  read back: {len(chosen) - bad} of {len(chosen)} textures as written')
    if bad:
        sys.exit('some textures did not read back: restore with hijack.restore_all and look')
    return names, specs


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true', help='only report the tiling')
    ap.add_argument('--data-only', action='store_true', help='only rewrite the script data (cs2_dust2_map.luau)')
    ap.add_argument('--no-pool-write', action='store_true', help='textured: leave the texture pools as they are')
    ap.add_argument('--textured', action='store_true', help="CS2's own textures (writes into the game's texture pools)")
    a = ap.parse_args()
    t0 = time.time()

    # --- collision
    col_parts = [p for p in glb.triangles(PHYS) if 'sky' not in p[0] and 'grenadeclip' not in p[0]]
    CP, CT, off = [], [], 0
    for name, _, p, idx in col_parts:
        CP.append(gltf_to_gta(p))
        CT.append(idx + off)
        off += len(p)
    CP, CT = np.vstack(CP), np.vstack(CT)
    # the export repeats vertices per triangle: weld them (1 mm), as the bound will
    _, first, weld = np.unique(np.round(CP * 1000).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    CP, CT = CP[first], weld.ravel()[CT]
    CT = CT[(CT[:, 0] != CT[:, 1]) & (CT[:, 1] != CT[:, 2]) & (CT[:, 0] != CT[:, 2])]
    solid = np.vstack([gltf_to_gta(p) for n, _, p, _ in col_parts if 'clip' not in n])
    lo_s, hi_s = np.percentile(solid[:, :2], 0.5, axis=0), np.percentile(solid[:, :2], 99.5, axis=0)
    centre = (lo_s + hi_s) / 2

    # --- entities, in GTA metres before centring
    ents = read_entities()
    t_sp = [(vec(e['origin']), vec(e['angles'])[1]) for e in ents if e['classname'] == 'info_player_terrorist']
    ct_sp = [(vec(e['origin']), vec(e['angles'])[1]) for e in ents if e['classname'] == 'info_player_counterterrorist']
    places = [(e['place_name'] if 'place_name' in e else e.get('targetname', ''), vec(e['origin']))
              for e in ents if e['classname'] == 'env_cs_place']

    floors_raw = Floors(CP, CT)
    feet = [floors_raw.below(o[0] * UNIT, o[1] * UNIT, o[2] * UNIT + 0.5) for o, _ in t_sp + ct_sp]
    # CS spawn origins float a little over the (often sloped) ground and drop on spawn
    gaps = [o[2] * UNIT - f for f, (o, _) in zip(feet, t_sp + ct_sp) if f is not None]
    print(f'axes check: {len(gaps)}/{len(feet)} spawns have collision under them, '
          f'{min(gaps) * 100:.0f}..{max(gaps) * 100:.0f} cm above it')
    if len(gaps) < len(feet) or min(gaps) < -0.05 or max(gaps) > 2.0:
        sys.exit('spawn points do not sit on the collision: axes or scale wrong')
    z0 = min(feet)
    shift = np.array([centre[0], centre[1], z0])
    CP = CP - shift
    floors = Floors(CP, CT)

    def to_local(o):
        return (o[0] * UNIT - shift[0], o[1] * UNIT - shift[1], o[2] * UNIT - shift[2])

    half = (hi_s - lo_s) / 2
    print(f'playable area {2 * half[0]:.1f} x {2 * half[1]:.1f} m, Source centre '
          f'({centre[0] / UNIT:.0f}, {centre[1] / UNIT:.0f}), floor z0 {z0 / UNIT:.0f} units')

    if not a.textured:
        # --- visual
        vis = glb.triangles(WORLD, normals=True)
        keep_lo = np.r_[-half - MARGIN]
        keep_hi = np.r_[half + MARGIN]
        VP, VN, VT, VB = [], [], [], []
        off = 0
        dropped = kept = 0
        for name, _, p, idx, nrm in vis:
            low = name.lower()
            if any(k in low for k in DROP):
                dropped += len(idx)
                continue
            P = gltf_to_gta(p) - shift
            N = gltf_to_gta(nrm) if nrm is not None else np.zeros_like(P)
            c = P[idx].mean(1)
            inside = (c[:, 0] >= keep_lo[0]) & (c[:, 0] <= keep_hi[0]) & (c[:, 1] >= keep_lo[1]) & (c[:, 1] <= keep_hi[1])
            idx = idx[inside]
            if not len(idx):
                continue
            P, N, idx = simplify(P, N, idx)
            if not len(idx):
                continue
            c = P[idx].mean(1)
            e1, e2 = P[idx[:, 1]] - P[idx[:, 0]], P[idx[:, 2]] - P[idx[:, 0]]
            fn = np.cross(e1, e2)
            area = np.linalg.norm(fn, axis=1)
            good = area > 1e-10
            idx, c, fn, area = idx[good], c[good], fn[good], area[good]
            nz = fn[:, 2] / area
            VB.append(buckets_for(family(low), nz, c[:, 2], 'stairs' in low))
            VP.append(P)
            VN.append(N)
            VT.append(idx + off)
            off += len(P)
            kept += len(idx)
        VP, VN, VT, VB = np.vstack(VP), np.vstack(VN), np.vstack(VT), np.concatenate(VB)
        print(f'visual: {kept:,} triangles after thinning dense ornaments, {dropped:,} left out (decals, wires, foliage cards)')
        # vertex key: (vertex, colour) -> one GTA vertex
        vkey = VT * len(BUCKETS) + VB[:, None]
        vc = VP[VT].mean(1)[:, :2]
        cc = CP[CT].mean(1)[:, :2]
        lo = tuple(np.minimum(vc.min(0), cc.min(0)) - 0.01)
        hi = tuple(np.maximum(vc.max(0), cc.max(0)) + 0.01)
        tiles = kd_tiles(vc, vkey, cc, CT, lo, hi)
        tiles = [t for t in tiles if len(t[2]) or len(t[3])]
        print(f'{len(tiles)} tiles; visual per tile max {max(len(t[2]) for t in tiles):,}, '
              f'collision per tile max {max(len(t[3]) for t in tiles):,} ({time.time() - t0:.0f} s)')
    else:
        tiles = None
    def write_data(specs):
        # --- script data
        def stand(o, up=0.6):
            x, y, z = to_local(o)
            f = floors.below(x, y, z + up)  # spawns float a little above their floor
            return x, y, (f if f is not None else z)

        def heading(yaw):  # Source yaw (0 = +x, ccw) -> GTA heading (0 = +y, ccw), radians
            return math.radians(yaw - 90.0)

        def site(path):
            P = gltf_to_gta(np.vstack([p for _, _, p, _ in glb.triangles(path)])) - shift
            c = (P.min(0) + P.max(0)) / 2
            f = floors.best(c[0], c[1], P[:, 2].min())
            return float(c[0]), float(c[1]), (f if f is not None else float(P[:, 2].min()))

        site_a = site(os.path.join(BOMB, 'unnamed_2_23316_physics.glb'))
        site_b = site(os.path.join(BOMB, 'unnamed_2_23326_physics.glb'))
        t_pts = [stand(o) + (heading(y),) for o, y in t_sp]
        ct_pts = [stand(o) + (heading(y),) for o, y in ct_sp]
        lm_spec = [('T Spawn', 'TSpawn'), ('Outside Long', 'OutsideLong'), ('Long Doors', 'LongDoors'),
                   ('Long A', 'LongA'), ('A Site', None), ('Short / Catwalk', 'Catwalk'), ('Mid', 'Middle'),
                   ('Top of Mid', 'TopofMid'), ('Mid Doors', 'MidDoors'), ('CT Spawn', None),
                   ('B Doors', 'BDoors'), ('B Site', None), ('Upper Tunnels', 'UpperTunnel'),
                   ('Lower Tunnels', 'LowerTunnel'), ('Outside Tunnels', 'OutsideTunnel')]
        landmarks = []
        for label, place in lm_spec:
            if label == 'A Site':
                x, y, z = site_a
            elif label == 'B Site':
                x, y, z = site_b
            elif label == 'CT Spawn':
                x, y, z = ct_pts[0][:3]
            elif label == 'T Spawn':
                x, y, z = t_pts[0][:3]
            else:
                o = next(o for p, o in places if p == place)
                x, y, zh = to_local(o)
                f = floors.best(x, y, zh)
                if f is None:
                    print(f'  landmark {label}: no floor under the place, skipped')
                    continue
                z = f
            landmarks.append((label, x, y, z))
        tx, ty, tz, _ = t_pts[5]
        bay = stand(t_sp[6][0])

        top = float(np.percentile(CP[:, 2], 99.9))
        lines = ['-- Generated by cs2_x_gta6/build_dust2_cs2.py from the official CS2 de_dust2. Do not edit.',
                 '-- Metres in the map frame: x/y as CS2 (Source axes), z = 0 at the lowest spawn floor.',
                 'return {',
                 f'    half_x = {half[0] + 2:.1f}, half_y = {half[1] + 2:.1f}, top = {top + 1:.1f},',
                 '    tiles = {']
        for name, ox, oy, _, _ in specs:
            lines.append(f'        {{ model = "{name}", x = {ox:.3f}, y = {oy:.3f} }},')
        lines.append('    },')
        fmt = lambda p: '{ ' + ', '.join(f'{v:.2f}' for v in p) + ' }'  # noqa: E731
        lines.append('    t_spawns = { ' + ', '.join(fmt(p) for p in t_pts) + ' },')
        lines.append('    ct_spawns = { ' + ', '.join(fmt(p) for p in ct_pts) + ' },')
        lines.append(f'    site_a = {fmt(site_a)}, site_b = {fmt(site_b)},')
        lines.append(f'    bike_bay = {fmt(bay)},')
        lines.append('    landmarks = {')
        for label, x, y, z in landmarks:
            lines.append(f'        {{ label = "{label}", x = {x:.2f}, y = {y:.2f}, z = {z:.2f} }},')
        lines.append('    },')
        lines.append('}')
        open(LUA_OUT, 'w', newline='\n').write('\n'.join(lines) + '\n')
        print(f'script data: {LUA_OUT} ({len(landmarks)} landmarks, {len(t_pts)} T / {len(ct_pts)} CT spawns)')

    if a.dry:
        return
    if a.textured and not os.path.exists(CANDIDATES):
        sys.exit('no texture slot catalogue: run cs2_map_import/ttpf_scan.py first')
    if a.data_only:
        if a.textured:
            sys.exit('--data-only works with the colour chart build only')
        specs = [(f'{PREFIX}{ti:02d}', (t[0][0] + t[1][0]) / 2, (t[0][1] + t[1][1]) / 2, None, None)
                 for ti, t in enumerate(tiles)]
        write_data(specs)
        return

    # --- backup what is there now
    stamp = time.strftime('%Y%m%d-%H%M%S')
    bdir = os.path.join(BASE, 'backups', f'pre-cs2-full-{stamp}')
    os.makedirs(os.path.join(bdir, 'addon'), exist_ok=True)
    for f in os.listdir(os.path.join(STREAM_OUT, 'addon')):
        shutil.copy2(os.path.join(STREAM_OUT, 'addon', f), os.path.join(bdir, 'addon', f))
    for f in ('am_electronics.ztyp',):
        if os.path.exists(os.path.join(STREAM_OUT, f)):
            shutil.copy2(os.path.join(STREAM_OUT, f), os.path.join(bdir, f))
    for f in ('cs2_dust2.luau', os.path.join('lib', 'cs2_arena.luau'), os.path.join('lib', 'cs2_dust2_map.luau')):
        src = os.path.join(VODKA, 'scripts', f)
        if os.path.exists(src):
            os.makedirs(os.path.dirname(os.path.join(bdir, 'scripts', f)), exist_ok=True)
            shutil.copy2(src, os.path.join(bdir, 'scripts', f))
    print('backup:', bdir)

    if not a.textured:
        # --- drawables + collision
        donor = open(DONOR_DR, 'rb').read()
        drf, drg = stream_prop.DEFAULT_DR_FLAGS
        body = stream_prop.body_shader(donor, drf)
        uv_of = [((c + 0.5) / stream_prop.PALETTE_SIDE, (r + 0.5) / stream_prop.PALETTE_SIDE) for c, r in SWATCH.values()]
        addon = os.path.join(STREAM_OUT, 'addon')
        for f in os.listdir(addon):
            if f.endswith('.zdr') and (f.startswith(PREFIX) or f.startswith('cs2_dust2')):
                os.remove(os.path.join(addon, f))
        names, specs = [], []
        total_bytes = 0
        for ti, (tlo, thi, vi, ci) in enumerate(tiles):
            name = f'{PREFIX}{ti:02d}'
            ox, oy = (tlo[0] + thi[0]) / 2, (tlo[1] + thi[1]) / 2
            o = np.array([ox, oy, 0.0])
            m = Mesh()
            keys, inv = np.unique(vkey[vi].ravel(), return_inverse=True)
            vids, bks = keys // len(BUCKETS), keys % len(BUCKETS)
            lp = VP[vids] - o
            for p, n, b in zip(lp.tolist(), VN[vids].tolist(), bks.tolist()):
                if n == [0.0, 0.0, 0.0]:
                    n = [0.0, 0.0, 1.0]
                m.pos.append(tuple(p))
                m.nrm.append(tuple(n))
                m.uv.append(uv_of[b])
            m.tris = [tuple(t) for t in inv.reshape(-1, 3).tolist()]
            if not m.tris:  # collision only: one tiny invisible triangle keeps the drawable valid
                c0 = CP[CT[ci[0], 0]] - o
                for k in range(3):
                    m.pos.append(tuple(c0.tolist()))
                    m.nrm.append((0.0, 0.0, 1.0))
                    m.uv.append(uv_of[0])
                m.tris = [(0, 1, 2)]
            out = drawable_write.transplant(donor, drf, drg, [[(body, m)]], body, [300, 500, 800, 9998])
            out = drawable_write.share_textures(out, stream_prop.PALETTE_SHADER, body,
                                                [drawable_write.DIFFUSE_TEX, drawable_write.SPECULAR_TEX])
            cl_lo = cl_hi = None
            if len(ci):
                used, cinv = np.unique(CT[ci].ravel(), return_inverse=True)
                cpos = (CP[used] - o).tolist()
                ctri = [tuple(t) for t in cinv.reshape(-1, 3).tolist()]
                out, g = bn6_write.patch_zdr(out, [tuple(p) for p in cpos], ctri)
                cl_lo, cl_hi = g.lo, g.hi
            open(os.path.join(addon, name + '.zdr'), 'wb').write(out)
            total_bytes += len(out)
            pts = np.array(m.pos)
            blo, bhi = pts.min(0), pts.max(0)
            if cl_lo is not None:
                blo, bhi = np.minimum(blo, cl_lo), np.maximum(bhi, cl_hi)
            names.append(name)
            specs.append((name, ox, oy, blo.tolist(), bhi.tolist()))
            print(f'  {name}: {len(m.tris):6,} tris {len(m.pos):6,} verts, collision {len(ci):6,} tris, '
                  f'{len(out) / 1e6:5.1f} MB at ({ox:6.1f}, {oy:6.1f})')
        print(f'drawables: {len(names)} files, {total_bytes / 1e6:.1f} MB')
    else:
        names, specs = textured_pieces(a, CP, CT, shift, half, bdir)

    # --- archetypes
    typ = map_types.add_many(open(DONOR_TYP, 'rb').read(), stream_prop.DEFAULT_MODEL, names)
    m = map_types.Meta(bytearray(typ))
    _, ptrs = map_types._archetypes(m)
    _, fields = m.structs[map_types.meta_hash('CBaseArchetypeDef')]
    for name, _, _, blo, bhi in specs:
        at = m.where(map_types._find(m, ptrs, name))
        F = lambda f: at + fields[map_types.meta_hash(f)][0]  # noqa: E731
        bmin = [blo[k] - 1 for k in range(3)]
        bmax = [bhi[k] + 1 for k in range(3)]
        c = [(bmin[k] + bmax[k]) / 2 for k in range(3)]
        struct.pack_into('<3f', m.s, F('bbMin'), *bmin)
        struct.pack_into('<3f', m.s, F('bbMax'), *bmax)
        struct.pack_into('<3f', m.s, F('bsCentre'), *c)
        struct.pack_into('<f', m.s, F('bsRadius'), math.dist(bmin, c))
        struct.pack_into('<f', m.s, F('lodDist'), 1000.0)
        struct.pack_into('<f', m.s, F('hdTextureDist'), 400.0)
        struct.pack_into('<I', m.s, F('physicsDictionary'), joaat(name))
    tf, tg = stream_prop.DEFAULT_TYP_FLAGS
    open(os.path.join(STREAM_OUT, 'am_electronics.ztyp'), 'wb').write(map_types.resource(bytes(m.s), tf, tg))
    print(f'archetypes: {len(names)} added to am_electronics.ztyp')

    write_data(specs)
    print(f'done in {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
