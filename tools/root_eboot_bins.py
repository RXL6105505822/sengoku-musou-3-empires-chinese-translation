#!/usr/bin/env python3
import sys
sys.path.insert(0, r"<SM3E_ROOT>\tools")
# reuse extraction from root_eboot_dense? just re-import by exec? quick copy
import collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
p = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\EBOOT.elf"
d = open(p, "rb").read()
def valid_pair(b1, b2): return (0x81 <= b1 <= 0x9F or 0xE0 <= b1 <= 0xEF) and 0x40 <= b2 <= 0xFC and b2 != 0x7F
runs = []
i = 0; n = len(d)
while i < n:
    b = d[i]
    if b == 0 or not (0x20 <= b < 0x7F or 0x81 <= b <= 0x9F or 0xA1 <= b <= 0xDF or 0xE0 <= b <= 0xEF or b in (0x0A,0x0D,0x09)):
        i += 1; continue
    j = i; ok = True
    while j < n:
        b = d[j]
        if b == 0: break
        if 0x20 <= b < 0x7F or b in (0x0A,0x0D,0x09) or 0xA1 <= b <= 0xDF: j += 1; continue
        if 0x81 <= b <= 0x9F or 0xE0 <= b <= 0xEF:
            if j + 1 < n and valid_pair(b, d[j + 1]): j += 2; continue
        ok = False; break
    if ok and j - i >= 4:
        raw = d[i:j]
        try: s = raw.decode("cp932")
        except UnicodeDecodeError: s = None
        if s is not None:
            jp = sum(1 for c in s if 0x3040 <= ord(c) <= 0x30FF or 0x4E00 <= ord(c) <= 0x9FFF)
            printable = sum(1 for c in s if 0x20 <= ord(c) <= 0x7E or 0x3000 <= ord(c) <= 0x9FFF or 0xFF00 <= ord(c) <= 0xFFEF)
            if jp >= 1 and printable / len(s) >= 0.8:
                runs.append((i, s)); i = j + 1; continue
    i = max(j, i + 1)
for base in [0x150000, 0x2d4000, 0x360000, 0x370000, 0x490000, 0x574000, 0x5f8000, 0x608000, 0x618000, 0x61c000, 0x620000, 0x634000]:
    ss = [(o, s) for o, s in runs if base <= o < base + 0x4000]
    print(f"\n=== {base:#x}: {len(ss)} runs ===")
    for o, s in ss[:8]:
        print(f"  {o:#x}: {s[:80]!r}")
