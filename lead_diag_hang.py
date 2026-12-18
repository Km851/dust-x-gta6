import os, struct

VODKA = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka"

# 1. Inspect play.log around the transition from normal -> dlfgPresent spam
plog = open(os.path.join(VODKA, "play.log"), errors="ignore").read().splitlines()
first_dlfg = next((i for i, l in enumerate(plog) if "dlfgPresent" in l), None)
print(f"play.log total={len(plog)}, first dlfgPresent at line {first_dlfg}")
if first_dlfg is not None:
    print("=== play.log 25 lines BEFORE first dlfgPresent ===")
    for l in plog[max(0, first_dlfg - 25) : first_dlfg + 5]:
        print(" ", l[:160])

# 2. Check PE section & nearby strings for vise_core.dll + 0x16F36
dll = open(os.path.join(VODKA, "vise_core.dll"), "rb").read()
e_lfanew = struct.unpack_from("<I", dll, 0x3C)[0]
num_sec = struct.unpack_from("<H", dll, e_lfanew + 6)[0]
opt_sz = struct.unpack_from("<H", dll, e_lfanew + 20)[0]
sec_off = e_lfanew + 24 + opt_sz
rva = 0x16F36
file_off = None
for i in range(num_sec):
    o = sec_off + i * 40
    name = dll[o : o + 8].rstrip(b"\0").decode("latin1")
    vsz, vaddr, rsz, rptr = struct.unpack_from("<4I", dll, o + 8)
    if vaddr <= rva < vaddr + max(vsz, rsz):
        file_off = rptr + (rva - vaddr)
        print(f"\nvise_core.dll RVA 0x{rva:X} is in section {name} @ file offset 0x{file_off:X}")
        chunk = dll[max(0, file_off - 32) : file_off + 32]
        print("  bytes[-32..+32]:", chunk[:32].hex(), "|", chunk[32:].hex())

# 3. Check what cs2_dust2_custom.zdr & am_electronics.ztyp sizes vs earlier working build
print("\n=== CHECK am_electronics.ztyp size vs donor ===")
donor_t = open(r"C:\Users\USER\Downloads\GTA6_Ports\cs2_x_gta6\cs2_map_import\donor\am_electronics.#typ", "rb").read()
live_t = open(os.path.join(VODKA, r"mods\stream\am_electronics.ztyp"), "rb").read()
print(f"  donor #typ raw: {len(donor_t):,} B | live .ztyp: {len(live_t):,} B (sys_flags=0x{struct.unpack_from('<I', live_t, 8)[0]:08X})")
