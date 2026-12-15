#!/usr/bin/env python3
"""Effective translation workload from archive analyst's full text_inventory.jsonl."""
import json, re, sys, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
P = r"<SM3E_ROOT>\work\bns\text_inventory.jsonl"
rows = [json.loads(l) for l in open(P, encoding="utf-8") if l.strip()]
print("rows", len(rows))
STRONG = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
TOKEN = re.compile(r"\[[A-Za-z0-9]{2,8}\]|＠[A-Za-z0-9_]+|%[sd]|[0-9０-９]+")
CTRL = re.compile(r"[\x00-\x1f]")

def residual_text(s):
    """Remove tokens/voice/ids/control/markup; return text that must actually be translated."""
    t = s.replace("#", " ")
    t = TOKEN.sub(" ", t)
    t = CTRL.sub(" ", t)
    t = t.replace("ＤＵＭＭＹ", " ").replace("DummyVoice", " ")
    return t

# global dedupe by exact text
by_text = {}
for r in rows:
    if not r["text"]:
        continue
    if r["text"] not in by_text:
        by_text[r["text"]] = r

print("unique nonempty strings", len(by_text), "unique chars(all)", sum(len(t) for t in by_text), "unique char set", len(set("".join(by_text))))
# effective = unique strings with Japanese residual
eff = {t: r for t, r in by_text.items() if STRONG.search(residual_text(t))}
print("unique strings with residual Japanese:", len(eff), "chars(text incl tokens):", sum(len(t) for t in eff), "residual chars:", sum(len(residual_text(t)) for t in eff), "unique chars:", len(set("".join(eff))))

# By category (occurrence stats and unique string stats)
cat = collections.defaultdict(lambda: {"rows": 0, "occ_chars": 0, "uniq": set(), "eff": set(), "tok_only": 0})
for r in rows:
    if not r["text"]:
        continue
    c = r["category"]
    cat[c]["rows"] += 1
    cat[c]["occ_chars"] += len(r["text"])
    cat[c]["uniq"].add(r["text"])
    if STRONG.search(residual_text(r["text"])):
        cat[c]["eff"].add(r["text"])
    else:
        cat[c]["tok_only"] += 1
print(f"\n{'category':26s} {'rows':>6s} {'occ_chars':>9s} {'uniq':>6s} {'uniq_chars':>10s} {'eff_uniq':>8s} {'eff_chars':>9s} {'tok_only':>8s}")
tot_eff = set()
for k, v in sorted(cat.items(), key=lambda kv: -kv[1]["occ_chars"]):
    uc = sum(len(t) for t in v["uniq"])
    ec = sum(len(t) for t in v["eff"])
    tot_eff |= v["eff"]
    print(f"{k:26s} {v['rows']:6d} {v['occ_chars']:9d} {len(v['uniq']):6d} {uc:10d} {len(v['eff']):8d} {ec:9d} {v['tok_only']:8d}")
print(f"\nTOTAL effective unique across categories (overlap allowed): strings={len(tot_eff)}, text_chars={sum(len(t) for t in tot_eff)}, residual_chars={sum(len(residual_text(t)) for t in tot_eff)}")

# Workload after excluding token/voice_cue table & duplicates
excl = {t for t, r in eff.items() if r["category"] == "voice_cue_table"}
eff2 = set(eff) - excl
print(f"excluding voice_cue_table: unique strings={len(eff2)}, text_chars={sum(len(t) for t in eff2)}, residual_chars={sum(len(residual_text(t)) for t in eff2)}")

# token/placeholder distribution among effective unique strings
def has_tok(t):
    return bool(re.search(r"\[[A-Za-z0-9]{2,8}\]|＠[A-Za-z0-9_]+|%[sd]", t))
def has_voice(t):
    return bool(re.search(r"＠[A-Za-z0-9_]+", t))
def has_bracket(t):
    return bool(re.search(r"\[[A-Za-z0-9]{2,8}\]", t))
def has_ctrl(t):
    return bool(CTRL.search(t))
def has_nl(t):
    return "\n" in t
for name, fn in [("voice", has_voice), ("bracket", has_bracket), ("ctrl", has_ctrl), ("newline", has_nl), ("any_token", has_tok)]:
    n = sum(1 for t in eff2 if fn(t))
    ch = sum(len(t) for t in eff2 if fn(t))
    print(f"eff2 with {name}: {n} ({n/len(eff2)*100:.1f}%) chars={ch}")

# Categories summary for report
