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

# entry 0
off, size, d = get(0)
print("entry0", hex(off), size, "u16be first 40:", [hex(x) for x in struct.unpack_from(">40H", d, 0)])
print("entry0 as utf16be:", d[:200].decode("utf-16-be", "replace"))
print("entry0 as utf8:", d[:200].decode("utf-8", "replace"))
# zero-separated utf16 strings?
parts = d.split(b"\x00\x00")
print("entry0 zero-double split count", len(parts), [len(x) for x in parts[:10]])
for x in parts[:12]:
    if len(x) >= 2 and len(x) % 2 == 0:
        print("  ", x[:80].decode("utf-16-be", "replace")[:50], "|", x[:80].hex())
# entry 5 header
off, size, d = get(5)
print("\nentry5", hex(off), size, "first 64 u32:", [hex(x) for x in struct.unpack_from(">64I", d, 0)])
print("d[0:128]:", d[:128].hex())
# try parse as counts+offsets: count at 0? 0x0f
for hdr in (4, 8):
    cnt = struct.unpack_from(">I", d, hdr - 4)[0]
    print("entry5 hdr", hdr, "cnt", cnt, "next", [hex(x) for x in struct.unpack_from(">8I", d, hdr)])
# find cp932 runs
import re
runs = []
for m in re.finditer(rb"[\x20-\x7e\x81-\x9f\xa1-\xdf\xe0-\xef\r\n]{8,}", d):
    raw = m.group(0)
    try:
        s = raw.decode("cp932")
    except UnicodeDecodeError:
        continue
    if sum(1 for c in s if 0x3040 <= ord(c) <= 0x30FF or 0x4E00 <= ord(c) <= 0x9FFF) >= 4:
        runs.append((m.start(), s))
print("entry5 jp runs", len(runs))
for pos, s in runs[:15]:
    print(f"  @{pos:#x}: {s[:100]!r}")

# entry 3,4,6,7 decode hints
for i in [3, 4, 6, 7]:
    off, size, d = get(i)
    print(f"\nentry{i} off={off:#x} size={size:#x} head={d[:48].hex()}")
    print("  sjis:", d[:100].decode("cp932", "replace")[:60])
    print("  utf16be:", d[:100].decode("utf-16-be", "replace")[:60])
f.close()
