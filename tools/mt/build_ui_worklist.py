#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build formal UI translation worklist; reuse coarse-UI translations by exact text match."""
import json, os, sys, collections, hashlib
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
TR = os.path.join(ROOT, "work", "translation")
SP = os.path.join(TR, "splits")
INV = os.path.join(ROOT, "work", "ui", "eboot_ui_inventory.jsonl")
COARSE_OUT = os.path.join(TR, "translations", "plus.jsonl")

def load(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if os.path.exists(p) else []
def write(p, items):
    with open(p, "w", encoding="utf-8") as f:
        for it in items: f.write(json.dumps(it, ensure_ascii=False) + "\n")
    print(os.path.basename(p), len(items), "chars", sum(x.get("n_chars", 0) for x in items))

inv = load(INV)
trans = [r for r in inv if r.get("translatable")]
# reuse good coarse-UI translations (old prompt, validated) by exact text
reuse = {}
for r in load(COARSE_OUT):
    if r.get("category") != "ui": continue
    if r.get("dst") and not r.get("blocking_issues"):
        reuse.setdefault(r.get("src"), r["dst"])
print("formal translatable rows", len(trans), "chars", sum(x["chars"] for x in trans),
      "unique texts", len({x["text"] for x in trans}))
print("coarse good texts", len(reuse))
# Build per-formal-row reuse / remaining; unique texts for translation
by_text = {}
for x in trans:
    by_text.setdefault(x["text"], []).append(x)
reused_rows, rem = [], []
for t, xs in by_text.items():
    if t in reuse:
        for x in xs:
            reused_rows.append({"id": x["id"], "offset": x["offset"], "text": t, "dst": reuse[t], "class": x.get("class"), "subclass": x.get("subclass"), "source": "reuse"})
    else:
        # choose canonical id = first row's id; map all row ids in dup_ids
        x0 = xs[0]
        rem.append({"id": x0["id"], "category": "ui_formal", "kind": "ui", "body": t, "n_chars": len(t),
                    "source": "EBOOT", "offset": x0["offset"], "class": x0.get("class"), "subclass": x0.get("subclass"),
                    "dup_ids": [x["id"] for x in xs], "dup_offsets": [x["offset"] for x in xs]})
write(os.path.join(SP, "ui_formal_reuse.jsonl"), reused_rows)
write(os.path.join(SP, "ui_formal_remaining.jsonl"), rem)
print("reused rows", len(reused_rows), "reused unique texts", len({x["text"] for x in reused_rows}),
      "remaining unique", len(rem), "remaining chars", sum(x["n_chars"] for x in rem))
print("remaining classes", dict(collections.Counter(x["class"] for x in rem)))
