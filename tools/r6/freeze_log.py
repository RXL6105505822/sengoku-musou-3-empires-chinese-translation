#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Inspect user log around freeze (0:10:57) and gaps."""
import re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
P = r"<SM3E_ROOT>\work\r6\user_RPCS3.log"
lines = open(P, encoding="utf-8", errors="replace").read().splitlines()
def ts(l):
    m = re.match(r"^.*?(\d+):(\d+):(\d+)\.(\d+) ", l)
    if not m: return None
    return int(m.group(1))*3600 + int(m.group(2))*60 + int(m.group(3)) + int(m.group(4))/1e6
# locate freeze message
fi = next(i for i, l in enumerate(lines) if "did not react to the exit request" in l)
print("freeze line", fi, lines[fi][:200])
print("=== 120 lines before freeze ===")
for l in lines[max(0, fi-120):fi+8]: print(l[:230])
# gaps > 1s before freeze
print("=== gaps >1s before freeze (0.5 run) ===")
prev = None; gaps = []
for i, l in enumerate(lines[:fi+5]):
    t = ts(l)
    if t is None: continue
    if prev is not None and t - prev[1] > 1.0:
        gaps.append((round(t-prev[1], 2), prev[0], i, prev[1], t, lines[prev[0]][:110], l[:110]))
    prev = (i, t)
for g in sorted(gaps, reverse=True)[:20]: print(g)
# timestamps of key phases
for pat in ["cellPadInit", "Save", "save", "Load", "battle", "Battle", "STAGE", "Stage", "Movie", "movie", "Pause", "pause", "Trophy", "trophy"]:
    hits = [(i, l) for i, l in enumerate(lines[:fi]) if pat in l]
    if hits:
        print(f"--- {pat}: {len(hits)}; first/last ---")
        for i, l in hits[:2] + hits[-2:]: print(i, l[:180])
