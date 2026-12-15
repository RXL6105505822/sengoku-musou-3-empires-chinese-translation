#!/usr/bin/env python3
import json, re, sys, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
recs = [json.loads(x) for x in open(r"<SM3E_ROOT>\work\bns\text_inventory.jsonl", encoding="utf-8") if x.strip()]
by = {}
for r in recs:
    if r["text"] and r["text"] not in by:
        by[r["text"]] = r
RE_SPK = re.compile(r"^\[[0-9]{4}\]")
RE_VOICE_END = re.compile(r"＠(?:[0-9]+|DummyVoice)$")
RE_ANY_TAG = re.compile(r"\[[^\[\]]{1,8}\]")
RE_RUBY = re.compile(r"#[^#\n]{1,20}#")
RE_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
STRONG = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
def routing(t):
    body = t
    simple_tags = False
    if RE_SPK.match(body):
        body = RE_SPK.sub("", body, count=1); simple_tags = True
    while body.startswith("\r"):
        body = body[1:]; simple_tags = True
    if RE_VOICE_END.search(body):
        body = RE_VOICE_END.sub("", body, count=1); simple_tags = True
    body = body.rstrip("\r")
    if RE_CTRL.search(body) or RE_RUBY.search(body) or body.count("#") >= 2 or RE_ANY_TAG.search(body):
        return "complex_inline", body
    return ("simple_stripped" if simple_tags else "clean"), body
c = collections.Counter(); ch = collections.Counter(); effc = collections.Counter(); effch = collections.Counter()
bycat = collections.defaultdict(collections.Counter)
for t, r in by.items():
    k, body = routing(t)
    if not STRONG.search(body) or r["category"] == "voice_cue_table":
        k2 = "skip_token_only"
    else:
        k2 = k
    c[k2] += 1; ch[k2] += len(t); effc[k2] += 1; effch[k2] += len(body)
    bycat[r["category"]][k2] += 1
print("UNIQUE strings routing (excluding token-only/voice_cue):")
for k in c:
    print(f"  {k:18s} n={c[k]:5d} text_chars={ch[k]:7d} body_chars={effch[k]:7d}")
print("total unique", len(by), "token_only", c.get("skip_token_only", 0))
print("\nBy category:")
for cat, cc in sorted(bycat.items(), key=lambda kv: -sum(kv[1].values())):
    print(f"  {cat:24s}", dict(cc))
