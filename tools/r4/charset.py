#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build charset/protection data for R4 mapping & atlas."""
import collections, json, os, re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
def load(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
INV = load(os.path.join(ROOT, "work", "bns", "text_inventory.jsonl"))
TR = load(os.path.join(ROOT, "work", "translation", "translations", "bns_translated.jsonl"))
COV = json.load(open(os.path.join(ROOT, "work", "font", "coverage_report.json"), encoding="utf-8"))
FONT = set(COV["slot_of"]); SLOT = COV["slot_of"]
BORROW = {}
for k in ("borrow_map", "borrow_st", "borrow_jp"):
    BORROW.update(COV["common_3500"][k])
RE_SPK = re.compile(r"^\[[0-9]{4}\]"); RE_VOICE_END = re.compile(r"＠(?:[0-9]+|DummyVoice)$")
CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
def route(t):
    body = t; spk = None; voice = None
    m = RE_SPK.match(body)
    if m: spk = m.group(0); body = body[len(spk):]
    lead = 0
    while body.startswith("\r"): body = body[1:]; lead += 1
    m = RE_VOICE_END.search(body)
    if m: voice = m.group(0); body = body[:m.start()]
    trail = 0
    while body.endswith("\r"): body = body[:-1]; trail += 1
    return body, (spk or "") + "\r" * lead, "\r" * trail + (voice or "")
body_map = {}; cx_map = {}
for r in TR:
    if r.get("category") == "ruby_text": continue
    if r["id"].startswith("bns_mt_"): body_map[r["src"]] = r["dst"]
    elif r["id"].startswith("bns_cx_"): cx_map[r["src"]] = r["dst"]
changed_chars = collections.Counter(); all_chars = collections.Counter(); fixed_chars = collections.Counter()
ascii_counts = collections.Counter(); changed_rows = 0; fixed_rows = 0
for r in INV:
    t = r["text"]
    if not t: continue
    body, pre, suf = route(t)
    nt = t; ch = False
    if r["category"] != "ruby_text" and body in body_map:
        nt = pre + CTRL.sub("", body_map[body]) + suf; ch = True
    elif r["category"] != "ruby_text" and t in cx_map:
        nt = CTRL.sub("", cx_map[t]); ch = True
    if ch:
        changed_rows += 1
        for c in nt:
            if not (0x20 <= ord(c) < 0x7f) and c not in "\n\r\t":
                changed_chars[c] += 1
    else:
        fixed_rows += 1
        for c in nt:
            if not (0x20 <= ord(c) < 0x7f) and c not in "\n\r\t":
                fixed_chars[c] += 1
    for c in nt:
        if 0x20 <= ord(c) < 0x7f: ascii_counts[c] += 1
        elif c not in "\n\r\t": all_chars[c] += 1
print("changed rows", changed_rows, "fixed rows", fixed_rows, "changed chars", len(changed_chars), "fixed chars", len(fixed_chars), "all", len(all_chars))
direct = sorted(c for c in changed_chars if c in FONT)
borrow = sorted(c for c in changed_chars if c not in FONT and c in BORROW and BORROW[c] in FONT)
missing = sorted(c for c in changed_chars if c not in FONT and not (c in BORROW and BORROW[c] in FONT))
print("direct", len(direct), "borrow", len(borrow), "missing", len(missing))
print("missing:", "".join(missing))
# fullwidth mapping for ASCII
FW = {}
fw_missing = []
for c in sorted(ascii_counts):
    if c == " ": fw = "\u3000"
    else:
        code = ord(c) + 0xFEE0
        fw = chr(code) if 0xFF01 <= code <= 0xFF5E else None
    if fw and fw in FONT: FW[c] = fw
    else: fw_missing.append(c)
print("ascii used", "".join(sorted(ascii_counts)), "fullwidth ok", len(FW), "missing", fw_missing)
# punctuation candidates
for ch in missing:
    if ch in "·—":
        cand = []
        for x in "・･―─‐－ー—–·•":
            if x in FONT: cand.append(x)
        print("punct cand", repr(ch), cand, "slot", {x: SLOT[x] for x in cand})
# protected: all new-string chars (direct + borrow targets + fixed chars + punctuation targets + ascii fullwidth) + symbols in font needed? include all chars in new strings
protected_chars = set(c for c in all_chars if c in FONT) | set(BORROW[c] for c in changed_chars if c not in FONT and c in BORROW and BORROW[c] in FONT)
print("protected (new full-string chars in font):", len(protected_chars))
spare = sorted(c for c in FONT if c not in protected_chars)
print("spare slots (font chars not in new strings):", len(spare))
print("carrier needed (missing)", len(missing), "spare", len(spare), "fits", len(missing) <= len(spare))
# Save
json.dump({"changed_rows": changed_rows, "fixed_rows": fixed_rows,
           "changed_chars": dict(changed_chars), "fixed_chars": dict(fixed_chars),
           "all_chars": dict(all_chars), "direct": direct, "borrow": borrow, "missing": missing,
           "borrow_map": {c: BORROW[c] for c in borrow},
           "ascii_counts": dict(ascii_counts), "ascii_fullwidth": FW, "ascii_fullwidth_missing": fw_missing,
           "protected_font_chars": sorted(protected_chars), "spare_font_chars": spare,
           "punct_missing": [c for c in missing if c in "·—"]},
          open(os.path.join(ROOT, "work", "r4", "charset.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
