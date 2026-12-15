#!/usr/bin/env python3
import json, re, sys, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
rows = [json.loads(l) for l in open(r"<SM3E_ROOT>\work\bns\text_inventory.jsonl", encoding="utf-8") if l.strip()]
# unique texts; use all rows for occurrence stats? Use unique strings for translation workload, and all rows for category.
by = {}
for r in rows:
    if r["text"] and r["text"] not in by:
        by[r["text"]] = r
items = list(by.items())
print("unique", len(items))
def cnt(pat):
    p = re.compile(pat)
    n = sum(1 for t, r in items if p.search(t))
    return n
for name, pat in [("voice", r"＠[A-Za-z0-9_]+"), ("bracket", r"\[[A-Za-z0-9]{2,8}\]"), ("PL", r"\[PL\]"), ("AG", r"\[AG\]"), ("DC", r"\[DC\]"), ("SD", r"\[SD\]"), ("FS", r"\[FS\]"), ("WL", r"\[WL\]"), ("numeric_bracket", r"\[[0-9]{4}\]"), ("ctrl", r"[\x00-\x1f]"), ("newline", r"\n"), ("pct", r"%[sd]"), ("lead4", r"^[0-9]{4}"), ("dummy", r"ＤＵＭＭＹ|DummyVoice")]:
    print(f"{name}: {cnt(pat)} unique strings ({cnt(pat)/len(items)*100:.1f}%)")
# token-only count
TOKEN = re.compile(r"\[[A-Za-z0-9]{2,8}\]|＠[A-Za-z0-9_]+|%[sd]|[0-9０-９]+")
CTRL = re.compile(r"[\x00-\x1f]")
STRONG = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
def residual(s):
    t = s.replace("#", " "); t = TOKEN.sub(" ", t); t = CTRL.sub(" ", t); t = t.replace("ＤＵＭＭＹ", " ").replace("DummyVoice", " "); return t
tokonly = [(t, r) for t, r in items if not STRONG.search(residual(t))]
print("token-only unique strings:", len(tokonly), "chars:", sum(len(t) for t, r in tokonly))
print("token-only categories:", collections.Counter(r["category"] for t, r in tokonly).most_common())
# leading digits examples
for t, r in items:
    if re.match(r"^[0-9]{4}", t):
        print("lead4 example:", r["category"], repr(t[:90])); break
