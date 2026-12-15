#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deep analysis of user RPCS3 log: 0.5 battle segment vs original ISO."""
import collections, re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
P = r"<SM3E_ROOT>\work\r6\user_RPCS3.log"
lines = open(P, encoding="utf-8", errors="replace").read().splitlines()
split = next(i for i, l in enumerate(lines) if "Loading ISO" in l and "Sengoku Musou 3" in l)
seg1, seg2 = lines[:split], lines[split:]
def ts(l):
    m = re.match(r"^.*?(\d+):(\d+):(\d+)\.(\d+) ", l)
    if not m: return None
    return int(m.group(1))*3600 + int(m.group(2))*60 + int(m.group(3)) + int(m.group(4))/1e6
def norm(l):
    l = re.sub(r"^.*?\d+:\d+:\d+\.\d+ ", "", l)
    l = re.sub(r"0x[0-9a-fA-F]+", "0x?", l)
    l = re.sub(r"\[\d+\]", "[N]", l)
    return l[:160]
print("split", split, "seg1", len(seg1), "seg2", len(seg2))
# last 60 lines of 0.5 segment
print("\n=== last 50 lines of 0.5 segment ===")
for l in seg1[-50:]: print(l[:230])
# errors excluding benign patterns
benign = ["CELL_ENOENT", "_CellDmuxCoreOp", "DLC/", "CELL_EPERM"]
for name, seg in [("0.5", seg1), ("orig", seg2)]:
    c = collections.Counter(); first = {}
    for l in seg:
        if "·E " in l or l.startswith("E "):
            if any(b in l for b in benign): continue
            n = norm(l); c[n] += 1; first.setdefault(n, l[:230])
    print(f"\n=== {name} non-benign E ({sum(c.values())}) ===")
    for n, cnt in c.most_common(25): print(cnt, "|", first[n])
# XInput / controller timeline
print("\n=== XInput / pad device lines (all) ===")
for i, l in enumerate(lines):
    if ("XInput" in l or "device=" in l or "Pad 0" in l or "Pad 1" in l) and "·" in l:
        print(i, l[:210])
# largest timestamp gaps in each segment
for name, seg in [("0.5", seg1), ("orig", seg2)]:
    prev = None; gaps = []
    for i, l in enumerate(seg):
        t = ts(l)
        if t is None: continue
        if prev is not None and t - prev[1] > 2.0:
            gaps.append((round(t-prev[1], 2), prev[0], l[:120]))
        prev = (i, t)
    print(f"\n=== {name} log gaps >2s (top 12) ===")
    for g in sorted(gaps, reverse=True)[:12]: print(g)
