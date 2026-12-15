#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Test glossary/retry prompt on problematic items (names, fullwidth spaces, hallucinated token)."""
import json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mt_client as M
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
LEDGER = os.path.join(ROOT, "work", "mt", "usage_ledger.jsonl")
OUT = os.path.join(ROOT, "work", "mt", "glossary_retry.json")
key = M.load_key()
items = [
    ("quote", "義弟がまろを置いて、寝返ったの？\n信じとうないの！\u3000悲しいの…"),
    ("quote", "お市様、お志は立派。されど無茶はされませぬよう"),
    ("chapter", "北条家の章の説明文"),
    ("banter", "まろの人質だったおりは、こーんなに小さかったの"),
    ("stage", "お味方から提案があるようですぞ！"),
    ("ui", "%sを登用しました"),
    ("quote", "信長様！\u3000蘭丸！\u3000間に合ったようだな！"),
    ("lore", "１５７０年「金ヶ崎の退き口」と呼ばれる撤退戦の舞台となった戦場。現在の福井県敦賀市にあった。朝倉討伐に出陣した織田信長は琵琶湖西岸を北上、朝倉景恒が守る金ヶ崎城を攻略した。"),
]
gloss = ("まろ→我（第一人称；按角色可作“我/咱”，禁止音译成“马罗”）；お市→阿市；お市様→阿市大人；金ヶ崎→金崎；金ヶ崎の退き口→金崎撤退战；"
         "お味方→我方；登用→录用（不要译成“启用”）；信長→信长；蘭丸→兰丸；義弟→义弟；寝返る→倒戈；天下無双→天下无双；戦国時代→战国时代")
prompt = ("你是日译中游戏本地化译者。将以下 JSON 数组中的日文逐项翻译为简体中文。要求：1) 返回同长度、同顺序的 JSON 字符串数组，只输出 JSON；"
          "2) 原文中的全角空格（　）、换行符\\n、标点、数字必须原样保留，不要删除或替换；3) 除非原文出现，禁止添加任何方括号占位符（如[PL][0256]）；"
          "4) 严格按术语表翻译：" + gloss + "。输入：\n" + json.dumps([x[1] for x in items], ensure_ascii=False))
res = M.chat([{"role": "user", "content": prompt}], model="hy-mt3-plus", max_tokens=1600, temperature=0.1, key=key, timeout=180)
s = M.summarize(res); usage = s.get("usage") or {}
rec = {"ts": time.time(), "stage": "glossary_retry", "model": "hy-mt3-plus", "n": len(items),
       "in_chars": sum(len(x[1]) for x in items), "status": s.get("status"), "usage": usage,
       "request_id": s.get("id"), "elapsed": s.get("elapsed")}
with open(LEDGER, "a", encoding="utf-8") as f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")
content = s.get("content") or ""
open(os.path.join(ROOT, "work", "mt", "glossary_retry_raw.txt"), "w", encoding="utf-8").write(content)
s2 = re.sub(r"^```(?:json)?\s*", "", content.strip()); s2 = re.sub(r"\s*```$", "", s2)
arr = None
for cand in (s2, content.strip()):
    try:
        v = json.loads(cand)
        if isinstance(v, list) and len(v) == len(items): arr = v; break
    except Exception:
        pass
if arr is None:
    m = re.search(r"\[.*\]", content, re.S)
    if m:
        try:
            v = json.loads(m.group(0))
            if isinstance(v, list) and len(v) == len(items): arr = v
        except Exception:
            pass
print("status", s.get("status"), "usage", usage, "parsed", arr is not None, "finish", s.get("finish_reason"), "raw_len", len(content))
if arr is None:
    print("RAW_ESCAPED:", content[:1200].encode("unicode_escape").decode("ascii")[:1500])
out = []
for i, (kind, src) in enumerate(items):
    dst = arr[i] if arr else None
    issues = []
    if dst is not None:
        for nm, pat in [("fullwidth_space", "\u3000"), ("newline", "\n")]:
            if src.count(pat) != dst.count(pat): issues.append(f"{nm}:{src.count(pat)}->{dst.count(pat)}")
        if len(re.findall(r"\[[^\[\]]{1,8}\]", src)) != len(re.findall(r"\[[^\[\]]{1,8}\]", dst)): issues.append("bracket_mismatch")
        if re.search(r"[\u3040-\u30ff]", dst.replace("・", "")): issues.append("has_kana")
    else:
        issues.append("parse_failed")
    out.append({"kind": kind, "src": src, "dst": dst, "issues": issues})
    print("\n", kind, issues); print(" S:", src.replace("\n", "\\n")); print(" T:", (dst or "").replace("\n", "\\n"))
json.dump({"record": rec, "parsed": arr is not None, "items": out}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\nsaved", OUT)
