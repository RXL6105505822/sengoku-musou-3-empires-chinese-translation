#!/usr/bin/env python3
"""Inspect UI strings in decrypted EBOOT.elf (cp932)."""
import re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
p = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\EBOOT.elf"
d = open(p, "rb").read()
for off in [0x606669, 0x60b570, 0x5fc4b1, 0x5fa434, 0x6054e8, 0x611024]:
    print("=" * 20, hex(off), "=" * 20)
    seg = d[off - 0x100:off + 0x300]
    # print cp932 runs >= 2 chars in region
    runs = []
    i = 0
    while i < len(seg):
        j = i
        while j < len(seg):
            b = seg[j]
            if b == 0:
                break
            if 0x20 <= b < 0x7F or 0x81 <= b <= 0x9F or 0xA1 <= b <= 0xDF or 0xE0 <= b <= 0xEF:
                if 0x81 <= b <= 0x9F or 0xE0 <= b <= 0xEF:
                    if j + 1 < len(seg) and 0x40 <= seg[j + 1] <= 0xFC and seg[j + 1] != 0x7F:
                        j += 2
                        continue
                    else:
                        break
                j += 1
            else:
                break
        if j - i >= 4:
            raw = seg[i:j]
            try:
                s = raw.decode("cp932")
                if any(0x3040 <= ord(c) <= 0x30FF or 0x4E00 <= ord(c) <= 0x9FFF for c in s):
                    runs.append((off - 0x100 + i, s))
            except UnicodeDecodeError:
                pass
        i = j + 1 if j == i else j
    for a, s in runs[:25]:
        print(f"  {a:#x}: {s!r}")

# Extract all cp932 NUL-terminated strings in EBOOT with Japanese; stats
runs = []
i = 0
n = len(d)
while i < n:
    # find run start
    j = i
    while j < n:
        b = d[j]
        if 0x20 <= b < 0x7F or 0x81 <= b <= 0x9F or 0xA1 <= b <= 0xDF or 0xE0 <= b <= 0xEF:
            if 0x81 <= b <= 0x9F or 0xE0 <= b <= 0xEF:
                if j + 1 < n and 0x40 <= d[j + 1] <= 0xFC and d[j + 1] != 0x7F:
                    j += 2
                    continue
                break
            j += 1
        else:
            break
    if j - i >= 6:
        raw = d[i:j]
        try:
            s = raw.decode("cp932")
            if any(0x3040 <= ord(c) <= 0x30FF or 0x4E00 <= ord(c) <= 0x9FFF for c in s):
                runs.append((i, s))
        except UnicodeDecodeError:
            pass
    i = max(j, i + 1)
print(f"\ncp932 Japanese runs (>=6 bytes): {len(runs)}")
for a, s in runs[:40]:
    print(f"  {a:#x}: {s[:120]!r}")
