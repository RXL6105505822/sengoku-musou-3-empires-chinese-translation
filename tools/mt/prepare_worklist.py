#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build translation worklists from full BNS inventory.

Routing matches archive-analyst:
  strip leading [NNNN] speaker tag, leading/trailing CR, trailing @voiceID
  then: complex if inner [tag]/control/ruby; clean if nothing stripped; simple_stripped otherwise.
Dedupe MT-eligible bodies by exact stripped text.
"""
import json, os, re, sys, collections, hashlib
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
INV = os.path.join(ROOT, "work", "bns", "text_inventory.jsonl")
OUT = os.path.join(ROOT, "work", "translation")
os.makedirs(OUT, exist_ok=True)

RE_SPK = re.compile(r"^\[[0-9]{4}\]")
RE_VOICE_END = re.compile(r"＠(?:[0-9]+|DummyVoice)$")
RE_ANY_TAG = re.compile(r"\[[^\[\]]{1,8}\]")
RE_RUBY = re.compile(r"#[^#\n]{1,20}#")
RE_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
STRONG = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
FULLWIDTH_SPACE = "\u3000"


def route(t):
    """Return (kind, body, meta) with meta = stripped speaker/voice flags."""
    body = t
    stripped = False
    spk = None
    m = RE_SPK.match(body)
    if m:
        spk = m.group(0)
        body = body[len(spk):]
        stripped = True
    lead_cr = 0
    while body.startswith("\r"):
        body = body[1:]
        lead_cr += 1
        stripped = True
    voice = None
    m = RE_VOICE_END.search(body)
    if m:
        voice = m.group(0)
        body = body[:m.start()]
        stripped = True
    trail_cr = 0
    while body.endswith("\r"):
        body = body[:-1]
        trail_cr += 1
        stripped = True
    if RE_CTRL.search(body) or RE_RUBY.search(body) or body.count("#") >= 2 or RE_ANY_TAG.search(body):
        kind = "complex"
    else:
        kind = "simple" if stripped else "clean"
    return kind, body, {"speaker": spk, "voice": voice, "lead_cr": lead_cr, "trail_cr": trail_cr}


rows = [json.loads(l) for l in open(INV, encoding="utf-8") if l.strip()]
mt = {}       # body -> record (dedupe)
complex_ = {} # original -> record
skip = []
occ = collections.Counter()
chars_occ = collections.Counter()
mt_cat_occ = collections.Counter()
complex_cat_occ = collections.Counter()
for r in rows:
    t = r["text"]
    if not t:
        continue
    kind, body, meta = route(t)
    cat = r["category"]
    if kind == "simple" or kind == "clean":
        if not STRONG.search(body):
            skip.append({"kind": "no_japanese", "category": cat, "text": t, "body": body})
            continue
        occ["mt"] += 1
        chars_occ["mt"] += len(body)
        mt_cat_occ[cat] += 1
        if body not in mt:
            rec = {
                "id": "bns_mt_" + hashlib.sha1(body.encode("utf-8")).hexdigest()[:12],
                "source": "BNS", "category": cat, "kind": kind,
                "body": body, "n_chars": len(body), "n_nl": body.count("\n"),
                "n_placeholder": len(RE_ANY_TAG.findall(body)),
                "occurrences": 1,
                "examples": [{"entry": r["entry"], "path": r["path"], "text": t, "meta": meta}],
            }
            mt[body] = rec
        else:
            mt[body]["occurrences"] += 1
            if len(mt[body]["examples"]) < 3:
                mt[body]["examples"].append({"entry": r["entry"], "path": r["path"], "text": t, "meta": meta})
    elif kind == "complex":
        occ["complex"] += 1
        chars_occ["complex"] += len(body)
        complex_cat_occ[cat] += 1
        if t not in complex_:
            complex_[t] = {"id": "bns_cx_" + hashlib.sha1(t.encode("utf-8")).hexdigest()[:12],
                           "source": "BNS", "category": cat, "kind": "complex", "text": t,
                           "straight_body": body, "n_chars": len(t),
                           "examples": [{"entry": r["entry"], "path": r["path"]}]}
    else:
        skip.append({"kind": kind, "category": cat, "text": t, "body": body})

mt_list = list(mt.values())
cx_list = list(complex_.values())
mt_list.sort(key=lambda x: (x["category"], x["id"]))
cx_list.sort(key=lambda x: (x["category"], x["id"]))
with open(os.path.join(OUT, "bns_mt_worklist.jsonl"), "w", encoding="utf-8") as f:
    for rec in mt_list:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
with open(os.path.join(OUT, "bns_complex_worklist.jsonl"), "w", encoding="utf-8") as f:
    for rec in cx_list:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
with open(os.path.join(OUT, "bns_skip.jsonl"), "w", encoding="utf-8") as f:
    for rec in skip:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")

def summarize(items, key_chars="n_chars"):
    c = collections.Counter(); ch = collections.Counter()
    for x in items:
        c[x["category"]] += 1; ch[x["category"]] += x[key_chars]
    return c, ch

mt_c, mt_ch = summarize(mt_list)
cx_c, cx_ch = summarize(cx_list)
print("ROWS total", len(rows))
print("MT unique", len(mt_list), "chars", sum(x["n_chars"] for x in mt_list), "occurrences", sum(x["occurrences"] for x in mt_list), "occ_chars", chars_occ["mt"])
print("COMPLEX unique", len(cx_list), "chars", sum(x["n_chars"] for x in cx_list), "occurrences", occ["complex"], "occ_chars", chars_occ["complex"])
print("SKIP", len(skip))
print("\nMT by category (unique/uniq_chars/occ):")
for cat in sorted(mt_c, key=lambda c: -mt_ch[c]):
    print(f"  {cat:24s} {mt_c[cat]:5d} / {mt_ch[cat]:7d} / {mt_cat_occ[cat]:5d}")
print("\nCOMPLEX by category:")
for cat in sorted(cx_c, key=lambda c: -cx_ch[c]):
    print(f"  {cat:24s} {cx_c[cat]:5d} / {cx_ch[cat]:7d} / {complex_cat_occ[cat]:5d}")
print("\nMT total n_chars:", sum(x["n_chars"] for x in mt_list), "n_nl:", sum(x["n_nl"] for x in mt_list), "with_nl:", sum(1 for x in mt_list if x["n_nl"]))
