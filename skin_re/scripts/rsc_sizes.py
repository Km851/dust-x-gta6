"""Find (sys_size, gfx_size) for extracted GTA VI resources by scanning the
decrypted RPF9 table of their nested archive for flag pairs that sum to the file size.
usage: python rsc_sizes.py <outer archive> <nested offset> <file size> [...]"""
import sys, struct
sys.path.insert(0, r'C:/Users/USER/Downloads/GTA6_Ports/cs2_x_gta6/tex_re')
import rpf9_flags as rf
path, base = sys.argv[1], int(sys.argv[2], 0)
sizes = [int(x) for x in sys.argv[3:]]
c = rf.Cipher(open(rf.GAME + 'game_scarlett_master.exe', 'rb').read())
h = rf.read_header(c, path, base)
for o in range(0, len(h) - 8, 4):
    a, b = struct.unpack_from('<II', h, o)
    s, g = a & 0x7FFFFFF0, b & 0xFFFFFFF0
    if s and g and s + g in sizes:
        print(f'{s+g}: sys {s} gfx {g} flags {a:#x} {b:#x} at {o:#x}')
