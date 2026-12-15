#!/usr/bin/env python3
import collections, sys, re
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
bins = collections.Counter(off >> 14 for off, s in runs)
print("Top 16KB bins:")
for k, v in sorted(bins.items(), key=lambda kv: -kv[1])[:25]:
    print(f"  {k<<14:#08x}: {v} runs")
# Dense region 0x5d0000-0x680000
def report(a, b, label):
    ss = [(o, s) for o, s in runs if a <= o < b]
    print(f"\n=== {label} {a:#x}-{b:#x}: runs={len(ss)} chars={sum(len(s) for o,s in ss)} ===")
    print("  first:", [(hex(o), s[:50]) for o, s in ss[:5]])
    print("  last:", [(hex(o), s[:50]) for o, s in ss[-5:]])
    uniq = {}
    for o, s in ss: uniq.setdefault(s, o)
    print("  unique:", len(uniq), "chars:", sum(len(s) for s in uniq))
    for pat_name, pat in [("pct", r"%[sd]"), ("ss", r"\[ss\]|\[/\]"), ("nl", r"\n")]:
        print(f"  {pat_name}: {sum(1 for s in uniq if re.search(pat, s))}")
report(0x5d0000, 0x680000, "UI/string pool?")
report(0x140000, 0x160000, "0x140000-0x160000")
report(0x130000, 0x140000, "0x130000-0x140000")
# Boundary of UI region: find gaps > 512 bytes between runs from 0x5d0000-0x680000
ss = [(o, s) for o, s in runs if 0x5d0000 <= o < 0x680000]
ss.sort()
print("\nLargest gaps in 0x5d0000-0x680000:")
gaps=[]
for (o1,s1),(o2,s2) in zip(ss, ss[1:]):
    gaps.append((o2-(o1+len(s1.encode('cp932'))), o1, o2))
for g,a,b in sorted(gaps, reverse=True)[:10]:
    print(f"  gap {g} between {a:#x} and {b:#x}")
