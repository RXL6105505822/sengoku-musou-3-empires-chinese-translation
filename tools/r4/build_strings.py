#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R4: reconstruct translated BNS full strings (unencoded), classify text-pack vs inline vs ruby."""
import collections, json, os, re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
def load(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
INV = load(os.path.join(ROOT, "work", "bns", "text_inventory.jsonl"))
TR = load(os.path.join(ROOT, "work", "translation", "translations", "bns_translated.jsonl"))
RE_SPK = re.compile(r"^\[[0-9]{4}\]"); RE_VOICE_END = re.compile(r"＠(?:[0-9]+|DummyVoice)$")
CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
def route(t):
    body = t; spk = None; voice = None
    m = RE_SPK.match(body)
    if m: spk = m.group(0); body = body[len(spk):]
    lead = 0
    while body.startswith("\r"): body = body[1:]; lead += 1
    m = RE_VOICE_END.search(body)
    if m: voice = m.group(0); body = body[:m.start()]
    trail = 0
    while body.endswith("\r"): body = body[:-1]; trail += 1
    return body, (spk or "") + "\r" * lead, "\r" * trail + (voice or "")
body_map = {}; cx_map = {}
for r in TR:
    if r.get("category") == "ruby_text": continue
    if r["id"].startswith("bns_mt_"): body_map[r["src"]] = r["dst"]
    elif r["id"].startswith("bns_cx_"): cx_map[r["src"]] = r["dst"]
rows = []
counts = collections.Counter(); cat_counts = collections.Counter()
for r in INV:
    t = r["text"]
    if not t: continue
    is_inline = bool(r["path"] and r["path"][0] == "inline")
    is_ruby = r["category"] == "ruby_text"
    body, pre, suf = route(t)
    new = t; mode = "unchanged"
    if not is_ruby:
        if is_inline:
            if t in cx_map:
                new = CTRL.sub("", cx_map[t]); mode = "inline"
            elif body in body_map:
                new = pre + CTRL.sub("", body_map[body]) + suf; mode = "inline"
            # inline only changed if translation differs; equal-length policy applied at encoding
        else:
            if body in body_map:
                new = pre + CTRL.sub("", body_map[body]) + suf; mode = "textpack"
            elif t in cx_map:
                new = CTRL.sub("", cx_map[t]); mode = "textpack"
    counts[mode] += 1
    if new != t: cat_counts[(mode, r["category"])] += 1
    rows.append({"entry": r["entry"], "path": r["path"], "abs": r["abs_offset"], "byte_len": r["byte_len"],
                 "category": r["category"], "inline": is_inline, "ruby": is_ruby, "mode": mode,
                 "old": t, "new": new, "changed": new != t})
out = os.path.join(ROOT, "work", "r4", "strings.jsonl")
with open(out, "w", encoding="utf-8") as f:
    for x in rows: f.write(json.dumps(x, ensure_ascii=False) + "\n")
print("rows", len(rows), "modes", dict(counts), "changed", sum(1 for x in rows if x["changed"]))
print("changed by mode/cat:")
for (m, c), n in sorted(cat_counts.items()): print(" ", m, c, n)
print("inline changed", sum(1 for x in rows if x["inline"] and x["changed"]),
      "inline total", sum(1 for x in rows if x["inline"]))
json.dump({"rows": len(rows), "modes": dict(counts), "changed": sum(1 for x in rows if x["changed"]),
           "changed_by_mode_cat": {f"{m}:{c}": n for (m, c), n in cat_counts.items()}},
          open(os.path.join(ROOT, "work", "r4", "strings_stats.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
