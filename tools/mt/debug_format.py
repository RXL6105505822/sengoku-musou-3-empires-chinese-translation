#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Debug JSON parse failures: compare JSON vs separator format on event_script/UI samples."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mt_client as M, translate_worklist as T
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
key = M.load_key()
pro = [json.loads(l) for l in open(os.path.join(ROOT, "work", "translation", "splits", "pro.jsonl"), encoding="utf-8")]
ev = [x for x in pro if x["category"] == "event_script"][:7]
gloss = T.select_glossary(T.load_glossary(os.path.join(ROOT, "work", "translation", "glossary_r3.json")), ev, 40)

# 1) JSON format
prompt, arr = T.build_prompt(ev, gloss)
s = M.summarize(M.chat([{"role": "user", "content": prompt}], model="hy-mt2-pro", max_tokens=1200, temperature=0.1, key=key, timeout=180))
print("JSON: status", s.get("status"), "finish", s.get("finish_reason"), "usage", s.get("usage"))
c = s.get("content") or ""
print("JSON len", len(c), "head", repr(c[:300]))
a = T.parse_arr(c, len(ev)); print("JSON parsed", a is not None)
if a is None:
    # try common repair: raw newlines/tabs inside strings
    print("  has raw newlines in content:", c.count("\n"), "backslash-n:", c.count("\\n"))
    print("  tail", repr(c[-300:]))

# 2) separator format
SEP = "\n<<<SEP>>>\n"
terms = "；".join(f"{x}→{y}" for x, y in gloss)
sp = ("你是日译中游戏本地化译者。将以下用 <<<SEP>>> 分隔的日文逐段翻译为简体中文。"
      "要求：1) 只输出译文，段与段之间保留完全相同的 <<<SEP>>> 分隔符（数量与顺序一致），不要解释；"
      "2) 保留原文中的换行、方括号占位符、数字与标点，不要添加原文没有的方括号；3) 术语：" + terms + "。输入：\n" + SEP.join(arr))
s2 = M.summarize(M.chat([{"role": "user", "content": sp}], model="hy-mt2-pro", max_tokens=1200, temperature=0.1, key=key, timeout=180))
print("\nSEP: status", s2.get("status"), "finish", s2.get("finish_reason"), "usage", s2.get("usage"))
c2 = s2.get("content") or ""
parts = c2.split("<<<SEP>>>")
print("SEP len", len(c2), "parts", len(parts), "expect", len(ev))
for i, p in enumerate(parts[:3]):
    print("  part", i, repr(p[:160]))
for i, x in enumerate(ev[:3]):
    src = T.strip_fwspace(x["body"]); dst = parts[i].strip() if i < len(parts) else None
    print("  validate", i, T.validate(src, dst, keep_fw=False) if dst else "no dst")
