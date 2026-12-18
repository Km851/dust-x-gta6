"""Minimal GLB reader: world-space triangles of every mesh node (node transforms applied)."""
import json
import struct

import numpy as np

COMP = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NCOMP = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}


def load(path):
    if path.lower().endswith('.gltf'):
        import os
        js = json.load(open(path))
        if len(js.get('buffers', [])) != 1:
            raise SystemExit('only single-buffer glTF files are read')
        return js, open(os.path.join(os.path.dirname(path), js['buffers'][0]['uri']), 'rb').read()
    data = open(path, 'rb').read()
    magic, ver, length = struct.unpack_from('<III', data, 0)
    assert magic == 0x46546C67, 'not a GLB'
    off, js, binc = 12, None, None
    while off < length:
        clen, ctype = struct.unpack_from('<II', data, off)
        chunk = data[off + 8:off + 8 + clen]
        if ctype == 0x4E4F534A:
            js = json.loads(chunk)
        elif ctype == 0x004E4942:
            binc = chunk
        off += 8 + clen
    return js, binc


def accessor(js, binc, i):
    a = js['accessors'][i]
    bv = js['bufferViews'][a['bufferView']]
    n = NCOMP[a['type']]
    dt = np.dtype(COMP[a['componentType']])
    start = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = bv.get('byteStride', 0) or n * dt.itemsize
    if stride == n * dt.itemsize:
        arr = np.frombuffer(binc, dt, a['count'] * n, start).reshape(a['count'], n)
    else:
        rows = np.frombuffer(binc, np.uint8, stride * a['count'], start).reshape(a['count'], stride)
        arr = rows[:, :n * dt.itemsize].copy().view(dt).reshape(a['count'], n)
    if a.get('normalized') and dt.kind in 'iu':
        arr = arr.astype(np.float64) / np.iinfo(dt).max
    return arr


def node_matrix(nd):
    if 'matrix' in nd:
        return np.array(nd['matrix'], dtype=np.float64).reshape(4, 4).T
    t = np.array(nd.get('translation', [0, 0, 0]), dtype=np.float64)
    x, y, z, w = nd.get('rotation', [0, 0, 0, 1])
    s = np.array(nd.get('scale', [1, 1, 1]), dtype=np.float64)
    r = np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                  [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                  [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])
    m = np.eye(4)
    m[:3, :3] = r * s
    m[:3, 3] = t
    return m


def triangles(path, normals=False, extra=False):
    """[(mesh_name, material_name, positions Nx3, indices Mx3[, normals Nx3])] in world space,
    each primitive compacted to the vertices its triangles use."""
    js, binc = load(path)
    mats = [m.get('name', f'mat{i}') for i, m in enumerate(js.get('materials', []))]
    out = []

    def walk(ni, parent):
        nd = js['nodes'][ni]
        m = parent @ node_matrix(nd)
        if 'mesh' in nd:
            mesh = js['meshes'][nd['mesh']]
            for prim in mesh['primitives']:
                if prim.get('mode', 4) != 4:
                    continue
                pos_all = accessor(js, binc, prim['attributes']['POSITION'])
                if 'indices' in prim:
                    idx = accessor(js, binc, prim['indices']).reshape(-1, 3).astype(np.int64)
                else:
                    idx = np.arange(len(pos_all)).reshape(-1, 3)
                used, idx = np.unique(idx, return_inverse=True)
                idx = idx.reshape(-1, 3)
                pos = pos_all[used].astype(np.float64)
                pos = pos @ m[:3, :3].T + m[:3, 3]
                flip = np.linalg.det(m[:3, :3]) < 0
                if flip:
                    idx = idx[:, [0, 2, 1]]
                mat = mats[prim['material']] if 'material' in prim and mats else ''
                item = [mesh.get('name', ''), mat, pos, idx]
                if normals:
                    if 'NORMAL' in prim['attributes']:
                        nr = accessor(js, binc, prim['attributes']['NORMAL'])[used].astype(np.float64)[:, :3]
                        nr = nr @ np.linalg.inv(m[:3, :3])
                        nr /= np.maximum(np.linalg.norm(nr, axis=1, keepdims=True), 1e-12)
                    else:
                        nr = None
                    item.append(nr)
                if extra:  # material index and first texture coordinates
                    uv = prim['attributes'].get('TEXCOORD_0')
                    item.append(prim.get('material', -1))
                    item.append(accessor(js, binc, uv)[used].astype(np.float64) if uv is not None else None)
                out.append(tuple(item))
        for c in nd.get('children', []):
            walk(c, m)

    scene = js['scenes'][js.get('scene', 0)]
    for ni in scene.get('nodes', []):
        walk(ni, np.eye(4))
    return out
