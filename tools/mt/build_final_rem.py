#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build disjoint final-remaining chunks for pro event/complex and formal UI."""
import json, os, sys, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
TR = os.path.join(ROOT, "work", "translation"); SP = os.path.join(TR, "splits")
def load(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if os.path.exists(p) else []
def write(p, items):
    with open(p, "w", encoding="utf-8") as f:
        for it in items: f.write(json.dumps(it, ensure_ascii=False) + "\n")
    print(os.path.basename(p), len(items), "chars", sum(x.get("n_chars", 0) for x in items))

def dedupe_ok(paths):
    ok = {}
    for p in paths:
        for r in load(p):
            if r.get("dst") and not r.get("blocking_issues"):
                ok[r["id"]] = r
    return ok

# pro
pro_wl = load(os.path.join(SP, "pro_remaining3.jsonl"))
pro_ok = dedupe_ok([os.path.join(TR, "translations", f) for f in ["pro4.jsonl"]])
pro_rem = [x for x in pro_wl if x["id"] not in pro_ok]
# split by chars, alternating to balance
def split_balance(items, n=2):
    buckets = [[] for _ in range(n)]; sums = [0] * n
    for x in sorted(items, key=lambda x: -x.get("n_chars", 0)):
        i = min(range(n), key=lambda k: sums[k])
        buckets[i].append(x); sums[i] += x.get("n_chars", 0)
    return buckets
for i, b in enumerate(split_balance(pro_rem, 2)):
    write(os.path.join(SP, f"pro_rem_{'ab'[i]}.jsonl"), b)
print("pro remaining", len(pro_rem), "chars", sum(x["n_chars"] for x in pro_rem), "cats", dict(collections.Counter(x["category"] for x in pro_rem)))

# UI
ui_wl = load(os.path.join(SP, "ui_formal_remaining.jsonl"))
ui_ok = dedupe_ok([os.path.join(TR, "translations", f) for f in ["ui_formal.jsonl"]])
ui_rem = [x for x in ui_wl if x["id"] not in ui_ok]
for i, b in enumerate(split_balance(ui_rem, 2)):
    write(os.path.join(SP, f"ui_rem_{'ab'[i]}.jsonl"), b)
print("ui remaining", len(ui_rem), "chars", sum(x["n_chars"] for x in ui_rem), "cats", dict(collections.Counter(x["class"] for x in ui_rem)))
