#!/usr/bin/env python3
"""Analyze EBOOT cp932 string regions to separate real UI text from code false positives."""
import collections, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
p = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\EBOOT.elf"
d = open(p, "rb").read()
def valid_pair(b1, b2):
    return (0x81 <= b1 <= 0x9F or 0xE0 <= b1 <= 0xEF) and 0x40 <= b2 <= 0xFC and b2 != 0x7F
runs = []
i = 0; n = len(d)
while i < n:
    b = d[i]
    if b == 0 or not (0x20 <= b < 0x7F or 0x81 <= b <= 0x9F or 0xA1 <= b <= 0xDF or 0xE0 <= b <= 0xEF or b in (0x0A, 0x0D, 0x09)):
        i += 1; continue
    j = i; ok = True
    while j < n:
        b = d[j]
        if b == 0: break
        if 0x20 <= b < 0x7F or b in (0x0A, 0x0D, 0x09) or 0xA1 <= b <= 0xDF:
            j += 1; continue
        if 0x81 <= b <= 0x9F or 0xE0 <= b <= 0xEF:
            if j + 1 < n and valid_pair(b, d[j + 1]):
                j += 2; continue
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
print("runs", len(runs))
bins = collections.Counter(off >> 14 for off, s in runs)
print("16KB bins (count>=10):")
for k, v in sorted(bins.items()):
    if v >= 10: print(f"  {k<<14:#08x}-{((k+1)<<14)-1:#08x}: {v}")
hot = sorted(k for k, v in bins.items() if v >= 20)
regions = []
for k in hot:
    if regions and k == regions[-1][1] + 1: regions[-1][1] = k
    else: regions.append([k, k])
print("\nHot regions (>=20 runs per 16KB, merged):")
for a, b in regions:
    start, end = a << 14, ((b + 1) << 14) - 1
    ss = [(o, s) for o, s in runs if start <= o <= end]
    print(f"  {start:#09x}-{end:#09x}: runs={len(ss)} chars={sum(len(s) for o,s in ss)}")
if regions:
    a, b = max(regions, key=lambda ab: sum(1 for o, s in runs if ab[0] << 14 <= o < (ab[1] + 1) << 14))
    start, end = a << 14, ((b + 1) << 14) - 1
    print(f"\nBIGGEST REGION {start:#x}-{end:#x}")
    print("bytes before start:", d[start - 64:start].hex())
    print("ascii before:", "".join(chr(x) if 32 <= x < 127 else '.' for x in d[start - 64:start]))
    print("bytes at start:", d[start:start + 128].hex())
    print("text at start:", repr(d[start:start + 200].decode("cp932", "replace")))
    print("bytes after end:", d[end:end + 64].hex())
    ss = [(o, s) for o, s in runs if start <= o <= end]
    print("first 10 runs:", [(hex(o), s[:60]) for o, s in ss[:10]])
    print("last 10 runs:", [(hex(o), s[:60]) for o, s in ss[-10:]])
