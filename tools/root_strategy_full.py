#!/usr/bin/env python3
import json, re, sys, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
rows = [json.loads(l) for l in open(r"<SM3E_ROOT>\work\bns\text_inventory.jsonl", encoding="utf-8") if l.strip()]
by = {}
for r in rows:
    if r["text"] and r["text"] not in by:
        by[r["text"]] = r
items = list(by.items())
voice = re.compile(r"＠[A-Za-z0-9_]+")
other = re.compile(r"\[[A-Za-z0-9]{2,8}\]|[\x00-\x08\x0b\x0e-\x1f]|%[sd]")
STRONG = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
TOKEN = re.compile(r"\[[A-Za-z0-9]{2,8}\]|＠[A-Za-z0-9_]+|%[sd]|[0-9０-９]+")
CTRL = re.compile(r"[\x00-\x1f]")
def residual(s):
    t = s.replace("#", " "); t = TOKEN.sub(" ", t); t = CTRL.sub(" ", t); t = t.replace("ＤＵＭＭＹ", " ").replace("DummyVoice", " "); return t
def cat(s):
    if not STRONG.search(residual(s)):
        return "token_only"
    v = bool(voice.search(s)); o = bool(other.search(s)); nl = "\n" in s
    if v and not o and not nl: return "voice_only"
    if v and not o and nl: return "voice_multiline"
    if not v and not o and not nl: return "plain"
    if not v and not o and nl: return "multiline"
    if v and o: return "voice_plus_other"
    return "other_token"
c = collections.defaultdict(lambda: [0, 0])
for t, r in items:
    k = cat(t); c[k][0] += 1; c[k][1] += len(residual(t))
tot = sum(v[0] for v in c.values()); totc = sum(v[1] for v in c.values())
for k, (n, ch) in sorted(c.items(), key=lambda kv: -kv[1][0]):
    print(f"{k:18s} n={n:5d} ({n/tot*100:5.1f}%) residual_chars={ch:7d} ({ch/totc*100:5.1f}%)")
