#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build fix2 worklist: all remaining kana-warning rows (untranslated/echoed or kana terms)."""
import json, os, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
TR = os.path.join(ROOT, "work", "translation")
def load(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if os.path.exists(p) else []
manual_ids = {r["id"] for r in load(os.path.join(TR, "manual_fixes.jsonl"))}
bns = load(os.path.join(TR, "translations", "bns_translated.jsonl"))
ui = load(os.path.join(TR, "translations", "ui_formal_translated.jsonl"))
items = []
for r in bns + ui:
    if "has_kana" not in (r.get("warnings") or []): continue
    if r.get("id") in manual_ids: continue
    src = r.get("src") or r.get("text") or ""
    cat = r.get("category") or "ui_formal"
    items.append({"id": r["id"], "category": cat, "kind": "fix2", "body": src, "n_chars": len(src), "source": "kana_fix"})
out = os.path.join(TR, "splits", "fix2.jsonl")
with open(out, "w", encoding="utf-8") as f:
    for it in items: f.write(json.dumps(it, ensure_ascii=False) + "\n")
print("fix2 items", len(items), "chars", sum(x["n_chars"] for x in items), "cats", {})
import collections
print(dict(collections.Counter(x["category"] for x in items)))
