"""The Xbox Series GPU's texture tiling as GTA VI stores textures (dictionaries
and pools): mip levels in tiles of 4 KiB or 64 KiB, the small levels sharing
one tile. A Python port of OpenRAGE's crates/rage-formats/src/ttpf/layout.rs,
with the inverse (`tile`) added for writing.
"""
import numpy as np

PATTERNS_4K = [
    [1, 2, 3, 4, -1, -2, -3, -4, -5, 5, -6, 6],
    [0, 1, 2, 3, -1, -2, -3, 4, -4, 5, -5, 6],
    [0, 0, 1, 2, -1, -2, -3, 3, -4, 4, -5, 5],
    [0, 0, 0, 1, -1, -2, 2, 3, -3, 4, -4, 5],
    [0, 0, 0, 0, -1, -2, 1, 2, -3, 3, -4, 4],
]
PATTERNS_64K = [
    [1, 2, 3, -2, -1, -3, 4, -4, -5, 5, -6, 6, -7, 7, -8, 8],
    [0, 1, 2, 3, -1, -2, -3, 4, -4, 5, -5, 6, -6, 7, -7, 8],
    [0, 0, 1, 2, -1, -2, 3, -3, -4, 4, -5, 5, -6, 6, -7, 7],
    [0, 0, 0, 1, -1, 2, 3, -2, -3, 4, -4, 5, -5, 6, -6, 7],
    [0, 0, 0, 0, 1, -1, 2, -2, -3, 3, -4, 4, -5, 5, -6, 6],
]
TAIL_GRID = [(16, 16), (16, 8), (8, 8), (8, 4), (4, 4)]

# DXGI formats: (bytes per element, block side)
FORMATS = {
    28: (4, 1), 29: (4, 1), 87: (4, 1), 91: (4, 1),  # RGBA8 / BGRA8 (+ sRGB)
    65: (1, 1),  # A8
    71: (8, 4), 72: (8, 4),  # BC1
    74: (16, 4), 75: (16, 4), 77: (16, 4), 78: (16, 4),  # BC2, BC3
    80: (8, 4), 83: (16, 4),  # BC4, BC5
    98: (16, 4), 99: (16, 4),  # BC7
}


class Level:
    def __init__(self, across, down, stored_across, region, tile_x=0, tile_y=0):
        self.across, self.down, self.stored_across = across, down, stored_across
        self.region, self.tile_x, self.tile_y, self.offset = region, tile_x, tile_y, 0


class Layout:
    """Where each mip level of a 2D texture lies in its allocation."""

    def __init__(self, width, height, mips, fmt, tile):
        element, block = FORMATS[fmt]
        log = element.bit_length() - 1
        half_bits, max_tail = (6, 8) if tile == 4096 else (8, 12)
        self.element, self.tile, self.log = element, tile, log
        self.tile_across = 1 << (half_bits - log // 2)
        self.tile_down = 1 << (half_bits - (log + 1) // 2)
        across, down = -(-width // block), -(-height // block)
        size_of = lambda i: (max(1, -(-across // (1 << i))), max(1, -(-down // (1 << i))))  # noqa: E731
        levels, tail = [], mips
        for i in range(mips):
            w, h = size_of(i)
            if mips > 1 and w <= self.tile_across // 2 and h <= self.tile_down and mips - i <= max_tail:
                tail = i
                break
            sa = -(-w // self.tile_across) * self.tile_across
            sd = -(-h // self.tile_down) * self.tile_down
            levels.append(Level(w, h, sa, sa * sd * element))
        offset = tile if tail < mips else 0
        for lv in reversed(levels):  # stored smallest first
            lv.offset = offset
            offset += lv.region
        self.size = offset
        gx, gy = TAIL_GRID[log]
        for i in range(tail, mips):
            entry = max_tail - 1 - (i - tail)
            place = (16 << entry) if entry > 6 else (entry << 8)
            x = y = 0
            for bit in range(6):
                x |= ((place >> (9 + 2 * bit)) & 1) << bit
                y |= ((place >> (8 + 2 * bit)) & 1) << bit
            w, h = size_of(i)
            lv = Level(w, h, self.tile_across, tile, x * gx, y * gy)
            lv.offset = 0
            levels.append(lv)
        self.levels, self.tail = levels, tail

    def _parts(self, values, from_x):
        pattern = (PATTERNS_4K if self.tile == 4096 else PATTERNS_64K)[self.log]
        v = np.asarray(values, dtype=np.int64)
        out = np.zeros_like(v)
        for bit, s in enumerate(pattern):
            if from_x and s > 0:
                out |= ((v >> (s - 1)) & 1) << bit
            elif not from_x and s < 0:
                out |= ((v >> (-s - 1)) & 1) << bit
        return out

    def _addresses(self, lv):
        """Byte offset in the level's region of each element (down x across)."""
        xs = np.arange(lv.across)
        ys = np.arange(lv.down)
        xp = self._parts(xs + lv.tile_x, True)
        yp = self._parts(ys + lv.tile_y, False)
        tiles_across = lv.stored_across // self.tile_across
        row = (ys // self.tile_down) * tiles_across
        tile_index = row[:, None] + (xs // self.tile_across)[None, :]
        return tile_index * self.tile | xp[None, :] | yp[:, None]

    def untile(self, lv, stored):
        addr = self._addresses(lv)
        src = np.frombuffer(stored, dtype=np.uint8)
        idx = addr[..., None] + np.arange(self.element)
        return src[idx].reshape(lv.down, lv.across * self.element).tobytes()

    def tile_into(self, out, lv, rows):
        """Puts a level's elements (rows, down x across x element bytes) into
        `out` (a bytearray of the whole allocation) at its place."""
        addr = self._addresses(lv) + lv.offset
        src = np.frombuffer(rows, dtype=np.uint8).reshape(lv.down, lv.across, self.element)
        buf = np.frombuffer(out, dtype=np.uint8)
        idx = addr[..., None] + np.arange(self.element)
        buf[idx] = src


def by_size(width, height, mips, fmt, size):
    for tile in (4096, 65536):
        lay = Layout(width, height, mips, fmt, tile)
        if lay.size == size:
            return lay
    return None
