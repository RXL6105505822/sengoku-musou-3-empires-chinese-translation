#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build fix1 worklist: remaining BNS bad items + 5 UI bad items (single-item batches)."""
import json, os, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
TR = os.path.join(ROOT, "work", "translation")
def load(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if os.path.exists(p) else []
bns = load(os.path.join(TR, "translations", "bns_translated.jsonl"))
itemdefs = []
seen = set()
for r in bns:
    if r.get("blocking_issues") and r["id"] not in seen:
        # skip lead4 (now accepted by validator); keep parse_failed etc.
        if all(i.split(":")[0] == "lead4" for i in r["blocking_issues"]): continue
        seen.add(r["id"])
        itemdefs.append({"id": r["id"], "category": r.get("category"), "kind": "fix", "body": r.get("src_norm") or r.get("src"),
                         "n_chars": len(r.get("src_norm") or r.get("src") or ""), "source": "fix"})
# latest UI bad
inv = {x["id"]: x for x in load(os.path.join(ROOT, "work", "ui", "eboot_ui_inventory.jsonl"))}
ui = load(os.path.join(TR, "translations", "ui_formal_translated.jsonl"))
for r in ui:
    if r.get("blocking_issues") or not r.get("dst"):
        x = inv.get(r["id"])
        t = x["text"] if x else r.get("text")
        if not t: continue
        itemdefs.append({"id": r["id"], "category": "ui_formal", "kind": "fix", "body": t, "n_chars": len(t),
                         "source": "fix_ui", "class": (x or r).get("class"), "offset": (x or r).get("offset")})
out = os.path.join(TR, "splits", "fix1.jsonl")
with open(out, "w", encoding="utf-8") as f:
    for it in itemdefs: f.write(json.dumps(it, ensure_ascii=False) + "\n")
print("fix items", len(itemdefs), "bns", sum(1 for x in itemdefs if x["category"] != "ui_formal"), "ui", sum(1 for x in itemdefs if x["category"] == "ui_formal"))
for it in itemdefs:
    if it["category"] == "ui_formal": print(" UI", it["id"], repr(it["body"][:100]))
