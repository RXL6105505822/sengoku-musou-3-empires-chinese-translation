#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Second large-batch calibration: long items ~2,000 chars."""
import json, os, re, sys, time, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mt_client as M
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
LEDGER = os.path.join(ROOT, "work", "mt", "usage_ledger.jsonl")
OUT = os.path.join(ROOT, "work", "mt", "large_batch2.json")
MT = os.path.join(ROOT, "work", "translation", "bns_mt_worklist.jsonl")
key = M.load_key()
mt = [json.loads(l) for l in open(MT, encoding="utf-8")]
pool = []
for cat, lo, hi in [("event_script", 110, 300), ("character_bio", 80, 200), ("battle_situation_quotes", 80, 160), ("battlefield_lore", 150, 400), ("stage_script", 50, 120), ("character_quotes", 40, 100)]:
    xs = [x for x in mt if x["category"] == cat and lo <= x["n_chars"] <= hi]
    xs.sort(key=lambda x: -x["n_chars"])
    pool += xs[:10]
# greedy mix: take longest items, cap at 2050
pool.sort(key=lambda x: -x["n_chars"])
big = []; tot = 0
for x in pool:
    if tot + x["n_chars"] > 2050 and big: continue
    big.append(x); tot += x["n_chars"]
    if tot >= 1950: break
print("items", len(big), "chars", tot, collections.Counter(x["category"] for x in big))
prompt = ("你是日译中游戏本地化译者。将以下 JSON 数组中的日文逐项翻译为简体中文。"
          "要求：1) 返回同长度、同顺序的 JSON 字符串数组，只输出 JSON；2) 保留所有方括号占位符、换行符\\n、全角空格、标点与数字；"
          "3) 术语统一：織田信長→织田信长，豊臣秀吉→丰臣秀吉，徳川家康→德川家康，武田信玄→武田信玄，上杉謙信→上杉谦信，真田幸村→真田幸村，石田三成→石田三成，天下無双→天下无双，戦国時代→战国时代。输入：\n"
          + json.dumps([x["body"] for x in big], ensure_ascii=False))
t0 = time.time()
res = M.chat([{"role": "user", "content": prompt}], model="hy-mt3-plus", max_tokens=2500, temperature=0.1, key=key, timeout=300)
s = M.summarize(res); usage = s.get("usage") or {}
rec = {"ts": time.time(), "stage": "large_batch2", "model": "hy-mt3-plus", "n": len(big), "in_chars": tot,
       "status": s.get("status"), "usage": usage, "request_id": s.get("id"), "elapsed": s.get("elapsed"), "max_tokens": 2500}
with open(LEDGER, "a", encoding="utf-8") as f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")
content = s.get("content") or ""
s2 = re.sub(r"^```(?:json)?\s*", "", content.strip()); s2 = re.sub(r"\s*```$", "", s2)
try:
    arr = json.loads(s2)
    if not (isinstance(arr, list) and len(arr) == len(big)): arr = None
except Exception:
    arr = None
print("status", s.get("status"), "usage", usage, "parsed", arr is not None, "finish", s.get("finish_reason"), "elapsed", s.get("elapsed"))
if arr:
    for i, x in enumerate(big):
        tr = arr[i]
        nl_s, nl_t = x["body"].count("\n"), tr.count("\n")
        br_s, br_t = len(re.findall(r"\[[^\[\]]{1,8}\]", x["body"])), len(re.findall(r"\[[^\[\]]{1,8}\]", tr))
        if nl_s != nl_t or br_s != br_t:
            print("ISSUE", x["category"], "nl", nl_s, nl_t, "br", br_s, br_t, "|", tr[:100])
    print("sample translation:", big[0]["category"], "|", arr[0][:150])
out = {"record": rec, "parsed": arr is not None,
       "items": [{"id": x["id"], "category": x["category"], "src": x["body"], "dst": arr[i] if arr else None} for i, x in enumerate(big)]}
json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("saved", OUT)
