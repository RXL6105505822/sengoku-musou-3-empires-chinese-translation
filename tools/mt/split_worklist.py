#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Split BNS MT/complex + UI worklists across model quotas (pro/plus/lite).

Allocation (R3):
  pro  : event_script, character_bio, battlefield_lore, chapter_intro + complex(non-ruby)
  plus : character_quotes, stage_script, battle_situation_quotes(clean), weapon/stage inline,
         battle_system_messages(clean), ruby(clean), UI non-kana
  lite : character_quotes_b, character_banter
"""
import hashlib, json, os, sys, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
TR = os.path.join(ROOT, "work", "translation")
SP = os.path.join(TR, "splits"); os.makedirs(SP, exist_ok=True)

def load(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]

mt = load(os.path.join(TR, "bns_mt_worklist.jsonl"))
cx = load(os.path.join(TR, "bns_complex_worklist.jsonl"))
ui = [json.loads(l) for l in open(os.path.join(ROOT, "work", "ui", "eboot_ui_candidates.jsonl"), encoding="utf-8") if l.strip()]

PRO_MT = {"event_script", "character_bio", "battlefield_lore", "chapter_intro"}
PLUS_MT = {"character_quotes", "stage_script", "battle_situation_quotes", "weapon_names_inline", "stage_rules_inline", "battle_system_messages", "ruby_text"}
LITE_MT = {"character_quotes_b", "character_banter"}
ALL = PRO_MT | PLUS_MT | LITE_MT

pro, plus, lite = [], [], []
for x in mt:
    c = x["category"]
    item = {"id": x["id"], "category": c, "kind": x.get("kind", "mt"), "body": x["body"],
            "n_chars": len(x["body"]), "source": "BNS", "occurrences": x.get("occurrences", 1)}
    if c in PRO_MT: pro.append(item)
    elif c in PLUS_MT: plus.append(item)
    elif c in LITE_MT: lite.append(item)
    else: print("UNASSIGNED MT", c, x["id"])
# complex non-ruby -> pro; ruby -> separate
ruby_items, pro_cx = [], []
for x in cx:
    if not x["text"]: continue
    if x["category"] == "voice_cue_table":
        continue  # pure command tokens; not translated
    if x["category"] == "ruby_text":
        ruby_items.append(x); continue
    item = {"id": x["id"], "category": x["category"], "kind": "complex", "body": x["text"],
            "n_chars": len(x["text"]), "source": "BNS", "occurrences": 1, "original_id": x["id"]}
    pro.append(item); pro_cx.append(item)
# UI non-kana -> plus
ui_skip_kana = 0
for x in ui:
    if x.get("kana_only"): ui_skip_kana += 1; continue
    t = x["text"]
    item = {"id": "ui_" + hashlib.sha1(t.encode("utf-8")).hexdigest()[:12], "category": "ui",
            "kind": "ui", "body": t, "n_chars": len(t), "source": "EBOOT", "offset": x["offset"], "occurrences": 1}
    plus.append(item)

def write(name, items):
    p = os.path.join(SP, name)
    with open(p, "w", encoding="utf-8") as f:
        for it in items: f.write(json.dumps(it, ensure_ascii=False) + "\n")
    return p

def stat(items):
    c = collections.Counter(x["category"] for x in items)
    ch = sum(x["n_chars"] for x in items)
    # estimate 1.681*chars + 222*batches (2000-char target, approximate batches via sequential packer)
    b, n, ni = 0, 0, 0
    for x in items:
        if n and (n + x["n_chars"] > 2000 or ni >= 80): b += 1; n = 0; ni = 0
        n += x["n_chars"]; ni += 1
    if n: b += 1
    return {"items": len(items), "chars": ch, "batches": b, "est_tokens": round(1.681 * ch + 222 * b),
            "categories": dict(c)}

for name, items in [("pro.jsonl", pro), ("plus.jsonl", plus), ("lite.jsonl", lite)]:
    write(name, items)
    print(name, json.dumps(stat(items), ensure_ascii=False))

# Ruby base extraction: remove #reading# wrappers; keep #kanji# base text.
import re
def ruby_base(s):
    # pattern #reading#base# -> base; leave other text intact
    out = re.sub(r"#[^#\n]{1,20}#([^#\n]{1,10})#", r"\1", s)
    return out.replace("#", "")
ruby_out = []
for x in ruby_items:
    b = ruby_base(x["text"])
    ruby_out.append({"id": "ruby_" + hashlib.sha1(x["text"].encode("utf-8")).hexdigest()[:12],
                     "category": "ruby_text", "kind": "ruby_base", "body": b, "n_chars": len(b),
                     "source": "BNS", "orig": x["text"]})
write("ruby_base.jsonl", ruby_out)
print("ruby_base.jsonl", json.dumps(stat(ruby_out), ensure_ascii=False), "skipped_ui_kana", ui_skip_kana)

stats = {"pro": stat(pro), "plus": stat(plus), "lite": stat(lite), "ruby_base": stat(ruby_out),
         "ui_skipped_kana": ui_skip_kana}
json.dump(stats, open(os.path.join(SP, "split_stats.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
