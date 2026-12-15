#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mt_client as M, translate_worklist as T
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
key = M.load_key()
pro = [json.loads(l) for l in open(os.path.join(ROOT, "work", "translation", "splits", "pro.jsonl"), encoding="utf-8")]
ev = [x for x in pro if x["category"] == "event_script"][:12]
# mimic batch packer target 2000
batch, n = [], 0
for x in ev:
    c = len(x["body"])
    if batch and n + c > 2000: break
    batch.append(x); n += c
print("batch items", len(batch), "chars", n, "max_tokens", min(3000, max(300, int(n*1.6)+250)))
gloss = T.select_glossary(T.load_glossary(os.path.join(ROOT, "work", "translation", "glossary_r3.json")), batch, 40)
prompt, arr = T.build_prompt(batch, gloss)
print("prompt chars", len(prompt))
s = M.summarize(M.chat([{"role": "user", "content": prompt}], model="hy-mt2-pro", max_tokens=min(3000, max(300, int(n*1.6)+250)), temperature=0.1, key=key, timeout=240))
print("JSON: status", s.get("status"), "finish", s.get("finish_reason"), "usage", s.get("usage"))
c = s.get("content") or ""
print("content len", len(c), "head", repr(c[:200]), "tail", repr(c[-300:]))
a = T.parse_arr(c, len(batch)); print("parsed", a is not None)
if a:
    for x, d in zip(batch, a):
        iss, warn = T.validate(T.strip_fwspace(x["body"]), d, False)
        if iss or warn: print("  issue", x["id"], iss, warn)
# UI batch: 80 items
plus = [json.loads(l) for l in open(os.path.join(ROOT, "work", "translation", "splits", "plus.jsonl"), encoding="utf-8")]
ui = [x for x in plus if x["category"] == "ui"][:80]
gloss = T.select_glossary(T.load_glossary(os.path.join(ROOT, "work", "translation", "glossary_r3.json")), ui, 40)
prompt, arr = T.build_prompt(ui, gloss)
n = sum(len(x["body"]) for x in ui)
print("\nUI batch items", len(ui), "chars", n, "prompt chars", len(prompt), "max_tokens", min(3000, max(300, int(n*1.6)+250)))
s = M.summarize(M.chat([{"role": "user", "content": prompt}], model="hy-mt3-plus", max_tokens=min(3000, max(300, int(n*1.6)+250)), temperature=0.1, key=key, timeout=240))
print("UI: status", s.get("status"), "finish", s.get("finish_reason"), "usage", s.get("usage"))
c = s.get("content") or ""
print("UI content len", len(c), "head", repr(c[:200]), "tail", repr(c[-250:]))
a = T.parse_arr(c, len(ui)); print("UI parsed", a is not None)
if a:
    for x, d in zip(ui, a):
        iss, warn = T.validate(T.strip_fwspace(x["body"]), d, False)
        if iss or warn: print("  UI issue", x["id"], iss, warn, "|", x["body"][:40], "=>", d[:40])
