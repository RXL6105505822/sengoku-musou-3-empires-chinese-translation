#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Summarize MT usage ledger + unlogged probes; build pilot review markdown."""
import json, os, sys, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
LEDGER = os.path.join(ROOT, "work", "mt", "usage_ledger.jsonl")
OUT = os.path.join(ROOT, "work", "mt", "usage_summary.json")
REVIEW = os.path.join(ROOT, "work", "translation", "pilot_review.md")

ledger = [json.loads(l) for l in open(LEDGER, encoding="utf-8") if l.strip()]
by_stage = collections.defaultdict(lambda: {"calls": 0, "prompt": 0, "completion": 0, "total": 0, "in_chars": 0})
tot = {"calls": 0, "prompt": 0, "completion": 0, "total": 0}
for r in ledger:
    u = r.get("usage") or {}
    st = r.get("stage", "?")
    s = by_stage[st]
    s["calls"] += 1
    s["in_chars"] += r.get("in_chars") or 0
    for k, key in (("prompt_tokens", "prompt"), ("completion_tokens", "completion"), ("total_tokens", "total")):
        v = int(u.get(k, 0) or 0); s[key] += v; tot[key] += v
    tot["calls"] += 1

# unlogged early probes
probe = json.load(open(os.path.join(ROOT, "work", "mt", "probe_models_prompts.json"), encoding="utf-8"))
p_tot = {"calls": 0, "prompt": 0, "completion": 0, "total": 0}
for r in probe:
    u = r.get("usage") or {}
    p_tot["calls"] += 1
    for k, key in (("prompt_tokens", "prompt"), ("completion_tokens", "completion"), ("total_tokens", "total")):
        p_tot[key] += int(u.get(k, 0) or 0)
smoke = {"prompt": 37, "completion": 9, "total": 46}
p_tot["smoke_single"] = smoke
summary = {
    "ledger": {"calls": tot["calls"], "prompt": tot["prompt"], "completion": tot["completion"], "total": tot["total"], "by_stage": dict(by_stage)},
    "unlogged_probes": {"probe_models_prompts": p_tot, "smoke_single": smoke,
                         "total": p_tot["total"] + smoke["total"]},
    "all_test_usage": tot["total"] + p_tot["total"] + smoke["total"],
    "note": "All figures are token usage returned by TokenHub usage fields; quota accounting may differ. Key never logged."
}
json.dump(summary, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("ledger total:", tot)
print("unlogged:", p_tot["total"] + smoke["total"])
print("ALL test usage:", summary["all_test_usage"])

# Pilot review markdown
bns = [json.loads(l) for l in open(os.path.join(ROOT, "work", "translation", "pilot_mt.jsonl"), encoding="utf-8")]
ui = [json.loads(l) for l in open(os.path.join(ROOT, "work", "translation", "pilot_ui_mt.jsonl"), encoding="utf-8")]
gl = json.load(open(os.path.join(ROOT, "work", "mt", "glossary_retry.json"), encoding="utf-8"))
lines = ["# 翻译 pilot 人工可读样例（hy-mt3-plus，2026-12-15）", "",
         f"- BNS 样例：{len(bns)} 条（{sum(len(r['src']) for r in bns)} 字符），解析成功 {sum(1 for r in bns if r['dst'] is not None)}，结构问题 {sum(1 for r in bns if r['issues'])} 条",
         f"- UI 样例：{len(ui)} 条（{sum(len(r['src']) for r in ui)} 字符），解析成功 {sum(1 for r in ui if r['dst'] is not None)}，结构问题 {sum(1 for r in ui if r['issues'])} 条",
         "- 说明：MT 初译，未人工精校；仅用于评估质量/成本，不是最终译文。", ""]
lines += ["## A. BNS 样例", ""]
sel_cats = ["event_script", "character_bio", "character_quotes", "character_quotes_b", "stage_script", "battle_situation_quotes", "character_banter", "battlefield_lore", "chapter_intro", "weapon_names_inline", "stage_rules_inline"]
for cat in sel_cats:
    xs = [r for r in bns if r["category"] == cat][:4]
    if not xs: continue
    lines += [f"### {cat}", ""]
    for r in xs:
        lines += [f"- 原文：`{r['src'].replace(chr(10), ' / ')}`",
                  f"  - 译文：`{(r['dst'] or '').replace(chr(10), ' / ')}`" + (f"　⚠️ 问题：{','.join(r['issues'])}" if r["issues"] else "")]
    lines += [""]
lines += ["## B. UI 样例", ""]
for r in ui:
    lines += [f"- [{r['kind']}] `{r['src'].replace(chr(10), ' / ')}`",
              f"  - `{(r['dst'] or '').replace(chr(10), ' / ')}`" + (f"　⚠️ 问题：{','.join(r['issues'])}" if r["issues"] else "")]
lines += ["", "## C. 术语表/重试 prompt 对问题样例的修正", ""]
for r in gl["items"]:
    lines += [f"- 原文：`{r['src'].replace(chr(10), ' / ')}`",
              f"  - 译文：`{(r['dst'] or '').replace(chr(10), ' / ')}`" + (f"　⚠️ 问题：{','.join(r['issues'])}" if r["issues"] else "")]
lines += ["", "> 完整机器可读数据：`work/translation/pilot_mt.jsonl`、`pilot_ui_mt.jsonl`、`work/mt/glossary_retry.json`。"]
open(REVIEW, "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("wrote", REVIEW, "lines", len(lines))
