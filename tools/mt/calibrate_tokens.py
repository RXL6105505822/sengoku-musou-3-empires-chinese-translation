#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Token calibration + quality pilot for hy-mt3-plus on BNS MT worklist.

Samples are deterministic, grouped by category; JSON-array batch format is used
so that token overhead and per-category ratios can be measured. Results are
written to work/translation/pilot_mt.jsonl and work/mt/calibration_summary.json.
"""
import json, os, re, sys, time, hashlib, random, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mt_client as M

ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
MT_JSONL = os.path.join(ROOT, "work", "translation", "bns_mt_worklist.jsonl")
OUT_JSONL = os.path.join(ROOT, "work", "translation", "pilot_mt.jsonl")
OUT_SUM = os.path.join(ROOT, "work", "mt", "calibration_summary.json")
LEDGER = os.path.join(ROOT, "work", "mt", "usage_ledger.jsonl")
MODEL = "hy-mt3-plus"
RNG = random.Random(20261215)

# Minimal glossary for the pilot (pairs use Japanese original -> Simplified Chinese).
GLOSSARY = [
    ("織田信長", "织田信长"), ("豊臣秀吉", "丰臣秀吉"), ("徳川家康", "德川家康"),
    ("武田信玄", "武田信玄"), ("上杉謙信", "上杉谦信"), ("真田幸村", "真田幸村"),
    ("石田三成", "石田三成"), ("天下無双", "天下无双"), ("戦国時代", "战国时代"),
]

SAMPLE_N = {
    "event_script": 10, "character_bio": 8, "character_quotes_b": 12,
    "character_quotes": 12, "stage_script": 10, "battle_situation_quotes": 8,
    "character_banter": 8, "battlefield_lore": 3, "chapter_intro": 2,
    "weapon_names_inline": 4, "stage_rules_inline": 3,
}
MAX_CHARS = {
    "event_script": 260, "character_bio": 160, "character_quotes_b": 80,
    "character_quotes": 80, "stage_script": 90, "battle_situation_quotes": 110,
    "character_banter": 80, "battlefield_lore": 220, "chapter_intro": 40,
    "weapon_names_inline": 20, "stage_rules_inline": 30,
}

def load_ledger():
    if not os.path.exists(LEDGER):
        return
    for l in open(LEDGER, encoding="utf-8"):
        if l.strip():
            try: yield json.loads(l)
            except Exception: pass

def append_ledger(rec):
    with open(LEDGER, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")

def strip_glossary_pairs(text):
    """Avoid translating glossary entries themselves in sample."""
    return text

def pick_samples(items):
    by = collections.defaultdict(list)
    for x in items:
        by[x["category"]].append(x)
    out = []
    for cat, n in SAMPLE_N.items():
        pool = [x for x in by.get(cat, []) if 2 <= len(x["body"]) <= MAX_CHARS.get(cat, 9999)]
        RNG.shuffle(pool)
        # prefer diverse: shortest+near target; deterministic
        picked = pool[:n]
        out.extend(picked)
    return out

def build_prompt(batch):
    pairs = "；".join(f"{a}→{b}" for a, b in GLOSSARY)
    arr = [x["body"] for x in batch]
    return ("你是日译中游戏本地化译者。将以下 JSON 数组中的日文逐项翻译为简体中文。"
            "要求：1) 返回同长度、同顺序的 JSON 字符串数组；2) 只翻译字符串内容，不要输出解释；"
            "3) 必须保留所有方括号占位符（如[PL][0256]、[AG][0000]）、换行符\\n、全角空格、标点格式与数字；"
            "4) 人名/地名等术语统一：\n" + pairs + "\n"
            "输入：\n" + json.dumps(arr, ensure_ascii=False))

def parse_json_array(content, n):
    s = content.strip()
    # strip code fences if any
    s2 = re.sub(r"^```(?:json)?\s*", "", s)
    s2 = re.sub(r"\s*```$", "", s2)
    for cand in (s2, s):
        try:
            v = json.loads(cand)
            if isinstance(v, list) and len(v) == n and all(isinstance(x, str) for x in v):
                return v
        except Exception:
            pass
    return None

def checks(src, dst):
    """Return list of structural issues."""
    issues = []
    def cnt(s, pat): return len(re.findall(pat, s))
    for name, pat in [("bracket", r"\[[^\[\]]{1,8}\]"), ("newline", r"\n"), ("fullwidth_space", "\u3000")]:
        if cnt(src, pat) != cnt(dst, pat):
            issues.append(f"{name}:{cnt(src,pat)}->{cnt(dst,pat)}")
    if re.search(r"[\u3040-\u30ff]", dst):
        issues.append("has_kana")
    if len(dst) > len(src) * 2.2 + 10:
        issues.append(f"too_long:{len(src)}->{len(dst)}")
    return issues

def main():
    items = [json.loads(l) for l in open(MT_JSONL, encoding="utf-8") if l.strip()]
    by_cat = collections.defaultdict(list)
    for x in items:
        by_cat[x["category"]].append(x)
    samples = pick_samples(items)
    key = M.load_key()
    results = []
    call_records = []
    print("samples:", len(samples), "chars:", sum(len(x["body"]) for x in samples))
    # process category by category for per-category token ratios
    cats = []
    for x in samples:
        if x["category"] not in cats: cats.append(x["category"])
    for cat in cats:
        batch = [x for x in samples if x["category"] == cat]
        prompt = build_prompt(batch)
        max_tokens = min(2000, max(300, int(sum(len(x["body"]) for x in batch) * 2.0) + 100))
        res = M.chat([{"role": "user", "content": prompt}], model=MODEL, max_tokens=max_tokens,
                     temperature=0.1, key=key, timeout=180)
        s = M.summarize(res)
        usage = s.get("usage") or {}
        rec = {"ts": time.time(), "stage": "calibration", "model": MODEL, "category": cat,
               "n": len(batch), "in_chars": sum(len(x["body"]) for x in batch),
               "status": s.get("status"), "usage": usage, "request_id": s.get("id"),
               "elapsed": s.get("elapsed"), "max_tokens": max_tokens}
        append_ledger(rec); call_records.append(rec)
        content = s.get("content") or ""
        parsed = parse_json_array(content, len(batch))
        print(f"{cat}: status={s.get('status')} n={len(batch)} in_chars={rec['in_chars']} usage={usage} parsed={parsed is not None} finish={s.get('finish_reason')}")
        for i, x in enumerate(batch):
            if parsed is not None:
                tr = parsed[i]
                issues = checks(x["body"], tr)
                err = None
            else:
                tr = None; issues = ["parse_failed"]; err = content[:1000]
            results.append({"id": x["id"], "category": cat, "kind": x["kind"], "src": x["body"],
                            "dst": tr, "issues": issues, "parse_error": err,
                            "usage_batch": usage, "batch_n": len(batch),
                            "in_chars_batch": rec["in_chars"]})
        time.sleep(0.6)
    # write outputs
    with open(OUT_JSONL, "w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    total_usage = collections.Counter()
    for r in call_records:
        u = r.get("usage") or {}
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            total_usage[k] += int(u.get(k, 0) or 0)
    summary = {"model": MODEL, "n_samples": len(samples), "sample_chars": sum(len(x["body"]) for x in samples),
               "n_calls": len(call_records), "total_usage": dict(total_usage),
               "calls": call_records,
               "parse_ok": sum(1 for r in results if r["dst"] is not None),
               "parse_fail": sum(1 for r in results if r["dst"] is None),
               "issue_items": sum(1 for r in results if r["issues"]),
               "issue_counter": dict(collections.Counter(i.split(':')[0] for r in results for i in r["issues"])),
               "by_category": {}}
    for cat in cats:
        rs = [r for r in results if r["category"] == cat]
        in_chars = sum(len(r["src"]) for r in rs)
        call = next(c for c in call_records if c["category"] == cat)
        u = call.get("usage") or {}
        summary["by_category"][cat] = {
            "n": len(rs), "in_chars": in_chars,
            "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens"),
            "total_tokens": u.get("total_tokens"),
            "prompt_per_char": (u.get("prompt_tokens") or 0) / in_chars if in_chars else None,
            "completion_per_char": (u.get("completion_tokens") or 0) / in_chars if in_chars else None,
            "total_per_char": (u.get("total_tokens") or 0) / in_chars if in_chars else None,
            "issue_items": sum(1 for r in rs if r["issues"]),
        }
    json.dump(summary, open(OUT_SUM, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n== SUMMARY ==")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("calls", "by_category")}, ensure_ascii=False, indent=1))
    print("by_category:")
    for cat, v in summary["by_category"].items():
        print(f"  {cat:24s} n={v['n']:3d} chars={v['in_chars']:5d} prompt={v['prompt_tokens']} completion={v['completion_tokens']} total={v['total_tokens']} tok/char={v['total_per_char']:.2f} issues={v['issue_items']}")

if __name__ == "__main__":
    main()
