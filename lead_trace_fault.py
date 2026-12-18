import os, struct

VODKA = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka"
dll = open(os.path.join(VODKA, "vise_core.dll"), "rb").read()

# Parse PE sections so we can resolve RIP-relative string refs in the function containing RVA 0x16F36
e_lfanew = struct.unpack_from("<I", dll, 0x3C)[0]
num_sec = struct.unpack_from("<H", dll, e_lfanew + 6)[0]
opt_sz = struct.unpack_from("<H", dll, e_lfanew + 20)[0]
sec_off = e_lfanew + 24 + opt_sz
secs = []
for i in range(num_sec):
    o = sec_off + i * 40
    name = dll[o : o + 8].rstrip(b"\0").decode("latin1")
    vsz, vaddr, rsz, rptr = struct.unpack_from("<4I", dll, o + 8)
    secs.append((name, vaddr, max(vsz, rsz), rptr))

def rva_to_off(rva):
    for name, vaddr, sz, rptr in secs:
        if vaddr <= rva < vaddr + sz:
            return rptr + (rva - vaddr)
    return None

# Scan RIP-relative LEA instructions (48 8d xx / 4c 8d xx) around RVA 0x16D00..0x17200 to find referenced strings!
start_rva, end_rva = 0x16C00, 0x17300
off0 = rva_to_off(start_rva)
buf = dll[off0 : off0 + (end_rva - start_rva)]
print(f"=== Strings referenced near vise_core.dll+0x16F36 ===")
seen = set()
for i in range(len(buf) - 7):
    if buf[i] in (0x48, 0x4C) and buf[i + 1] == 0x8D and (buf[i + 2] & 0xC7) == 0x05:
        disp = struct.unpack_from("<i", buf, i + 3)[0]
        target_rva = start_rva + i + 7 + disp
        toff = rva_to_off(target_rva)
        if toff is not None and target_rva not in seen:
            seen.add(target_rva)
            s = dll[toff : toff + 100].split(b"\0")[0]
            if len(s) >= 4 and all(32 <= b < 127 or b in (9, 10, 13) for b in s):
                print(f"  @ RVA 0x{start_rva+i:X} -> 0x{target_rva:X}: {s.decode('latin1')!r}")

# Also inspect play.log around timestamps 10:17..10:19 (non-streamline lines!)
print("\n=== play.log non-streamline lines (last 40) ===")
plog = open(os.path.join(VODKA, "play.log"), errors="ignore").read().splitlines()
non_sl = [l for l in plog if "dlfgPresent" not in l and "larp_gpu::streamline" not in l and "Streamline:" not in l]
print(f"Total lines={len(plog)}, non-streamline={len(non_sl)}")
for l in non_sl[-40:]:
    print(" ", l[:160])
