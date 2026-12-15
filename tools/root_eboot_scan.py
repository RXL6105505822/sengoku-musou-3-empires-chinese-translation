#!/usr/bin/env python3
"""Scan decrypted EBOOT.elf for font charset / glyph rect tables (read-only)."""
import struct, sys, re, math
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
P = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\EBOOT.elf"
d = open(P, "rb").read()
print("size", len(d), "magic", d[:16].hex())
# ELF64 BE
e_phoff = struct.unpack_from(">Q", d, 0x20)[0]
e_shoff = struct.unpack_from(">Q", d, 0x28)[0]
e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx = struct.unpack_from(">HHHHH", d, 0x36)
print("phoff", hex(e_phoff), "phnum", e_phnum, "shoff", hex(e_shoff), "shnum", e_shnum)
# segments
for i in range(e_phnum):
    o = e_phoff + i * e_phentsize
    p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = struct.unpack_from(">IIQQQQQQ", d, o)
    if p_type == 1:
        print(f"  LOAD off={p_offset:#x} vaddr={p_vaddr:#x} filesz={p_filesz:#x} memsz={p_memsz:#x} flags={p_flags}")
# sections
shstr = b""
if e_shnum:
    o = e_shoff + e_shstrndx * e_shentsize
    _, _, _, _, sh_off, sh_size = struct.unpack_from(">IIQQQQ", d, o)
    shstr = d[sh_off:sh_off + sh_size]
    for i in range(e_shnum):
        o = e_shoff + i * e_shentsize
        name_off, sh_type, flags, addr, off, size = struct.unpack_from(">IIQQQQ", d, o)
        name = shstr[name_off:].split(b"\0", 1)[0].decode("latin1", "replace")
        if size and name:
            print(f"  SEC {name:16s} off={off:#x} addr={addr:#x} size={size:#x}")

# --- UTF-8 charset table scan ---
def u32be(off):
    return struct.unpack_from(">I", d, off)[0]

def is_utf8_be_u32(v):
    # value stores UTF-8 bytes left-aligned in 32 bits (00 xx xx xx), or ASCII (00 00 00 xx)
    raw = v.to_bytes(4, "big")
    # strip leading zeros only
    raw2 = raw.lstrip(b"\x00")
    if not raw2 or len(raw2) > 4:
        return None
    try:
        s = raw2.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if len(s) != 1:
        return None
    return s

print("\n=== scanning UTF-8 charset tables (4B BE left-aligned) ===")
hits = []
i = 0
n = len(d)
while i + 4 * 100 <= n:
    # quick check first 8 values
    ok = 0
    for k in range(8):
        v = u32be(i + k * 4)
        if is_utf8_be_u32(v) is not None:
            ok += 1
    if ok >= 7:
        # extend
        j = i
        chars = []
        while j + 4 <= n:
            s = is_utf8_be_u32(u32be(j))
            if s is None:
                break
            chars.append(s)
            j += 4
        if len(chars) >= 100:
            text = "".join(chars)
            jp = sum(1 for c in chars if 0x3040 <= ord(c) <= 0x30ff or 0x4e00 <= ord(c) <= 0x9fff)
            if jp >= 20:
                hits.append((i, len(chars), jp, text))
                print(f"  table @ {i:#x}: {len(chars)} entries, jp={jp}, first={text[:40]!r}, last={text[-20:]!r}")
                i = j
                continue
    i += 4
print("charset tables found:", len(hits))

# --- Rect table scan (16B floats) ---
print("\n=== scanning glyph rect tables (16B BE floats u,v,w,h) ===")
def valid_rect(off):
    u, v, w, h = struct.unpack_from(">4f", d, off)
    if not all(math.isfinite(x) for x in (u, v, w, h)):
        return None
    if not (0 <= u <= 2048 and 0 <= v <= 2048 and 1 <= w <= 40 and 8 <= h <= 40):
        return None
    # glyph rects: h integer 16/32, v multiples of ~row pitch, u multiples of ~cell
    if abs(h - round(h)) > 0.01:
        return None
    return (u, v, w, h)

# find runs of >=80 valid rects; allow occasional invalid? strict contiguous
found = 0
i = 0
while i + 16 * 80 <= n:
    r = valid_rect(i)
    if r and abs(r[3] - 32.0) < 0.01:
        j = i
        rects = []
        while j + 16 <= n:
            rr = valid_rect(j)
            if rr is None:
                break
            rects.append(rr)
            j += 16
        if len(rects) >= 80:
            # check v multiples 33 and u pattern
            nm = sum(1 for u, v, w, h in rects if abs(v / 33 - round(v / 33)) < 0.02)
            print(f"  rect run @ {i:#x}: {len(rects)} rects, v%33~ {nm}, first={rects[:3]}, last={rects[-2:]}")
            found += 1
            i = j
            continue
    i += 4
print("rect runs found:", found)
