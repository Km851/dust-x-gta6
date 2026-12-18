"""Give new pictures to existing GTA VI pool textures.

GTA VI models find textures only by keys its pools already list, so each new
texture takes over a stock one of the same size and format whose data sits in
zlib chunks of its own. Its pixels are written in place: every chunk packed
again must fit the file range the old one had.

Slots come from tex_re/hijack/candidates.json (ttpf_scan.py). Pools whose
textures are least likely to be on screen near the map go first.
"""
import json
import os
import zlib

import td_write
import ttpf_patch

# Only pools the game keeps loaded everywhere: textures in region pools (maps, terrain,
# interiors) were not found in game (white), stock livery and prop textures were.
# vehicles/: most of the big (2048) slots; the arena's bikes' own textures stay out (bike_keys.json)
PREFER = ('weapons/weapon_liveries', 'props/', 'vehicles/')  # never the weapons' own, peds, ui, vfx
KEEP_OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tex_re', 'hijack', 'bike_keys.json')


def load_candidates(path, fmt=72):
    rows = [r for r in json.load(open(path)) if r['own'] and r['unique'] and r['fmt'] == fmt]
    rank = {p: i for i, p in enumerate(PREFER)}
    rows = [r for r in rows if any(r['pool'].startswith(p) for p in PREFER)]
    if os.path.exists(KEEP_OUT):
        out = {int(k, 16) for k in json.load(open(KEEP_OUT))}
        rows = [r for r in rows if r['key'] not in out]
    rows.sort(key=lambda r: (rank[next(p for p in PREFER if r['pool'].startswith(p))], -r['room'] / max(1, r['unpacked'])))
    return rows


class Slots:
    def __init__(self, root, cand_path, pairs_path=None):
        self.root = root
        self.rows = load_candidates(cand_path)
        self.pairs = {int(k, 16): v for k, v in json.load(open(pairs_path)).items()} if pairs_path else {}
        self.used = set()
        self.pools = {}
        self._packed = {}

    def pool(self, rel):
        if rel not in self.pools:
            self.pools[rel] = ttpf_patch.Pool(os.path.join(self.root, rel))
        return self.pools[rel]

    def fits(self, row, data):
        p = self.pool(row['pool'])
        d, lay = p.layout(row['key'])
        for c in p.chunks_for(d['base'], lay.size):
            at = c['addr'] - d['base']
            k = (id(data), at, c['size'])
            if k not in self._packed:
                self._packed[k] = len(zlib.compress(data[at:at + c['size']], 9))
            if self._packed[k] > c['end'] - c['off']:
                return False
        return True

    def take(self, name, images, size, tries=60, tight=False, pools=None):
        """A free slot of this size whose chunks take the first picture of `images`
        (best first) that fits any, the tightest fitting slot first (the roomy ones stay
        for pictures that need them): -> (row, texture data, picture number)."""
        rows = [r for r in self.rows if r['size'] == size and r['key'] not in self.used
                and (pools is None or r['pool'].startswith(pools))]
        if not rows:
            return None, None, None
        kinds = {(r['mips'], r['mode'] >> 1 & 0xF != 0) for r in rows}

        def kind(r):
            return r['mips'], r['mode'] >> 1 & 0xF != 0

        for n, image in enumerate(images):
            enc = {}
            for k in kinds:
                chain = image if isinstance(image, list) else None  # a list: the picture's own levels
                data = td_write.Texture(name, chain[0] if chain else image, fmt=rows[0]['fmt'], levels=k[0],
                                        tile=4096 if k[1] else 65536, chain=chain).data
                ratio = sum(len(zlib.compress(data[i:i + 65536], 6)) for i in range(0, len(data), 65536)) / len(data)
                enc[k] = (data, ratio)
            cand = [r for r in rows if r['alloc'] == len(enc[kind(r)][0])
                    and r['room'] / max(1, r['unpacked']) >= enc[kind(r)][1] - 0.1]
            # tightest slot that should fit first; slots a little short (per chunk they may still fit) last
            if tight:  # pictures that pack predictably (atlases): leave the roomy slots for others
                cand.sort(key=lambda r: (r['room'] / max(1, r['unpacked']) < enc[kind(r)][1],
                                         abs(r['room'] / max(1, r['unpacked']) - enc[kind(r)][1])))
            else:
                cand.sort(key=lambda r: -r['room'] / max(1, r['unpacked']))
            for row in cand[:tries]:
                data = enc[kind(row)][0]
                if self.fits(row, data):
                    self.used.add(row['key'])
                    self._packed.clear()
                    return row, data, n
            self._packed.clear()
        return None, None, None


def doubled(image, top):
    """Level lists for a picture in a slot `top` wide (bigger than it): the top level(s) are
    the picture enlarged (the big top levels of such slots have room to spare), the picture's
    own detail stays; versions with fewer colours below the top for slots with less room."""
    from PIL import Image
    own = td_write.mip_chain(image)
    out = []
    for up, colours in ((Image.LANCZOS, 0), (Image.NEAREST, 0), (Image.NEAREST, 256), (Image.NEAREST, 96), (Image.NEAREST, 48)):
        tops, s = [], top
        while s > image.size[0]:
            tops.append(image.resize((s, s), up))
            s //= 2
        rest = [im if not colours or im.size[0] < 8 else im.quantize(colours, dither=Image.Dither.NONE).convert('RGB')
                for im in own]
        out.append(tops + rest)
    return out


def softer(image):
    """The picture, then versions that pack smaller: fewer colours, then half
    and a quarter of the detail (each pixel doubled), for slots with less room."""
    from PIL import Image
    s = image.size[0]
    out = [image, image.quantize(256, dither=Image.Dither.NONE).convert('RGB')]
    for f in (2, 4):
        small = image.resize((s // f, s // f), Image.LANCZOS).resize((s, s), Image.NEAREST)
        out.append(small.quantize(128, dither=Image.Dither.NONE).convert('RGB'))
        out.append(small.quantize(48, dither=Image.Dither.NONE).convert('RGB'))
    return out


def apply(root, chosen, backup_dir):
    """chosen: [(row, data)]. Patches each pool once; backups in backup_dir."""
    os.makedirs(backup_dir, exist_ok=True)
    by_pool = {}
    for row, data in chosen:
        by_pool.setdefault(row['pool'], {})[row['key']] = data
    done = []
    for rel, repl in by_pool.items():
        bp = os.path.join(backup_dir, rel.replace('/', '__') + '.json')
        n = ttpf_patch.patch(os.path.join(root, rel), repl, bp)
        done.append((rel, len(repl), n))
    return done


def restore_all(backup_dir):
    n = 0
    if not os.path.isdir(backup_dir):
        return 0
    for f in sorted(os.listdir(backup_dir)):
        if f.endswith('.json'):
            ttpf_patch.restore(os.path.join(backup_dir, f))
            n += 1
    return n
