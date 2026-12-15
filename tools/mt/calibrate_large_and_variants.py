#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Large-batch calibration (2k chars) + small comparison of plus/pro/lite models."""
import json, os, re, sys, time, hashlib, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mt_client as M
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
LEDGER = os.path.join(ROOT, "work", "mt", "usage_ledger.jsonl")
OUT = os.path.join(ROOT, "work", "mt", "large_and_variants.json")
MT = os.path.join(ROOT, "work", "translation", "bns_mt_worklist.jsonl")
UI = os.path.join(ROOT, "work", "ui", "eboot_ui_candidates.jsonl")
key = M.load_key()

def log(rec):
    with open(LEDGER, "a", encoding="utf-8") as f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")

def parse_arr(content, n):
    s = re.sub(r"^```(?:json)?\s*", "", (content or "").strip()); s = re.sub(r"\s*```$", "", s)
    try:
        v = json.loads(s)
        return v if isinstance(v, list) and len(v) == n and all(isinstance(x, str) for x in v) else None
    except Exception:
        return None

def main():
    mt = [json.loads(l) for l in open(MT, encoding="utf-8")]
    by = collections.defaultdict(list)
    for x in mt: by[x["category"]].append(x)
    # Large BNS batch: mix event + bio + quotes, target ~2000 chars
    big = []
    for cat, lim in [("event_script", 12), ("character_bio", 6), ("character_quotes", 10), ("character_quotes_b", 10), ("stage_script", 8)]:
        big += sorted(by[cat], key=lambda x: (x["n_chars"], x["id"]))[:lim]
    # grow until ~2000 chars
    big2 = []; tot = 0
    for x in big:
        if tot + x["n_chars"] > 2050 and big2: continue
        big2.append(x); tot += x["n_chars"]
        if tot >= 1950: break
    print("large batch items", len(big2), "chars", tot)
    prompt = ("你是日译中游戏本地化译者。将以下 JSON 数组中的日文逐项翻译为简体中文。"
              "要求：1) 返回同长度、同顺序的 JSON 字符串数组，只输出 JSON；2) 保留所有方括号占位符、换行符\\n、全角空格、标点与数字；"
              "3) 术语统一：織田信長→织田信长，豊臣秀吉→丰臣秀吉，徳川家康→德川家康，武田信玄→武田信玄，上杉謙信→上杉谦信，真田幸村→真田幸村，石田三成→石田三成，天下無双→天下无双，戦国時代→战国时代。输入：\n"
              + json.dumps([x["body"] for x in big2], ensure_ascii=False))
    res = M.chat([{"role": "user", "content": prompt}], model="hy-mt3-plus", max_tokens=2000, temperature=0.1, key=key, timeout=240)
    s = M.summarize(res); usage = s.get("usage") or {}
    arr = parse_arr(s.get("content"), len(big2))
    rec = {"ts": time.time(), "stage": "large_batch", "model": "hy-mt3-plus", "n": len(big2), "in_chars": tot,
           "status": s.get("status"), "usage": usage, "request_id": s.get("id"), "elapsed": s.get("elapsed")}
    log(rec)
    print("large: status", s.get("status"), "usage", usage, "parsed", arr is not None, "finish", s.get("finish_reason"), "elapsed", s.get("elapsed"))
    out = {"large_batch": {"record": rec, "parsed": arr is not None,
                            "items": [{"id": x["id"], "category": x["category"], "src": x["body"],
                                       "dst": arr[i] if arr else None} for i, x in enumerate(big2)]}}
    # Compare models on a small mixed set
    small = []
    for cat, n in [("character_bio", 2), ("character_quotes", 2), ("character_quotes_b", 2), ("event_script", 2), ("stage_script", 2)]:
        small += sorted(by[cat], key=lambda x: (abs(x["n_chars"] - 80), x["id"]))[:n]
    print("small compare items", len(small), "chars", sum(len(x["body"]) for x in small))
    small_prompt = ("将以下 JSON 数组中的日文逐项翻译为简体中文；返回同长度 JSON 字符串数组，只输出 JSON；保留所有方括号占位符、换行符\\n、全角空格与格式。输入：\n"
                    + json.dumps([x["body"] for x in small], ensure_ascii=False))
    out["compare"] = {}
    for model in ["hy-mt3-plus", "hy-mt2-pro", "hy-mt2-lite"]:
        r = M.chat([{"role": "user", "content": small_prompt}], model=model, max_tokens=1200, temperature=0.1, key=key, timeout=180)
        ss = M.summarize(r); u = ss.get("usage") or {}
        aa = parse_arr(ss.get("content"), len(small))
        rr = {"ts": time.time(), "stage": "model_compare", "model": model, "n": len(small),
              "in_chars": sum(len(x["body"]) for x in small), "status": ss.get("status"), "usage": u,
              "request_id": ss.get("id"), "elapsed": ss.get("elapsed")}
        log(rr)
        print(model, "status", ss.get("status"), "usage", u, "parsed", aa is not None, "elapsed", ss.get("elapsed"))
        out["compare"][model] = {"record": rr, "parsed": aa is not None,
                                  "items": [{"id": x["id"], "src": x["body"], "dst": aa[i] if aa else None} for i, x in enumerate(small)]}
        time.sleep(0.5)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved", OUT)

if __name__ == "__main__":
    main()
