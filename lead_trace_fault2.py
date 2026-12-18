import os, struct

VODKA = r"C:\Users\USER\Downloads\GTA6_Ports\10_Vodka"

# 1. Read play.log properly (UTF-16LE!) and inspect around first dlfgPresent!
raw = open(os.path.join(VODKA, "play.log"), "rb").read()
txt = raw.decode("utf-16-le", errors="ignore") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") or b"\x00" in raw[:64] else raw.decode("utf-8", errors="ignore")
lines = txt.splitlines()
print(f"play.log decoded lines: {len(lines)}")
first_dlfg = next((i for i, l in enumerate(lines) if "dlfgPresent" in l), None)
print(f"first dlfgPresent at line: {first_dlfg}")
if first_dlfg is not None:
    print("=== 45 lines BEFORE first dlfgPresent ===")
    for l in lines[max(0, first_dlfg - 45) : first_dlfg + 3]:
        print(" ", l[:180])

# Also show any non-dlfg lines AFTER first_dlfg!
if first_dlfg is not None:
    after = [l for l in lines[first_dlfg:] if "dlfgPresent" not in l and "sync present" not in l and "larp_gpu::streamline" not in l and l.strip()]
    print(f"\n=== Non-streamline lines AFTER first dlfgPresent ({len(after)}) ===")
    for l in after[:30]:
        print(" ", l[:180])

# 2. Check exports / function prologue around vise_core.dll + 0x16F36
dll = open(os.path.join(VODKA, "vise_core.dll"), "rb").read()
# Search for string "plugin tick faulted" or nearby function in vise_core.dll, and check callers of 0x16E..0x16F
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

# Scan backwards from 0x16F36 to find function start (CC CC or 48 89 5c 24 / 40 53 / 48 83 ec)
fo = rva_to_off(0x16F36)
print("\n=== Bytes 0x16E80..0x16F60 ===")
b0 = rva_to_off(0x16E80)
print(dll[b0 : fo].hex())
print("FAULT @ 0x16F36:", dll[fo : fo + 32].hex())

# Check who calls near 0x16E80..0x16F20 (E8 rel32)
text_vaddr, text_sz, text_ptr = [(v, s, p) for n, v, s, p in secs if n == ".text"][0]
text = dll[text_ptr : text_ptr + text_sz]
callers = []
for i in range(len(text) - 5):
    if text[i] == 0xE8:
        rel = struct.unpack_from("<i", text, i + 1)[0]
        tgt = text_vaddr + i + 5 + rel
        if 0x16E00 <= tgt <= 0x16F36:
            callers.append((hex(text_vaddr + i), hex(tgt)))
print("Callers into 0x16E00..0x16F36:", callers[:20])
