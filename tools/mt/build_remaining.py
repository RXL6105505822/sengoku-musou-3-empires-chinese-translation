#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build remaining/retry worklists from current translation outputs."""
import json, os, sys, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
TR = os.path.join(ROOT, "work", "translation")
SP = os.path.join(TR, "splits"); os.makedirs(SP, exist_ok=True)

def load(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if os.path.exists(p) else []

def write(p, items):
    with open(p, "w", encoding="utf-8") as f:
        for it in items: f.write(json.dumps(it, ensure_ascii=False) + "\n")
    print(os.path.basename(p), len(items), "chars", sum(x["n_chars"] for x in items))

pro_split = load(os.path.join(SP, "pro.jsonl"))
pro_out = load(os.path.join(TR, "translations", "pro.jsonl"))
pro2_out = load(os.path.join(TR, "translations", "pro2.jsonl"))
pro3_out = load(os.path.join(TR, "translations", "pro3.jsonl"))
pro_ok = {r["id"] for r in pro_out + pro2_out + pro3_out if r.get("dst") and not r.get("blocking_issues")}
pro_rem = []
for x in pro_split:
    if x["id"] in pro_ok: continue
    pro_rem.append({"id": x["id"], "category": x["category"], "kind": "sep", "body": x["body"], "n_chars": len(x["body"]), "source": "remaining"})
write(os.path.join(SP, "pro_remaining3.jsonl"), pro_rem)

# plus BNS bad + plus2 bad + ruby bad
plus_out = load(os.path.join(TR, "translations", "plus.jsonl"))
plus2_out = load(os.path.join(TR, "translations", "plus2.jsonl"))
ruby_out = load(os.path.join(TR, "translations", "ruby_base.jsonl"))
plus3_out = load(os.path.join(TR, "translations", "plus3.jsonl"))
retry = []
for r in plus_out + plus2_out + ruby_out + plus3_out:
    if r.get("dst") and not r.get("blocking_issues"): continue
    if r.get("category") == "ui": continue  # wait for formal UI inventory
    src = r.get("src") or r.get("src_norm") or ""
    if not src: continue
    retry.append({"id": r["id"], "category": r.get("category"), "kind": "retry", "body": src, "n_chars": len(src), "source": "retry"})
# dedupe id
seen = set(); retry2 = []
for x in retry:
    if x["id"] in seen: continue
    seen.add(x["id"]); retry2.append(x)
write(os.path.join(SP, "plus_retry2.jsonl"), retry2)
print("pro_ok", len(pro_ok), "plus_bad", sum(1 for r in plus_out if r.get("blocking_issues")), "plus2_bad", sum(1 for r in plus2_out if r.get("blocking_issues")), "ruby_bad", sum(1 for r in ruby_out if r.get("blocking_issues")))
print("retry categories", dict(collections.Counter(x["category"] for x in retry2)))
