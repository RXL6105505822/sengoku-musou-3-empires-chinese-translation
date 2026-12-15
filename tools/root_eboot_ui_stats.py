#!/usr/bin/env python3
import re, sys, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
p = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\EBOOT.elf"
d = open(p, "rb").read()
def vp(a, b): return (0x81 <= a <= 0x9F or 0xE0 <= a <= 0xEF) and 0x40 <= b <= 0xFC and b != 0x7F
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
        if 0x20 <= b < 0x7F or b in (0x0A, 0x0D, 0x09) or 0xA1 <= b <= 0xDF: j += 1; continue
        if 0x81 <= b <= 0x9F or 0xE0 <= b <= 0xEF:
            if j + 1 < n and vp(b, d[j + 1]): j += 2; continue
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
for a, b in [(0x5f0000, 0x640000), (0x5e0000, 0x650000), (0x5f8000, 0x63c000)]:
    ss = [(o, s) for o, s in runs if a <= o < b]
    uniq = {}
    for o, s in ss: uniq.setdefault(s, o)
    text = "".join(uniq)
    print(f"{a:#x}-{b:#x}: runs={len(ss)} chars={sum(len(s) for o,s in ss)} unique={len(uniq)} uniq_chars={len(text)}")
    for name, pat in [("pct", r"%[sd]"), ("ss_tag", r"\[ss\]|\[/\]"), ("bracket", r"\[[^\]]+\]"), ("newline", r"\n"), ("kana_only", r"^[\u3040-\u30ffー]+$")]:
        print(f"   {name}: {sum(1 for s in uniq if re.search(pat, s))}")
# count name-reading pairs roughly in 0x61c000-0x634000
ss = [(o, s) for o, s in runs if 0x61c000 <= o < 0x634000]
print("0x61c000-0x634000 runs", len(ss), "chars", sum(len(s) for o, s in ss))
print("samples:", [s[:30] for o, s in ss[:12]])
