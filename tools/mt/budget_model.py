#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Estimate hy-mt3-plus token budget from calibration + worklists."""
import json, math, os, sys, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
MT = os.path.join(ROOT, "work", "translation", "bns_mt_worklist.jsonl")
CX = os.path.join(ROOT, "work", "translation", "bns_complex_worklist.jsonl")
CAL = os.path.join(ROOT, "work", "mt", "calibration_summary.json")
OUT = os.path.join(ROOT, "work", "mt", "budget_estimates.json")

cal = json.load(open(CAL, encoding="utf-8"))
# Fit prompt_tokens = a + b*chars, completion_tokens = c + d*chars using category points
pts = []
for cat, v in cal["by_category"].items():
    if not v["in_chars"]: continue
    pts.append((v["in_chars"], v["prompt_tokens"] or 0, v["completion_tokens"] or 0, cat, v["n"]))
def fit(xs, ys):
    n = len(xs); mx = sum(xs)/n; my = sum(ys)/n
    b = sum((x-mx)*(y-my) for x,y in zip(xs,ys)) / max(1e-9, sum((x-mx)**2 for x in xs))
    a = my - b*mx
    return a, b
xs = [p[0] for p in pts]; ps = [p[1] for p in pts]; cs = [p[2] for p in pts]
a_p, b_p = fit(xs, ps)
a_c, b_c = fit(xs, cs)
# Also direct total-char weighted empirical ratio (small batches) for reference
emp_total = (sum(ps)+sum(cs)) / sum(xs)
print(f"fit prompt = {a_p:.1f} + {b_p:.3f}*chars; completion = {a_c:.1f} + {b_c:.3f}*chars; empirical total tok/char={emp_total:.2f}")
for p in sorted(pts, key=lambda t:-t[0]):
    print(f"  {p[3]:24s} n={p[4]:2d} chars={p[0]:4d} prompt={p[1]:4d} comp={p[2]:4d}")

mt = [json.loads(l) for l in open(MT, encoding="utf-8") if l.strip()]
cx = [json.loads(l) for l in open(CX, encoding="utf-8") if l.strip() and json.loads(l)["category"] != "voice_cue_table"]
mt_chars = sum(x["n_chars"] for x in mt)
cx_chars = sum(x["n_chars"] for x in cx)
print(f"\nMT unique {len(mt)} items / {mt_chars} chars; complex(excl voice_cue) {len(cx)} items / {cx_chars} chars")

# EBOOT UI candidates extracted by ui_calibration.py:
# 7,852 strings / 73,180 chars; non-kana 6,081 / 64,920 chars; kana-only 1,771 / 8,260 chars.
UI_ALL = 73180
UI_NON_KANA = 64920
UI_KANA = 8260
UI_RANGES = {"ui_all_chars": UI_ALL, "ui_nonkana_chars": UI_NON_KANA, "ui_kana_chars": UI_KANA}

def tokens_for(chars, items, batch_chars=2000, retry=0.10, interp=None):
    a_p0, b_p0, a_c0, b_c0 = interp or (a_p, b_p, a_c, b_c)
    req = math.ceil(chars / batch_chars)
    prompt = req * a_p0 + b_p0 * chars
    comp = req * a_c0 + b_c0 * chars
    base = prompt + comp
    return {"chars": chars, "items": items, "requests": req, "prompt": round(prompt), "completion": round(comp),
            "base": round(base), "with_retry": round(base*(1+retry)), "tok_per_char": round(base/chars, 3)}

def scenario(name, parts, batch_chars=2000, retry=0.10):
    tot = {"chars":0,"items":0,"requests":0,"prompt":0,"completion":0,"base":0,"with_retry":0,"tok_per_char":0}
    for p in parts:
        t = tokens_for(p["chars"], p["items"], batch_chars, retry)
        for k in ("chars","items","requests","prompt","completion","base","with_retry"): tot[k]+=t[k]
    tot["tok_per_char"]=round(tot["base"]/max(1,tot["chars"]),3)
    tot["scenario"]=name; tot["batch_chars"]=batch_chars; tot["retry"]=retry
    return tot

bns_mt = {"chars": mt_chars, "items": len(mt)}
bns_cx = {"chars": cx_chars, "items": len(cx)}
ui_work = {"chars": UI_NON_KANA, "items": 6081}
ui_all = {"chars": UI_ALL, "items": 7852}
scens = []
for bc in (1500, 2000, 2500):
    scens += [
        scenario(f"BNS_MT_only_b{bc}", [bns_mt], bc, 0.10),
        scenario(f"BNS_MT+complex_b{bc}", [bns_mt, bns_cx], bc, 0.10),
        scenario(f"BNS_MT+UI(nonkana)_b{bc}", [bns_mt, ui_work], bc, 0.10),
        scenario(f"BNS_MT+complex+UI(nonkana)_b{bc}", [bns_mt, bns_cx, ui_work], bc, 0.10),
        scenario(f"BNS_MT+complex+UI(all)_b{bc}", [bns_mt, bns_cx, ui_all], bc, 0.10),
    ]
print("\n=== scenarios (base = prompt+completion; with_retry=+10%) ===")
for s in scens:
    if s["batch_chars"] == 2000:
        print(f"{s['scenario']:38s} chars={s['chars']:7d} req={s['requests']:4d} base={s['base']:8,d} +10%retry={s['with_retry']:8,d} tok/char={s['tok_per_char']:.2f}")
json.dump({"fit": {"prompt_intercept": a_p, "prompt_per_char": b_p, "completion_intercept": a_c,
                    "completion_per_char": b_c, "empirical_total_per_char": emp_total},
           "inputs": {"bns_mt": bns_mt, "bns_complex": bns_cx, "ui": UI_RANGES},
           "scenarios": scens}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\nsaved", OUT)
