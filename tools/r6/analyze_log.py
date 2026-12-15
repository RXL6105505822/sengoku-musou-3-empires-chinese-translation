#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Analyze user's RPCS3 log: 0.5 build vs original ISO segments."""
import collections, re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
P = r"<SM3E_ROOT>\work\r6\user_RPCS3.log"
lines = open(P, encoding="utf-8", errors="replace").read().splitlines()
split = None
for i, l in enumerate(lines):
    if "Loading ISO" in l and "Sengoku Musou 3" in l:
        split = i
        break
print("lines", len(lines), "split", split)
seg1 = lines[:split] if split else lines
seg2 = lines[split:] if split else []

def norm(l):
    l = re.sub(r"^.*?\d+:\d+:\d+\.\d+ ", "", l)
    l = re.sub(r"0x[0-9a-fA-F]+", "0x?", l)
    return l[:140]

def stats(name, seg):
    errs = collections.Counter()
    for l in seg:
        if "·E " in l or l.startswith("E "):
            errs[norm(l)] += 1
    print("\n###", name, "lines", len(seg), "E", sum(errs.values()))
    for n, cnt in errs.most_common(22):
        print(cnt, "|", n)
    print("--- input/controller lines ---")
    for l in seg:
        if any(k in l for k in ["XInput", "Input:", "Controller", "controller", "Pad Thread", "CellPad", "cellPad", "Pad device", "Pad 0"]):
            print(l[:220])

stats("0.5 build", seg1)
stats("original ISO", seg2)
