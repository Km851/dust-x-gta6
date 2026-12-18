"""CS2 world materials as texture groups: one picture (base colour texture
times its tint, or a plain tint) per group."""
import os

import numpy as np
from PIL import Image

import glb


def groups(gltf_path):
    """{material index: group key}, {group key: info}. A key is
    (image file or '', rounded tint)."""
    js, _ = glb.load(gltf_path)
    folder = os.path.dirname(gltf_path)
    by_mat, info = {}, {}
    for mi, m in enumerate(js.get('materials', [])):
        pb = m.get('pbrMetallicRoughness', {})
        tint = tuple(round(float(c), 2) for c in pb.get('baseColorFactor', [1, 1, 1, 1])[:3])
        bc = pb.get('baseColorTexture', {}).get('index')
        img = ''
        if bc is not None:
            img = js['images'][js['textures'][bc]['source']].get('uri', '')
        key = (img, tint)
        by_mat[mi] = key
        if key not in info:
            info[key] = dict(image=os.path.join(folder, img) if img else '', tint=tint,
                             materials=[], alpha=m.get('alphaMode', 'OPAQUE'))
        info[key]['materials'].append(m.get('name', ''))
    return by_mat, info


def picture(entry, size):
    """The group's picture, size x size RGB (UVs are fractions, so any aspect fits)."""
    tint = np.array(entry['tint'], dtype=np.float32)
    if not entry['image']:
        c = tuple(int(round(v * 255)) for v in tint)
        return Image.new('RGB', (size, size), c)
    im = Image.open(entry['image']).convert('RGB')
    if im.size != (size, size):
        im = im.resize((size, size), Image.LANCZOS)
    if not np.allclose(tint, 1.0):
        # glTF base colour factor is linear: apply it in linear light
        a = np.asarray(im, dtype=np.float32) / 255.0
        lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4) * tint
        srgb = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(np.clip(lin, 0, 1), 1 / 2.4) - 0.055)
        im = Image.fromarray(np.clip(srgb * 255 + 0.5, 0, 255).astype(np.uint8))
    return im


def native_size(entry):
    if not entry['image']:
        return 0
    w, h = Image.open(entry['image']).size
    return max(w, h)
