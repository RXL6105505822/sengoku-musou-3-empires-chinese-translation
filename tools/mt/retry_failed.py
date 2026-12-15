#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build retry worklist from merged translation rows with blocking issues."""
import json, os, sys, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
TR = os.path.join(ROOT, "work", "translation")
ALL = os.path.join(TR, "translations", "all_translated.jsonl")
OUT = os.path.join(TR, "splits", "retry1.jsonl")
rows = [json.loads(l) for l in open(ALL, encoding="utf-8") if l.strip()]
bad = [r for r in rows if r.get("blocking_issues") or not r.get("dst")]
# Prioritize parse_failed and short items; skip pure "newline" long items? keep all.
items = []
for r in bad:
    src = r.get("src") or r.get("src_norm") or ""
    if not src: continue
    items.append({"id": r["id"], "category": r.get("category"), "kind": "retry",
                  "body": src, "n_chars": len(src), "source": "retry"})
with open(OUT, "w", encoding="utf-8") as f:
    for it in items: f.write(json.dumps(it, ensure_ascii=False) + "\n")
print("all", len(rows), "bad", len(bad), "retry_items", len(items))
print("by category:", dict(collections.Counter(x["category"] for x in items)))
print("by issue:", dict(collections.Counter(i.split(":")[0] for r in bad for i in (r.get("blocking_issues") or []))))
print("wrote", OUT)
