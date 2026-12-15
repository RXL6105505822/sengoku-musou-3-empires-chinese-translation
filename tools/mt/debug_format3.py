#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, os, sys, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mt_client as M, translate_worklist as T
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
key = M.load_key()
def safe(s): return (s or "").encode("unicode_escape").decode("ascii")

def sanitize_json(c):
    """Escape raw control chars inside JSON strings."""
    out = []; instr = False; esc = False
    for ch in c:
        if instr:
            if esc:
                out.append(ch); esc = False; continue
            if ch == "\\":
                out.append(ch); esc = True; continue
            if ch == '"':
                out.append(ch); instr = False; continue
            if ch == "\n": out.append("\\n"); continue
            if ch == "\r": out.append("\\r"); continue
            if ch == "\t": out.append("\\t"); continue
            out.append(ch)
        else:
            if ch == '"': instr = True
            out.append(ch)
    return "".join(out)

pro = [json.loads(l) for l in open(os.path.join(ROOT, "work", "translation", "splits", "pro.jsonl"), encoding="utf-8")]
ev = [x for x in pro if x["category"] == "event_script"]
batches = T.make_batches(ev, 2000)
b = batches[0]
print("event batch0:", len(b), "items", sum(len(x["body"]) for x in b), "chars")
gloss = T.select_glossary(T.load_glossary(os.path.join(ROOT, "work", "translation", "glossary_r3.json")), b, 40)
prompt, arr = T.build_prompt(b, gloss)
n = sum(len(x["body"]) for x in b); mt = min(3000, max(300, int(n*1.6)+250))
s = M.summarize(M.chat([{"role": "user", "content": prompt}], model="hy-mt2-pro", max_tokens=mt, temperature=0.1, key=key, timeout=240))
print("EVENT status", s.get("status"), "finish", s.get("finish_reason"), "usage", s.get("usage"), "prompt chars", len(prompt), "max_tokens", mt)
c = s.get("content") or ""
print("EVENT content len", len(c), "head", safe(c[:160]), "tail", safe(c[-160:]))
a = T.parse_arr(c, len(b)); print("EVENT parsed", a is not None)
if a is None:
    # try tolerant: extract array and escape raw control chars
    m = re.search(r"\[.*\]", c, re.S)
    if m:
        try:
            v = json.loads(sanitize_json(m.group(0)))
            print("EVENT sanitized parsed", isinstance(v, list), len(v) if isinstance(v, list) else None)
        except Exception as e:
            print("EVENT sanitize failed", e)

# UI batch0
plus = [json.loads(l) for l in open(os.path.join(ROOT, "work", "translation", "splits", "plus.jsonl"), encoding="utf-8")]
ui = [x for x in plus if x["category"] == "ui"]
ub = T.make_batches(ui, 2000)[0]
print("\nUI batch0:", len(ub), "items", sum(len(x["body"]) for x in ub), "chars")
gloss = T.select_glossary(T.load_glossary(os.path.join(ROOT, "work", "translation", "glossary_r3.json")), ub, 40)
prompt, arr = T.build_prompt(ub, gloss)
n = sum(len(x["body"]) for x in ub); mt = min(3000, max(300, int(n*1.6)+250))
s = M.summarize(M.chat([{"role": "user", "content": prompt}], model="hy-mt3-plus", max_tokens=mt, temperature=0.1, key=key, timeout=240))
print("UI status", s.get("status"), "finish", s.get("finish_reason"), "usage", s.get("usage"), "prompt chars", len(prompt), "max_tokens", mt)
c = s.get("content") or ""
print("UI content len", len(c), "head", safe(c[:200]), "tail", safe(c[-200:]))
a = T.parse_arr(c, len(ub)); print("UI parsed", a is not None)
if a is None:
    m = re.search(r"\[.*\]", c, re.S)
    if m:
        try:
            v = json.loads(sanitize_json(m.group(0)))
            print("UI sanitized parsed", isinstance(v, list), len(v) if isinstance(v, list) else None)
        except Exception as e:
            print("UI sanitize failed", e)
