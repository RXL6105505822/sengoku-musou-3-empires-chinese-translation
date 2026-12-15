#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extract EBOOT UI candidates + token/quality calibration for UI strings."""
import json, os, re, sys, time, collections, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mt_client as M

ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
EBOOT = os.path.join(ROOT, "work", "extracted", "PS3_GAME", "USRDIR", "EBOOT.elf")
UI_DIR = os.path.join(ROOT, "work", "ui"); os.makedirs(UI_DIR, exist_ok=True)
OUT_CAND = os.path.join(UI_DIR, "eboot_ui_candidates.jsonl")
OUT_PILOT = os.path.join(ROOT, "work", "translation", "pilot_ui_mt.jsonl")
OUT_SUM = os.path.join(ROOT, "work", "mt", "ui_calibration_summary.json")
LEDGER = os.path.join(ROOT, "work", "mt", "usage_ledger.jsonl")
REGION = (0x5e0000, 0x650000)

def vp(a, b): return (0x81 <= a <= 0x9F or 0xE0 <= a <= 0xEF) and 0x40 <= b <= 0xFC and b != 0x7F

def extract():
    d = open(EBOOT, "rb").read()
    runs = []
    i = 0; n = len(d); a, b = REGION
    i = a
    while i < b:
        c = d[i]
        if c == 0 or not (0x20 <= c < 0x7F or 0x81 <= c <= 0x9F or 0xA1 <= c <= 0xDF or 0xE0 <= c <= 0xEF or c in (0x0A, 0x0D, 0x09)):
            i += 1; continue
        j = i; ok = True
        while j < b:
            c = d[j]
            if c == 0: break
            if 0x20 <= c < 0x7F or c in (0x0A, 0x0D, 0x09) or 0xA1 <= c <= 0xDF: j += 1; continue
            if 0x81 <= c <= 0x9F or 0xE0 <= c <= 0xEF:
                if j + 1 < b and vp(c, d[j + 1]): j += 2; continue
            ok = False; break
        if ok and j - i >= 4:
            raw = d[i:j]
            try: s = raw.decode("cp932")
            except UnicodeDecodeError: s = None
            if s is not None:
                jp = sum(1 for ch in s if 0x3040 <= ord(ch) <= 0x30FF or 0x4E00 <= ord(ch) <= 0x9FFF)
                printable = sum(1 for ch in s if 0x20 <= ord(ch) <= 0x7E or 0x3000 <= ord(ch) <= 0x9FFF or 0xFF00 <= ord(ch) <= 0xFFEF)
                if jp >= 1 and printable / len(s) >= 0.8:
                    runs.append((i, s)); i = j + 1; continue
        i = max(j, i + 1)
    # dedupe by text, keep first offset
    uniq = {}
    for off, s in runs:
        uniq.setdefault(s, off)
    return sorted([(off, s) for s, off in uniq.items()])

def is_kana_only(s):
    return bool(re.fullmatch(r"[\u3040-\u30ffー・\s]+", s))

def main():
    allr = extract()
    cand = [{"offset": off, "text": s, "chars": len(s), "kana_only": is_kana_only(s)} for off, s in allr]
    with open(OUT_CAND, "w", encoding="utf-8") as f:
        for x in cand: f.write(json.dumps(x, ensure_ascii=False) + "\n")
    nonkana = [x for x in cand if not x["kana_only"]]
    kana = [x for x in cand if x["kana_only"]]
    print("UI candidates:", len(cand), "chars:", sum(x["chars"] for x in cand), "non-kana:", len(nonkana), sum(x["chars"] for x in nonkana), "kana-only:", len(kana), sum(x["chars"] for x in kana))

    # pick samples
    by_kind = collections.defaultdict(list)
    for x in nonkana:
        s = x["text"]
        if "%s" in s or "%d" in s: by_kind["pct"].append(x)
        elif "[ss]" in s or "[/]" in s: by_kind["ss"].append(x)
        elif len(s) >= 40: by_kind["long"].append(x)
        elif 4 <= len(s) <= 14 and not any(ch.isdigit() for ch in s): by_kind["short"].append(x)
    samples = []
    for kind, n in [("pct", 10), ("ss", 10), ("long", 10), ("short", 10)]:
        pool = sorted(by_kind[kind], key=lambda x: (x["chars"], x["offset"]))
        pick = pool[:n]
        for x in pick: x = dict(x); x["kind"] = kind; samples.append(x)
    # dedupe by text
    seen = set(); samples = [x for x in samples if not (x["text"] in seen or seen.add(x["text"]))]
    print("sample kinds:", collections.Counter(x["kind"] for x in samples), "chars:", sum(x["chars"] for x in samples))

    key = M.load_key()
    prompt = ("你是日译中游戏本地化译者。将以下 JSON 数组中的日文 UI/系统/教程文案逐项翻译为简体中文。"
              "要求：1) 返回同长度、同顺序的 JSON 字符串数组，只输出 JSON；2) 保留所有 %s、%d 占位符（数量与顺序）、[ss] 与 [/] 标记、换行符\\n、全角空格、标点与数字；"
              "3) 术语：無双演武→无双演武，戦史演武→战史演武，争覇演武→争霸演武，武将→武将，領地→领地，出陣→出阵，設定→设置，保存→保存，ロード→读取，チュートリアル→教程，事典→事典，戦国史→战国史；"
              "4) 简洁自然，适合游戏 UI。输入：\n" + json.dumps([x["text"] for x in samples], ensure_ascii=False))
    # Split into 2 requests to stay well under 8k context and test batching
    results = []
    calls = []
    batch_sizes = [20, 20] if len(samples) > 20 else [len(samples)]
    pos = 0
    for bi, bs in enumerate(batch_sizes):
        batch = samples[pos:pos+bs]; pos += bs
        if not batch: continue
        p = prompt.replace(json.dumps([x["text"] for x in samples], ensure_ascii=False), json.dumps([x["text"] for x in batch], ensure_ascii=False))
        res = M.chat([{"role": "user", "content": p}], model="hy-mt3-plus", max_tokens=1800, temperature=0.1, key=key, timeout=180)
        s = M.summarize(res); usage = s.get("usage") or {}
        rec = {"ts": time.time(), "stage": "ui_calibration", "model": "hy-mt3-plus", "batch": bi, "n": len(batch),
               "in_chars": sum(x["chars"] for x in batch), "status": s.get("status"), "usage": usage,
               "request_id": s.get("id"), "elapsed": s.get("elapsed")}
        with open(LEDGER, "a", encoding="utf-8") as f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        calls.append(rec)
        content = s.get("content") or ""
        s2 = re.sub(r"^```(?:json)?\s*", "", content.strip()); s2 = re.sub(r"\s*```$", "", s2)
        try:
            arr = json.loads(s2)
            if not (isinstance(arr, list) and len(arr) == len(batch)): arr = None
        except Exception:
            arr = None
        print(f"batch {bi}: status={s.get('status')} n={len(batch)} chars={rec['in_chars']} usage={usage} parsed={arr is not None}")
        for i, x in enumerate(batch):
            tr = arr[i] if arr is not None else None
            issues = []
            if tr is None:
                issues.append("parse_failed")
            else:
                for nm, pat in [("pct_s", r"%s"), ("pct_d", r"%d"), ("pct_any", r"%[sd]"), ("ss_open", r"\[ss\]"), ("ss_close", r"\[/\]"), ("newline", r"\n"), ("fullwidth_space", "\u3000")]:
                    if len(re.findall(pat, x["text"])) != len(re.findall(pat, tr)):
                        issues.append(f"{nm}:{len(re.findall(pat,x['text']))}->{len(re.findall(pat,tr))}")
                # order of %s/%d placeholders
                if re.findall(r"%[sd]", x["text"]) != re.findall(r"%[sd]", tr):
                    issues.append("pct_order")
                if re.search(r"[\u3040-\u30ff]", tr): issues.append("has_kana")
            results.append({"id": "ui_" + hashlib.sha1(x["text"].encode("utf-8")).hexdigest()[:10], "kind": x["kind"],
                            "offset": x["offset"], "src": x["text"], "dst": tr, "issues": issues})
        time.sleep(0.6)
    with open(OUT_PILOT, "w", encoding="utf-8") as f:
        for r in results: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    total_usage = collections.Counter()
    for c in calls:
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            total_usage[k] += int((c.get("usage") or {}).get(k, 0) or 0)
    total_chars = sum(x["chars"] for x in samples)
    summary = {"n_samples": len(samples), "sample_chars": total_chars, "n_calls": len(calls),
               "total_usage": dict(total_usage), "tok_per_char": (total_usage["total_tokens"] / total_chars if total_chars else None),
               "parse_ok": sum(1 for r in results if r["dst"] is not None), "issue_items": sum(1 for r in results if r["issues"]),
               "issue_counter": dict(collections.Counter(i.split(':')[0] for r in results for i in r["issues"])),
               "calls": calls, "candidates": {"total": len(cand), "chars": sum(x["chars"] for x in cand),
                                               "nonkana": len(nonkana), "nonkana_chars": sum(x["chars"] for x in nonkana),
                                               "kana_only": len(kana), "kana_chars": sum(x["chars"] for x in kana)}}
    json.dump(summary, open(OUT_SUM, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n== UI SUMMARY ==")
    print(json.dumps({k: v for k, v in summary.items() if k != "calls"}, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
