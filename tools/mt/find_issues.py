#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, os, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
TR = os.path.join(ROOT, "work", "translation", "translations")
bns = [json.loads(l) for l in open(os.path.join(TR, "bns_translated.jsonl"), encoding="utf-8") if l.strip()]
ui = [json.loads(l) for l in open(os.path.join(TR, "ui_formal_translated.jsonl"), encoding="utf-8") if l.strip()]
pats = ["女の忍者", "中入り", "お蘭", "ヤバい", "半兵衛、愚かな", "へ進軍開始", "天雷磐長", "天之瓊鉾", "黄泉戸大神", "ヤバい", "くのいち", "退き弾正", "いーなちん"]
for p in pats:
    print("\n###", p)
    for r in bns + ui:
        src = r.get("src") or r.get("text") or ""
        if p in src:
            print(" ", r.get("id"), r.get("category") or r.get("class"), "|", src.replace("\n", " / ")[:120])
            print("    =>", (r.get("dst") or "").replace("\n", " / ")[:160])
# show UI bad full and missing
print("\n### UI bad full")
for r in ui:
    if r.get("blocking_issues") or not r.get("dst"):
        print(json.dumps(r, ensure_ascii=False))
