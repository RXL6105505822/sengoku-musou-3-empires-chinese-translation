#!/usr/bin/env python3
import struct, sys, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
p = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\LINKDATA_PS3.BNS"
f = open(p, "rb")
ents = []
for i in range(2002):
    f.seek(0x10 + i * 8)
    sec, size = struct.unpack(">II", f.read(8))
    ents.append((sec * 2048, size))

def get(i):
    o, s = ents[i]
    f.seek(o)
    return o, s, f.read(s)

for i in [11, 0, 1, 4, 6, 7]:
    o, s, d = get(i)
    print(f"=== entry {i} off={o:#x} size={s:#x} ===")
    print("first 32 u32:", [hex(x) for x in struct.unpack_from(">32I", d, 0)])
    print("u16 first 32:", [hex(x) for x in struct.unpack_from(">32H", d, 0)])
    if i == 11:
        arr = struct.unpack_from(">4096I", d, 0x100)
        print("u32[0x100:] min/max", hex(min(arr)), hex(max(arr)), "uniq", len(set(arr)))
        print("first 20", [hex(x) for x in arr[:20]])
        print("last 10", [hex(x) for x in arr[-10:]])
        arr16 = struct.unpack_from(">8192H", d, 0x100)
        print("u16[0x100:] min/max", hex(min(arr16)), hex(max(arr16)), "uniq", len(set(arr16)), "first20", [hex(x) for x in arr16[:20]])
        print("header first 0x100:", d[:0x100].hex())
        c = collections.Counter(arr)
        print("top u32 values", c.most_common(10))
f.close()
