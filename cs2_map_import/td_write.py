"""Write a GTA VI texture dictionary (.ztd for mods/stream) from images.

Layout learned from the game's own dictionaries (textures.rpf/…/*.#td) and
checked against OpenRAGE's reader (crates/rage-formats/src/texture/td6.rs):

system part (pointers 0x5000_0000 + offset):
  root, 64 bytes: 0, page map pointer, 0, 1, name hashes (pointer, count,
  count), textures (pointer, count, count)
  per texture 80 bytes + a 32-byte block it points to at +0x28:
    +0x08 data size in elements (u32), element bytes (u16), 8 (u16)
    +0x10 0x980   +0x18 data pointer (graphics)   +0x28 the 32-byte block
    +0x30 pointer to 8 zero bytes followed by the name
    +0x38 width, height, slices (u16), shape 1 (2D), DXGI format
    +0x40 5 (u16), mip count, 0x80 when sRGB; 0, 1 (u16); 0, 2 (u32)
  32-byte block: 16 zero bytes, 41 02 ff ff ff ff ff ff (4 KiB GPU tiles), 0
  name hashes: joaat of each name, ascending; textures listed in that order
  page map, 32 bytes: 0, then 01 01 (one page each)
graphics part (pointers 0x6000_0000 + offset): each texture's mip levels in
the Xbox GPU's 4 KiB tiles (gpu_tiles.py), each texture 4 KiB aligned.

The resource version (from the game's archive table): nibbles 0 and 3.
"""
import io
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gpu_tiles  # noqa: E402
import rsc8  # noqa: E402
from rhash import joaat  # noqa: E402

SYS = 0x50000000
GFX = 0x60000000
SYS_FLAGS, GFX_FLAGS = 0x0, 0x3
BC1, BC1_SRGB, BC3, BC3_SRGB = 71, 72, 77, 78


def mip_chain(image, levels=None):
    """An RGB(A) PIL image and its smaller versions down to 1x1 (or `levels`)."""
    from PIL import Image
    out = [image]
    while max(out[-1].size) > 1 and (levels is None or len(out) < levels):
        w, h = out[-1].size
        out.append(out[-1].resize((max(1, w // 2), max(1, h // 2)), Image.Resampling.BOX))
    return out


def encode_bc(image, fmt, size=None):
    """Block data (rows of 4x4 blocks) of an image, BC1 or BC3, by Pillow's
    encoder; padded with its edge pixels to `size` (whole blocks) if given."""
    w, h = image.size
    pw, ph = size or (-(-w // 4) * 4, -(-h // 4) * 4)
    if (pw, ph) != (w, h):  # Pillow's encoder wants whole blocks
        from PIL import Image
        padded = Image.new(image.mode, (pw, ph))
        padded.paste(image, (0, 0))
        for x in range(w, pw):  # repeat the edge so filtering is clean
            padded.paste(image.crop((w - 1, 0, w, h)), (x, 0))
        for y in range(h, ph):
            padded.paste(padded.crop((0, h - 1, pw, h)), (0, y))
        image = padded
    b = io.BytesIO()
    if fmt in (BC1, BC1_SRGB):
        image.convert('RGB').save(b, 'DDS', pixel_format='DXT1')
    else:
        image.convert('RGBA').save(b, 'DDS', pixel_format='DXT5')
    d = b.getvalue()
    head = 128 + (20 if d[84:88] == b'DX10' else 0)
    return d[head:]


class Texture:
    def __init__(self, name, image, fmt=BC1_SRGB, levels=None, tile=4096, chain=None):
        """chain: the levels to use, full size first (else made from `image`)."""
        self.name = name.lower()
        self.fmt = fmt
        self.width, self.height = image.size
        chain = list(chain[:levels] if levels else chain) if chain else mip_chain(image, levels)
        self.mips = len(chain)
        self.layout = gpu_tiles.Layout(self.width, self.height, self.mips, fmt, tile)
        data = bytearray(self.layout.size)
        for lv, im in zip(self.layout.levels, chain):
            self.layout.tile_into(data, lv, encode_bc(im, fmt, (lv.across * 4, lv.down * 4)))
        self.data = bytes(data)


def build(textures):
    """The .ztd bytes of these Texture objects."""
    textures = sorted(textures, key=lambda t: joaat(t.name))
    hashes = [joaat(t.name) for t in textures]
    if len(set(hashes)) != len(hashes):
        raise SystemExit('two textures have the same name hash')
    n = len(textures)
    rec_at = [64 + i * 112 for i in range(n)]
    list_at = 64 + n * 112
    hash_at = list_at + n * 8
    page_at = (hash_at + n * 4 + 15) & ~15
    names_at = page_at + 32
    name_blocks, at = [], names_at
    for t in textures:
        name_blocks.append(at)
        at += (8 + len(t.name) + 1 + 7) & ~7
    sys_ = bytearray((at + 15) & ~15)
    gfx = bytearray()
    data_at = []
    for t in textures:
        gfx += bytes(-len(gfx) % 4096)
        data_at.append(len(gfx))
        gfx += t.data
    struct.pack_into('<QQQQQHHIQHH', sys_, 0, 0, SYS + page_at, 0, 1, SYS + hash_at, n, n, 0,
                     SYS + list_at, n, n)
    for i, t in enumerate(textures):
        r = rec_at[i]
        element = gpu_tiles.FORMATS[t.fmt][0]
        struct.pack_into('<IHH', sys_, r + 0x08, len(t.data) // element, element, 8)
        struct.pack_into('<Q', sys_, r + 0x10, 0x980)
        struct.pack_into('<Q', sys_, r + 0x18, GFX + data_at[i])
        struct.pack_into('<Q', sys_, r + 0x28, SYS + r + 80)
        struct.pack_into('<Q', sys_, r + 0x30, SYS + name_blocks[i])
        struct.pack_into('<HHHBB', sys_, r + 0x38, t.width, t.height, 1, 1, t.fmt)
        srgb = 0x80 if t.fmt in (BC1_SRGB, BC3_SRGB) else 0
        struct.pack_into('<HBBHHII', sys_, r + 0x40, 5, t.mips, srgb, 0, 1, 0, 2)
        sys_[r + 80 + 16:r + 80 + 24] = bytes.fromhex('4102ffffffffffff')
        struct.pack_into('<Q', sys_, list_at + i * 8, SYS + r)
        struct.pack_into('<I', sys_, hash_at + i * 4, hashes[i])
        nb = name_blocks[i] + 8
        sys_[nb:nb + len(t.name)] = t.name.encode()
    sys_[page_at + 8:page_at + 10] = b'\x01\x01'
    return rsc8.resource(bytes(sys_), bytes(gfx), SYS_FLAGS, GFX_FLAGS)


def read_back(data):
    """[(name, width, height, format, mips, level-0 block bytes)] of a .ztd as
    build() writes it, decoded the way the game's own dictionaries are."""
    _, _, sf, gf = struct.unpack_from('<4I', data, 0)
    s = data[16:16 + (sf & rsc8.SYSTEM_SIZE_MASK)]
    g = data[16 + (sf & rsc8.SYSTEM_SIZE_MASK):]
    P = lambda o: struct.unpack_from('<Q', s, o)[0]  # noqa: E731
    n = struct.unpack_from('<H', s, 56)[0]
    out = []
    for i in range(n):
        t = P(P(48) - SYS + i * 8) - SYS
        name = s[P(t + 48) - SYS + 8:].split(b'\0')[0].decode()
        w, h = struct.unpack_from('<HH', s, t + 56)
        fmt, mips = s[t + 63], s[t + 66] & 0x7F
        el, eb = struct.unpack_from('<IH', s, t + 8)
        lay = gpu_tiles.by_size(w, h, mips, fmt, el * eb)
        lv = lay.levels[0]
        base = P(t + 24) - GFX + lv.offset
        out.append((name, w, h, fmt, mips, lay.untile(lv, g[base:base + lv.region])))
    return out
