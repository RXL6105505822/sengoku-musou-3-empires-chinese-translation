#!/usr/bin/env python3
import struct, sys
from PIL import Image
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
EBOOT = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\EBOOT.elf"
d = open(EBOOT, "rb").read()
# Corrected per font-analyst: 0x7F776C..6F is 4-byte padding; table is
# 0x7F7770..0x7F949C, 3734 u16BE cp932 entries; slot == table index.
OFF = 0x7F7770
N = 3734
codes = list(struct.unpack_from(f">{N}H", d, OFF))
print("first 8 codes", [hex(x) for x in codes[:8]], "last 8", [hex(x) for x in codes[-8:]])
chars = []
for c in codes:
    try:
        chars.append(struct.pack(">H", c).decode("cp932"))
    except Exception:
        chars.append("?")
print("first chars repr", repr("".join(chars[:12])))
print("last chars", repr("".join(chars[-12:])))
print("end offset", hex(OFF + 2 * N), "bytes there", d[OFF + 2 * N:OFF + 2 * N + 16].hex())
# check where 0x20.. sequence starts
import re
pos = d.find(bytes.fromhex("0020002100220023"), OFF + 2 * N - 16)
print("ascii-seq pos", hex(pos), "delta from table end", pos - (OFF + 2 * N))
if pos > 0:
    vals = struct.unpack_from(">200H", d, pos)
    print("ascii-seq first 100:", [hex(v) for v in vals[:100]])

# locate glyphs and crop
pages = {}
for pg in range(4):
    im = Image.open(rf"<SM3E_ROOT>\work\font\atlas\page{pg}_alpha.png").convert("L")
    pages[pg] = im
for ch in ["阿", "哀", "愛", "駈", "駒", "黙", "目", "凛", "凜"]:
    if ch not in chars:
        print(ch, "not in table")
        continue
    idx = chars.index(ch)
    page = idx // 1024
    cell = idx % 1024
    col = cell % 32
    row = cell // 32
    im = pages[page]
    crop = im.crop((col * 32, row * 32, col * 32 + 32, row * 32 + 32))
    out = rf"<SM3E_ROOT>\work\font\atlas\verify_{ord(ch):04x}.png"
    crop.save(out)
    print(f"{ch} idx={idx} page={page} row={row} col={col} -> {out}")
