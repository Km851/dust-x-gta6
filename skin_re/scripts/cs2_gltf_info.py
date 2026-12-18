"""Summarise a skinned glTF (CS2 Phoenix export): nodes/skeleton tree, meshes, materials, animations, bounds.
usage: python cs2_gltf_info.py <file.gltf> [--json out.json]"""
import json, sys, struct, os
import numpy as np
p = sys.argv[1]; g = json.load(open(p)); base = os.path.dirname(p)
bins = {}
def acc(i):
    a = g['accessors'][i]; bv = g['bufferViews'][a['bufferView']]
    b = bv['buffer']
    if b not in bins: bins[b] = open(os.path.join(base, g['buffers'][b]['uri']), 'rb').read()
    comp = {5126: np.float32, 5123: np.uint16, 5121: np.uint8, 5125: np.uint32}[a['componentType']]
    n = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}[a['type']]
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = bv.get('byteStride', 0); itemsize = np.dtype(comp).itemsize * n
    if stride and stride != itemsize:
        raw = np.frombuffer(bins[b], np.uint8, count=stride * a['count'], offset=off).reshape(a['count'], stride)[:, :itemsize]
        arr = raw.copy().view(comp).reshape(a['count'], n)
    else:
        arr = np.frombuffer(bins[b], comp, count=a['count'] * n, offset=off).reshape(a['count'], n)
    if a.get('normalized') and comp != np.float32: arr = arr / np.iinfo(comp).max
    return arr
nodes = g['nodes']
print('scenes', len(g.get('scenes', [])), 'nodes', len(nodes), 'meshes', len(g.get('meshes', [])), 'skins', len(g.get('skins', [])), 'anims', len(g.get('animations', [])))
parent = {}
for i, n in enumerate(nodes):
    for c in n.get('children', []): parent[c] = i
# world transforms
def quat_mat(q):
    x, y, z, w = q
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)], [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)], [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])
def local(n):
    m = np.eye(4)
    if 'matrix' in n: return np.array(n['matrix']).reshape(4, 4).T
    m[:3, :3] = quat_mat(n.get('rotation', [0, 0, 0, 1])) * np.array(n.get('scale', [1, 1, 1]))
    m[:3, 3] = n.get('translation', [0, 0, 0]); return m
W = {}
def world(i):
    if i in W: return W[i]
    m = local(nodes[i]); 
    if i in parent: m = world(parent[i]) @ m
    W[i] = m; return m
out = {'skins': [], 'meshes': [], 'animations': []}
for si, s in enumerate(g.get('skins', [])):
    joints = s['joints']
    print(f'skin {si}: {len(joints)} joints')
    depth = {}
    jl = []
    for j in joints:
        d = 0; k = j
        while k in parent: k = parent[k]; d += 1
        wp = world(j)[:3, 3]
        jl.append(dict(name=nodes[j].get('name'), parent=nodes[parent[j]].get('name') if j in parent else None, world=[round(float(v), 4) for v in wp]))
        print('  ' * min(d, 14) + f"{nodes[j].get('name')}  world={[round(float(v),3) for v in wp]}")
    out['skins'].append(jl)
for mi, m in enumerate(g.get('meshes', [])):
    for pi, pr in enumerate(m['primitives']):
        at = pr['attributes']; pos = acc(at['POSITION'])
        info = dict(mesh=m.get('name'), prim=pi, verts=len(pos), tris=(g['accessors'][pr['indices']]['count'] // 3) if 'indices' in pr else None,
                    attrs=sorted(at.keys()), material=g['materials'][pr['material']].get('name') if 'material' in pr else None,
                    bmin=pos.min(0).round(3).tolist(), bmax=pos.max(0).round(3).tolist())
        if 'WEIGHTS_0' in at:
            w = acc(at['WEIGHTS_0']); nz = (w > 1e-4).sum(1)
            if 'WEIGHTS_1' in at: nz = nz + (acc(at['WEIGHTS_1']) > 1e-4).sum(1)
            info['max_influences'] = int(nz.max()); info['mean_influences'] = round(float(nz.mean()), 2)
        print('mesh', info)
        out['meshes'].append(info)
for n in nodes:
    if 'mesh' in n: print('mesh node', n.get('name'), 'skin', n.get('skin'))
for a in g.get('animations', []):
    print('anim', a.get('name'), len(a['channels']))
    out['animations'].append(a.get('name'))
print('materials', [m.get('name') for m in g.get('materials', [])])
print('images', [im.get('uri') for im in g.get('images', [])])
if '--json' in sys.argv: json.dump(out, open(sys.argv[sys.argv.index('--json') + 1], 'w'), indent=1)
