#!/usr/bin/env python3
import struct, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
p = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\LINKDATA_PS3.BNS"
f = open(p, "rb")
ents = []
for i in range(2002):
    f.seek(0x10 + i * 8)
    sec, size = struct.unpack(">II", f.read(8))
    ents.append((sec * 2048, size))

def get(i):
    off, size = ents[i]
    f.seek(off)
    return off, size, f.read(size)

# entry 8
off, size, d = get(8)
print("entry8 count", struct.unpack_from(">I", d, 0)[0])
count = struct.unpack_from(">I", d, 0x23C)[0]
print("sub0 count", count)
rows = [struct.unpack_from(">II", d, 0x23C + 4 + i * 8) for i in range(min(count, 8))]
print("rows", [(hex(o), hex(l)) for o, l in rows])
for i, (o, ln) in enumerate(rows[:4]):
    pos = 0x23C + o
    raw = d[pos:pos + min(ln, 200)]
    print(f" sub0 row{i} pos={pos:#x} len={ln}: hex={raw[:32].hex()}")
    print("   sjis:", raw.decode("cp932", "replace")[:80])
    print("   utf16be:", raw.decode("utf-16-be", "replace")[:80])
    print("   utf8:", raw.decode("utf-8", "replace")[:80])

# entry 10
off, size, d = get(10)
print("\nentry10", hex(off), size, d[:40].hex())
count = struct.unpack_from(">I", d, 0)[0]
print("count", count)
rows = [struct.unpack_from(">II", d, 4 + i * 8) for i in range(min(count, 8))]
print("rows", [(hex(o), hex(l)) for o, l in rows])
for i, (o, ln) in enumerate(rows[:4]):
    raw = d[o:o + min(ln, 200)]
    print(f" row{i} pos={o:#x} len={ln}: hex={raw[:32].hex()}")
    print("   sjis:", raw.decode("cp932", "replace")[:80])
    print("   utf16be:", raw.decode("utf-16-be", "replace")[:80])
    print("   utf8:", raw.decode("utf-8", "replace")[:80])
f.close()
