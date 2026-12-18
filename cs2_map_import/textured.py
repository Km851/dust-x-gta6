"""The CS2 Dust 2 world as textured map pieces.

Every CS2 material becomes a picture: the base colour texture times its tint.
Materials whose texture never repeats on a surface (props, doors, crates...)
share atlases: each gets a square cell and its coordinates are moved into it.
Materials that repeat (walls, floors) keep a texture of their own, so the
repeat still works. Each texture's triangles are then split into pieces that
fit one GTA VI geometry.
"""
import os

import numpy as np
from PIL import Image
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

import cs2_materials
import glb

ATLAS = 2048
ATLAS_FILL = 0.4  # busy CS2 pictures pack to ~0.75 of their size: a 2048 slot holds a 40% full atlas whole
UV_Q = 16  # coordinates merge only within 1/16 of the texture when thinning


# ------------------------------------------------------------- thinning

def _cluster(P, N, UV, idx, cell):
    """Vertex clustering that keeps texture seams: corners in one cell take its
    mean position; a corner keeps its own normal direction and coordinates."""
    q = np.floor(P / cell).astype(np.int64)
    _, pc = np.unique(q, axis=0, return_inverse=True)
    pc = pc.ravel()
    t = pc[idx]
    kept = np.where((t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2]))[0]
    idx = idx[kept]
    if not len(idx):
        return P[:0], N[:0], UV[:0], idx, kept
    used = np.unique(idx.ravel())
    key = np.c_[pc[used], np.round(N[used] * 2).astype(np.int64), np.floor(UV[used] * UV_Q).astype(np.int64)]
    uk, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.ravel()
    remap = np.full(len(P), -1, dtype=np.int64)
    remap[used] = inv
    g = len(uk)
    cnt = np.bincount(pc).astype(np.float64)
    cpos = np.stack([np.bincount(pc, P[:, k]) / cnt for k in range(3)], 1)
    w = np.bincount(inv, minlength=g).astype(np.float64)
    ns = np.stack([np.bincount(inv, N[used, k], minlength=g) for k in range(3)], 1)
    nn = ns / np.maximum(np.linalg.norm(ns, axis=1, keepdims=True), 1e-12)
    uv = np.stack([np.bincount(inv, UV[used, k], minlength=g) / w for k in range(2)], 1)
    return cpos[uk[:, 0]], nn, uv, remap[idx], kept


KEEP_SHARE = 0.85  # a surface that thinning shrinks below this share of its area stays as it was


def tri_area(P, idx):
    return 0.5 * np.linalg.norm(np.cross(P[idx[:, 1]] - P[idx[:, 0]], P[idx[:, 2]] - P[idx[:, 0]]), axis=1)


def welded(P, idx, tol=0.002):
    """Corner numbers that ignore texture seams (corners at one spot share one)."""
    _, w = np.unique(np.round(P / tol).astype(np.int64), axis=0, return_inverse=True)
    return w.ravel()[idx], int(w.max()) + 1


def simplify(P, N, UV, idx, density, cells):
    if not len(idx):
        return P, N, UV, idx
    area = tri_area(P, idx)
    limit = density * max(area.sum(), 1e-3)
    if len(idx) <= limit:
        return P, N, UV, idx
    wt, nw = welded(P, idx)
    nc, lab = components(nw, wt)
    tlab = lab[wt[:, 0]]
    before = np.bincount(tlab, area, minlength=nc)
    k = 0
    for k, cell in enumerate(cells):
        if len(_cluster(P, N, UV, idx, cell)[3]) <= limit:
            break
    # surfaces that thinning eats (trims, frames, planks thinner than a cell) try finer cells,
    # and keep their own triangles if even the finest one eats them
    outs, todo = [], np.ones(len(idx), bool)
    for cell in cells[k::-1]:
        sub = np.where(todo)[0]
        P2, N2, UV2, i2, kept = _cluster(P, N, UV, idx[sub], cell)
        after = np.bincount(tlab[sub[kept]], tri_area(P2, i2) if len(i2) else np.zeros(0), minlength=nc)
        ok = after >= KEEP_SHARE * before
        good = ok[tlab[sub[kept]]]
        if good.any():
            outs.append((P2, N2, UV2, i2[good]))
        todo &= ~ok[tlab]
        if not todo.any():
            break
    if todo.any():
        outs.append((P, N, UV, idx[todo]))
    P3, N3, UV3, T3 = merge(outs)
    used, inv = np.unique(T3, return_inverse=True)
    return P3[used], N3[used], UV3[used], inv.reshape(-1, 3)


def components(n, idx):
    e = np.r_[idx[:, [0, 1]], idx[:, [1, 2]]]
    return connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)), directed=False)


def unit_shift(UV, idx):
    """Moves each connected surface by whole texture repeats so it starts in
    the 0..1 square. -> (UV, per triangle: does it stay inside 0..1)."""
    nc, lab = components(len(UV), idx)
    lo = np.full((nc, 2), np.inf)
    hi = np.full((nc, 2), -np.inf)
    np.minimum.at(lo, lab, UV)
    np.maximum.at(hi, lab, UV)
    base = np.floor(lo + 1e-4)
    fits = np.all(np.floor(hi - 1e-4) == base, axis=1)
    return UV - base[lab], fits[lab[idx[:, 0]]]


def centre_shift(UV, idx):
    """Moves each connected surface by whole repeats so it sits around 0 (the
    stored coordinates have a range: smaller is finer)."""
    nc, lab = components(len(UV), idx)
    lo = np.full((nc, 2), np.inf)
    hi = np.full((nc, 2), -np.inf)
    np.minimum.at(lo, lab, UV)
    np.maximum.at(hi, lab, UV)
    return UV - np.floor((lo + hi) / 2)[lab]


# ------------------------------------------------------------- collecting

# see-through effects (airborne dust haze, light shafts, steam): CS2 fades them into the scene,
# drawn solid they are the floating tan slabs and triangles
SKIP_SHADERS = ('csgo_effects.vfx',)
KEEP_ANYWAY = ('crate', 'metal_panels')  # names a drop word catches by accident ('_decals', '_alpha')
BACK_AREA = 1.0  # square metres: open surfaces this big get a back side (CS2 walls have one side)


def back_faces(P, N, UV, idx):
    """Open surfaces (CS2 walls have one side) of BACK_AREA or more get a back side, whole:
    a back side on some triangles of a surface only shows up as loose triangles."""
    if not len(idx):
        return P, N, UV, idx
    wt, nw = welded(P, idx)
    nc, lab = components(nw, wt)
    tlab = lab[wt[:, 0]]
    e = np.sort(np.r_[wt[:, [0, 1]], wt[:, [1, 2]], wt[:, [2, 0]]], 1)
    ue, cnt = np.unique(e, axis=0, return_counts=True)
    open_ = np.zeros(nc, bool)
    open_[lab[ue[cnt == 1][:, 0]]] = True
    big = np.bincount(tlab, tri_area(P, idx), minlength=nc) >= BACK_AREA
    two = idx[(open_ & big)[tlab]]
    if not len(two):
        return P, N, UV, idx
    v = two[:, [0, 2, 1]].ravel()
    n0 = len(P)
    return (np.vstack([P, P[v]]), np.vstack([N, -N[v]]), np.vstack([UV, UV[v]]),
            np.vstack([idx, n0 + np.arange(len(v)).reshape(-1, 3)]))


def collect(world, to_gta, axes, keep, drop, density, cells):
    """{group key: dict(P, N, UV, T, info, unit_ok, bad)} for the kept part of the world.
    to_gta: glTF positions -> map metres, axes: glTF directions -> map; keep(centres) -> bool mask."""
    by_mat, info = cs2_materials.groups(world)
    import json
    shader = [m.get('extras', {}).get('vmat', {}).get('ShaderName', '') for m in json.load(open(world))['materials']]
    out = {}
    for name, mat, p, idx, nrm, mi, uv in glb.triangles(world, normals=True, extra=True):
        low = name.lower()
        if shader[mi] in SKIP_SHADERS:
            continue
        if (any(k in low for k in drop) or any(k in mat.lower() for k in drop)) and \
                not any(k in low or k in mat.lower() for k in KEEP_ANYWAY):
            continue
        P = to_gta(p)
        N = axes(nrm) if nrm is not None else np.tile([0.0, 0.0, 1.0], (len(P), 1))
        idx = idx[keep(P[idx].mean(1))]
        if not len(idx):
            continue
        UV = uv if uv is not None else np.zeros((len(P), 2))
        P, N, UV, idx = simplify(P, N, UV, idx, density, cells)
        if not len(idx):
            continue
        e1, e2 = P[idx[:, 1]] - P[idx[:, 0]], P[idx[:, 2]] - P[idx[:, 0]]
        idx = idx[np.linalg.norm(np.cross(e1, e2), axis=1) > 1e-10]
        if not len(idx):
            continue
        used, idx = np.unique(idx, return_inverse=True)
        idx = idx.reshape(-1, 3)
        P, N, UV = P[used], N[used], UV[used]
        zero = np.linalg.norm(N, axis=1) < 1e-6
        N[zero] = (0.0, 0.0, 1.0)
        P, N, UV, idx = back_faces(P, N, UV, idx)
        su, inside = unit_shift(UV, idx)
        key = by_mat[mi]
        g = out.setdefault(key, dict(parts=[], info=info[key], tris=0, bad=0))
        g['parts'].append((P, N, UV, su, idx))
        g['tris'] += len(idx)
        g['bad'] += int((~inside).sum())
    return out


# ------------------------------------------------------------- textures

def pow2_at_most(n, top):
    s = 1
    while s * 2 <= min(n, top):
        s *= 2
    return s


def cell_size(g):
    native = cs2_materials.native_size(g['info']) or 64
    want = 1024 if g['tris'] > 30000 else 512 if g['tris'] > 3000 else 256 if g['tris'] > 300 else 128
    return max(64, min(want, pow2_at_most(native, 1024)))


def tile_size(g):
    native = cs2_materials.native_size(g['info']) or 64
    want = 1024 if g['tris'] > 3000 else 512 if g['tris'] > 300 else 256
    return max(256, min(want, pow2_at_most(max(native, 256), 1024)))


class Buddy:
    """Square power-of-two cells in square atlases (a buddy allocator)."""

    def __init__(self, side, fill=1.0):
        self.side = side
        self.fill = fill  # share of each atlas that may be used: the empty rest packs to almost nothing
        self.atlases = []  # free lists per atlas: {size: [(x, y)]}
        self.used = []

    def take(self, size):
        for ai, free in enumerate(self.atlases):
            if self.used[ai] + size * size > self.fill * self.side ** 2:
                continue
            got = self._take(free, size)
            if got:
                self.used[ai] += size * size
                return ai, got
        self.atlases.append({self.side: [(0, 0)]})
        self.used.append(size * size)
        return len(self.atlases) - 1, self._take(self.atlases[-1], size)

    def _take(self, free, size):
        s = size
        while s <= self.side and not free.get(s):
            s *= 2
        if s > self.side:
            return None
        x, y = free[s].pop()
        while s > size:
            s //= 2
            free.setdefault(s, []).extend([(x + s, y + s), (x, y + s), (x + s, y)])
        return x, y


def plan(groups, bad_share=0.02):
    """-> textures [dict(kind, size, cells or group)], pieces per texture
    {texture index: [(P, N, UV, T)]} with coordinates for that texture."""
    textures, parts_of = [], {}
    buddy = Buddy(ATLAS, ATLAS_FILL)
    atlas_tex = {}
    order = sorted(groups.items(), key=lambda kv: -kv[1]['tris'])
    for key, g in order:
        if g['bad'] <= bad_share * g['tris']:
            c = cell_size(g)
            ai, (x, y) = buddy.take(c)
            if ai not in atlas_tex:
                atlas_tex[ai] = len(textures)
                textures.append(dict(kind='atlas', size=ATLAS, cells=[]))
            ti = atlas_tex[ai]
            textures[ti]['cells'].append((x, y, c, g['info']))
            pad = max(2, c // 64)
            for P, N, UV, su, idx in g['parts']:
                u = np.clip(su, 0.0, 1.0)
                uv = np.c_[(x + pad + u[:, 0] * (c - 2 * pad)) / ATLAS, (y + pad + u[:, 1] * (c - 2 * pad)) / ATLAS]
                parts_of.setdefault(ti, []).append((P, N, uv, idx))
        else:
            ti = len(textures)
            textures.append(dict(kind='tile', size=tile_size(g), info=g['info']))
            for P, N, UV, su, idx in g['parts']:
                parts_of.setdefault(ti, []).append((P, N, centre_shift(UV, idx), idx))
    return textures, parts_of


def picture(tex):
    """The texture's RGB picture."""
    if tex['kind'] == 'tile':
        return cs2_materials.picture(tex['info'], tex['size'])
    im = Image.new('RGB', (ATLAS, ATLAS), (0, 0, 0))
    for x, y, c, info in tex['cells']:
        pad = max(2, c // 64)
        inner = cs2_materials.picture(info, c - 2 * pad)
        a = np.pad(np.asarray(inner), ((pad, pad), (pad, pad), (0, 0)), mode='edge')
        im.paste(Image.fromarray(a), (x, y))
    return im


def merge(parts):
    """One (P, N, UV, T) from several."""
    P, N, UV, T, off = [], [], [], [], 0
    for p, n, uv, idx in parts:
        P.append(p)
        N.append(n)
        UV.append(uv)
        T.append(idx + off)
        off += len(p)
    return np.vstack(P), np.vstack(N), np.vstack(UV), np.vstack(T)
