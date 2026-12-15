#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, sys, collections, os
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
for m in ["pro", "plus", "plus2", "lite_failed", "ruby_base"]:
    p = os.path.join(ROOT, "work", "translation", "translations", m + ".jsonl")
    if not os.path.exists(p): continue
    rs = [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
    print("\n" + "=" * 25, m, "records", len(rs), "=" * 25)
    bad = [r for r in rs if r.get("blocking_issues")]
    warn = [r for r in rs if r.get("warnings")]
    print("bad", len(bad), "warn", len(warn), "cats", dict(collections.Counter(r.get("category") for r in rs)))
    for r in (bad[:4] + warn[:4]):
        print("  ISSUE", r.get("category"), r.get("blocking_issues"), r.get("warnings"))
        print("    S:", (r.get("src") or "").replace("\n", " / ")[:120])
        print("    T:", (r.get("dst") or "").replace("\n", " / ")[:120])
    # sample different categories
    seen = set()
    for r in rs:
        c = r.get("category")
        if c in seen or not r.get("dst"): continue
        seen.add(c)
        print(f"  [{c}] S: {(r.get('src') or '').replace(chr(10),' / ')[:100]}")
        print(f"       T: {(r.get('dst') or '').replace(chr(10),' / ')[:110]}")
        if len(seen) >= 8: break
