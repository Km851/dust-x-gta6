"""Triangle-mesh collision for GTA VI 1.0.2.1 drawables (.zdr).

Writes a real `phBound` collision built from an arbitrary triangle mesh and
makes it the drawable's own collision (the bound pointer at drawable +0xC8),
so a frozen prop of that model blocks peds, vehicles and bullets exactly where
its triangles are.

Layout, measured on the game's own files (see bounds_re/ and OpenRAGE's
rage-formats collision/bn6.rs, ybn_write.rs):

* composite (kind 6), 0xC0 bytes: 0x14 radius, 0x20 box max (w margin),
  0x30 box min (w refcount), 0x40 box centre, 0x50 centroid, 0x60 inertia
  (w volume), 0x70 children, 0x78/0x80 transforms (4x4 floats, identity),
  0x88 per child 16 bytes of collision flags (type u64, include u64),
  0x98/0x9A child count, 0x9C = 5, 0xA0 no hierarchy for a few children.
* geometry (kind 5), 0x150 bytes: box as above, 0x84 vertex count, 0x88
  polygons, 0x90 vertex quantum, 0xA0 vertex centre, 0xB0 vertices
  (3 x i16), 0xD0/0xD4 vertex and polygon counts, 0xF0 materials (8 bytes),
  0x118 material number per polygon, 0x120 material count, 0x130 hierarchy,
  0x138-0x150 optional tag tables (left empty).
* polygon (16 bytes): bytes 0-2 per edge (corners k,k+1): the dihedral angle
  of a convex edge in steps of 180/255 degrees (>= 1), 0 for a flat or
  concave edge, 0xFF for an edge with no neighbour; byte 3 the kind (0 =
  triangle); 4/6/8 the vertex numbers; 10/12/14 the polygon across each edge
  (-1: none).
* hierarchy (0x70 bytes): 0x00 min, 0x10 max, 0x20 centre, 0x30 1/quantum,
  0x40 quantum (the vertex grid), 0x50 nodes, count, capacity; no subtree
  headers. Node (16 bytes): quantized box (6 x i16 about the centre), then a
  leaf's first polygon and count (<= 4, leaves in polygon order) or an inner
  node's subtree size and 0, depth first (as GTA V / Bullet's quantized BVH).

The unknown parts of every structure are copied from a donor drawable that
has this exact shape of collision (prefab_am_Chickee_part005: a composite of
three triangle meshes, one per collision role).
"""
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rsc8  # noqa: E402

SYS = 0x50000000
COMPOSITE_SIZE = 0xC0
GEOMETRY_SIZE = 0x150
BVH_SIZE = 0x70
LEAF_ITEMS = 4
MAX_ITEMS = 0x7FFF
DEFAULT_MATERIAL = 0x317B  # what the game's own terrain collision uses

HERE = os.path.dirname(os.path.abspath(__file__))
DONOR = os.path.join(HERE, 'donor_colliders', 'prefab_am_Chickee_part005.#dr')


def _u16(d, o): return struct.unpack_from('<H', d, o)[0]
def _u64(d, o): return struct.unpack_from('<Q', d, o)[0]
def _ptr(d, o):
    p = _u64(d, o)
    return p - SYS if SYS <= p < SYS + len(d) else None


def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


class Donor:
    """The structures of the donor's collision, to copy unknown fields from."""

    def __init__(self, path=DONOR):
        d = open(path, 'rb').read()
        root = _ptr(d, 0xC8)
        if root is None or d[root + 16] != 6:
            raise SystemExit('the collision donor has no composite collision')
        n = _u16(d, root + 0x98)
        children = _ptr(d, root + 0x70)
        flags = _ptr(d, root + 0x88)
        self.composite = bytearray(d[root:root + COMPOSITE_SIZE])
        self.roles = []
        for i in range(n):
            c = _ptr(d, children + i * 8)
            if d[c + 16] != 5:
                continue
            geo = bytearray(d[c:c + GEOMETRY_SIZE])
            bvh = bytearray(d[_ptr(d, c + 0x130):_ptr(d, c + 0x130) + BVH_SIZE])
            self.roles.append((bytes(d[flags + i * 16:flags + i * 16 + 16]), geo, bvh))
        if not self.roles:
            raise SystemExit('the collision donor has no triangle-mesh children')


class Built:
    pass


def build(positions, triangles, material=DEFAULT_MATERIAL):
    """Quantized vertices, ordered polygons with edge data, and the hierarchy."""
    tris = [t for t in triangles if len({t[0], t[1], t[2]}) == 3]
    used = sorted({i for t in tris for i in t})
    lo = [min(positions[i][k] for i in used) for k in range(3)]
    hi = [max(positions[i][k] for i in used) for k in range(3)]
    centre = [(lo[k] + hi[k]) / 2 for k in range(3)]
    quantum = [max((hi[k] - lo[k]) / 65534.0, 1e-6) for k in range(3)]

    def q(p): return tuple(max(-32767, min(32767, round((p[k] - centre[k]) / quantum[k]))) for k in range(3))
    def dq(v): return tuple(v[k] * quantum[k] + centre[k] for k in range(3))

    seen, verts, polys = {}, [], []
    for t in tris:
        idx = []
        for i in t:
            v = q(positions[i])
            if v not in seen:
                seen[v] = len(verts)
                verts.append(v)
            idx.append(seen[v])
        if len(set(idx)) < 3:
            continue  # collapsed by quantization
        a, b, c = (dq(verts[i]) for i in idx)
        n = cross(sub(b, a), sub(c, a))
        if dot(n, n) < 1e-14:
            continue  # no area
        polys.append(tuple(idx))
    if len(verts) > MAX_ITEMS or len(polys) > MAX_ITEMS:
        raise SystemExit(f'{len(verts)} vertices / {len(polys)} polygons: at most {MAX_ITEMS} each per bound')

    real = [dq(v) for v in verts]
    boxes = []
    for p in polys:
        c = [real[i] for i in p]
        boxes.append((tuple(min(x[k] for x in c) for k in range(3)), tuple(max(x[k] for x in c) for k in range(3))))

    order = list(range(len(polys)))
    nodes = []

    def node(items, first):
        mn = [min(boxes[i][0][k] for i in items) for k in range(3)]
        mx = [max(boxes[i][1][k] for i in items) for k in range(3)]
        at = len(nodes)
        if len(items) <= LEAF_ITEMS:
            nodes.append([mn, mx, first, len(items)])
            return items
        nodes.append([mn, mx, 0, 0])
        cen = lambda i, k: (boxes[i][0][k] + boxes[i][1][k]) / 2  # noqa: E731
        span = [max(cen(i, k) for i in items) - min(cen(i, k) for i in items) for k in range(3)]
        axis = max(range(3), key=lambda k: span[k])
        items = sorted(items, key=lambda i: cen(i, axis))
        half = len(items) // 2
        left = node(items[:half], first)
        right = node(items[half:], first + half)
        nodes[at][2] = len(nodes) - at
        return left + right

    sys.setrecursionlimit(10000)
    order = node(order, 0)
    if len(nodes) > MAX_ITEMS:
        raise SystemExit('the collision hierarchy is too large for one bound')
    ordered = [polys[i] for i in order]

    # neighbours and edge angles, in the new order
    edges = {}
    for i, p in enumerate(ordered):
        for k in range(3):
            a, b = p[k], p[(k + 1) % 3]
            edges.setdefault((min(a, b), max(a, b)), []).append(i)
    normals = []
    for p in ordered:
        a, b, c = (real[i] for i in p)
        n = cross(sub(b, a), sub(c, a))
        ln = math.sqrt(dot(n, n))
        normals.append((n[0] / ln, n[1] / ln, n[2] / ln))
    out = []
    for i, p in enumerate(ordered):
        nb, eb = [], []
        for k in range(3):
            a, b = p[k], p[(k + 1) % 3]
            others = [j for j in edges[(min(a, b), max(a, b))] if j != i]
            if not others:
                nb.append(-1)
                eb.append(0xFF)
                continue
            # prefer a neighbour that walks the edge the other way (a proper manifold pair)
            j = next((j for j in others if (b, a) in ((ordered[j][m], ordered[j][(m + 1) % 3]) for m in range(3))), others[0])
            nb.append(j)
            far = [v for v in ordered[j] if v not in (a, b)]
            ang = math.degrees(math.acos(max(-1.0, min(1.0, dot(normals[i], normals[j])))))
            convex = bool(far) and dot(normals[i], sub(real[far[0]], real[p[0]])) < -1e-5
            eb.append(max(1, min(254, round(ang * 255 / 180))) if convex else 0)
        out.append((p, nb, eb))

    g = Built()
    g.lo, g.hi, g.centre, g.quantum = lo, hi, centre, quantum
    g.verts, g.polys, g.nodes, g.material = verts, out, nodes, material
    return g


def _pad16(b):
    b = bytearray(b)
    b += bytes(-len(b) % 16)
    return b


def _box(d, at, lo, hi):
    c = [(lo[k] + hi[k]) / 2 for k in range(3)]
    h = [hi[k] - c[k] for k in range(3)]
    struct.pack_into('<f', d, at + 0x14, math.sqrt(dot(h, h)))
    struct.pack_into('<3f', d, at + 0x20, *hi)
    struct.pack_into('<3f', d, at + 0x30, *lo)
    struct.pack_into('<3f', d, at + 0x40, *c)
    struct.pack_into('<3f', d, at + 0x50, *c)


class Writer:
    """Appends structures to a system part, recording where pointers go."""

    def __init__(self, sys_part):
        self.s = bytearray(sys_part)
        self.s += bytes(-len(self.s) % 16)

    def add(self, data):
        at = len(self.s)
        self.s += _pad16(data)
        return at

    def point(self, at, target):
        struct.pack_into('<Q', self.s, at, SYS + target)


def append_collision(sys_part, g, donor):
    """Writes the collision into `sys_part` (bytes) and returns the new system
    part and the offset of the root composite."""
    w = Writer(sys_part)
    verts = b''.join(struct.pack('<3h', *v) for v in g.verts)
    polys = bytearray()
    for p, nb, eb in g.polys:
        polys += bytes((eb[0], eb[1], eb[2], 0)) + struct.pack('<3H3h', *p, *nb)
    q = lambda v, up: [max(-32768, min(32767, (math.ceil if up else math.floor)((v[k] - g.centre[k]) / g.quantum[k]))) for k in range(3)]  # noqa: E731
    nodes = b''.join(struct.pack('<6h2H', *q(n[0], False), *q(n[1], True), n[2], n[3]) for n in g.nodes)
    a_verts = w.add(verts)
    a_polys = w.add(polys)
    a_nodes = w.add(nodes)
    a_mat = w.add(struct.pack('<Q', g.material))
    a_pmat = w.add(bytes(len(g.polys)))

    children = []
    for flags, geo_t, bvh_t in donor.roles:
        bvh = bytearray(bvh_t)
        struct.pack_into('<3f', bvh, 0x00, *g.lo)
        struct.pack_into('<3f', bvh, 0x10, *g.hi)
        struct.pack_into('<3f', bvh, 0x20, *g.centre)
        struct.pack_into('<3f', bvh, 0x30, *(1.0 / x for x in g.quantum))
        struct.pack_into('<3f', bvh, 0x40, *g.quantum)
        struct.pack_into('<II', bvh, 0x58, len(g.nodes), len(g.nodes))
        bvh[0x60:0x70] = bytes(16)
        a_bvh = w.add(bvh)
        w.point(a_bvh + 0x50, a_nodes)

        geo = bytearray(geo_t)
        _box(geo, 0, g.lo, g.hi)
        struct.pack_into('<4f', geo, 0x60, 1.0, 1.0, 1.0, 1.0)
        geo[0x70:0x80] = bytes(16)
        struct.pack_into('<I', geo, 0x84, len(g.verts))
        struct.pack_into('<3f', geo, 0x90, *g.quantum)
        struct.pack_into('<3f', geo, 0xA0, *g.centre)
        geo[0xB8:0xD0] = bytes(0x18)
        struct.pack_into('<II', geo, 0xD0, len(g.verts), len(g.polys))
        geo[0xF8:0x118] = bytes(0x20)
        geo[0x120] = 1
        geo[0x121:0x130] = bytes(0xF)
        geo[0x138:0x150] = bytes(0x18)
        a_geo = w.add(geo)
        for off, target in ((0x88, a_polys), (0xB0, a_verts), (0xF0, a_mat), (0x118, a_pmat), (0x130, a_bvh)):
            w.point(a_geo + off, target)
        children.append((flags, a_geo))

    n = len(children)
    a_list = w.add(bytes(8 * n))
    for i, (_, a) in enumerate(children):
        w.point(a_list + i * 8, a)
    ident = struct.pack('<16f', 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0)
    a_tr = w.add(ident * n)
    a_flags = w.add(b''.join(f for f, _ in children))
    comp = bytearray(donor.composite)
    comp[0:16] = bytes(16)
    _box(comp, 0, g.lo, g.hi)
    size = [g.hi[k] - g.lo[k] for k in range(3)]
    struct.pack_into('<3f', comp, 0x60, *(size[(k + 1) % 3] ** 2 + size[(k + 2) % 3] ** 2 for k in range(3)))
    comp[0x90:0x98] = bytes(8)
    struct.pack_into('<HH', comp, 0x98, n, n)
    comp[0xA0:0xC0] = bytes(0x20)
    a_comp = w.add(comp)
    w.point(a_comp + 0x70, a_list)
    w.point(a_comp + 0x78, a_tr)
    w.point(a_comp + 0x80, a_tr)
    w.point(a_comp + 0x88, a_flags)
    return bytes(w.s), a_comp


def patch_zdr(zdr_bytes, positions, triangles, material=DEFAULT_MATERIAL, donor=None):
    """The .zdr with its collision (drawable +0xC8) replaced by the mesh."""
    donor = donor or Donor()
    magic, _, sys_flags, gfx_flags = struct.unpack_from('<4I', zdr_bytes, 0)
    if magic != rsc8.MAGIC:
        raise SystemExit('not an RSC8 resource')
    ss = sys_flags & rsc8.SYSTEM_SIZE_MASK
    gs = gfx_flags & rsc8.GRAPHICS_SIZE_MASK
    sys_part = zdr_bytes[16:16 + ss]
    gfx_part = zdr_bytes[16 + ss:16 + ss + gs]
    # appended after the whole (padded) system part: trailing zeros may be real, empty structures
    g = build(positions, triangles, material)
    new_sys, root = append_collision(sys_part, g, donor)
    s = bytearray(new_sys)
    struct.pack_into('<Q', s, 0xC8, SYS + root)
    return rsc8.resource(bytes(s), gfx_part, sys_flags, gfx_flags), g


def read_obj(path):
    pos, tris = [], []
    for line in open(path, errors='ignore'):
        if line.startswith('v '):
            a = line.split()
            pos.append((float(a[1]), float(a[2]), float(a[3])))
        elif line.startswith('f '):
            idx = [int(p.split('/')[0]) - 1 for p in line.split()[1:]]
            for k in range(1, len(idx) - 1):
                tris.append((idx[0], idx[k], idx[k + 1]))
    return pos, tris


def main():
    import argparse
    ap = argparse.ArgumentParser(description='Give a .zdr a triangle-mesh collision from an OBJ (same space as the model).')
    ap.add_argument('--zdr', required=True)
    ap.add_argument('--obj', required=True)
    ap.add_argument('--out')
    ap.add_argument('--material', type=lambda s: int(s, 0), default=DEFAULT_MATERIAL)
    a = ap.parse_args()
    pos, tris = read_obj(a.obj)
    data, g = patch_zdr(open(a.zdr, 'rb').read(), pos, tris, a.material)
    open(a.out or a.zdr, 'wb').write(data)
    print(f'collision: {len(g.verts)} vertices, {len(g.polys)} triangles, {len(g.nodes)} nodes, '
          f'box {[round(x, 2) for x in g.lo]} .. {[round(x, 2) for x in g.hi]}')


if __name__ == '__main__':
    main()
