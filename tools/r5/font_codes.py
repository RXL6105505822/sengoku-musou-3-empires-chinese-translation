#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R5: build EBOOT font code table (0x7F7770, 3,734 BE u16) -> char->bytes map; find chars whose
canonical Python cp932 encoding is not in the font table (e.g. 誾: canonical EE8B vs table FBA7)."""
import collections, json, os, struct, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
ELF = os.path.join(ROOT, "work", "extracted", "PS3_GAME", "USRDIR", "EBOOT.elf")
data = open(ELF, "rb").read()
FONT_TABLE_OFF = 0x7F7770
N = 3734
codes = [struct.unpack_from(">H", data, FONT_TABLE_OFF + 2 * i)[0] for i in range(N)]
print("codes", len(codes), "min", hex(min(codes)), "max", hex(max(codes)), "sorted", codes == sorted(codes))
by_char = collections.defaultdict(list)
for c in codes:
    try:
        ch = c.to_bytes(2, "big").decode("cp932")
    except Exception:
        continue
    by_char[ch].append(c)
print("unique chars", len(by_char), "multi-code chars", sum(1 for v in by_char.values() if len(v) > 1))
# chars in slot_of vs table
cov = json.load(open(os.path.join(ROOT, "work", "font", "coverage_report.json"), encoding="utf-8"))
slot_of = cov["slot_of"]
in_table = set(by_char)
print("slot_of", len(slot_of), "slot_of - table", len(set(slot_of) - in_table), "table - slot_of", len(in_table - set(slot_of)))
print("table-only sample", list(in_table - set(slot_of))[:20])
# find chars where canonical differs / not in table
def canon(ch):
    try: return ch.encode("cp932")
    except Exception: return None
canon_bad = []; diff = []
for ch in in_table:
    b = canon(ch)
    if b is None:
        canon_bad.append((ch, [hex(x) for x in by_char[ch]]))
    elif len(b) == 2 and int.from_bytes(b, "big") not in by_char[ch]:
        diff.append((ch, b.hex(), [hex(x) for x in by_char[ch]]))
print("canonical None", canon_bad[:10], "diff", len(diff), diff[:20])
# scan BNS new strings and UI new strings for chars whose canonical not in font table
def bad_chars(texts):
    out = collections.Counter(); rows = collections.defaultdict(list)
    for label, s in texts:
        for ch in s:
            if 0x20 <= ord(ch) < 0x7f or ch in "\n\r\t": continue
            if 0xE000 <= ord(ch) <= 0xF8FF: continue
            if ch not in in_table:
                continue
            b = canon(ch)
            if b is None or (len(b) == 2 and int.from_bytes(b, "big") not in by_char[ch]):
                out[ch] += 1
                if len(rows[ch]) < 6: rows[ch].append(label)
    return out, rows
bns = [json.loads(l) for l in open(os.path.join(ROOT, "work", "r4", "strings.jsonl"), encoding="utf-8") if l.strip()]
tt = [(f"bns:{r['entry']}:{r['abs']}", r["new"]) for r in bns if r["changed"] and not r["ruby"]]
o, rows = bad_chars(tt); print("BNS bad chars", dict(o), {k: rows[k][:3] for k in o})
ui = [json.loads(l) for l in open(os.path.join(ROOT, "work", "r5", "ui_new_strings.jsonl"), encoding="utf-8") if l.strip()]
tt = [(r["id"], r["new_text"]) for r in ui]
o2, rows2 = bad_chars(tt); print("UI bad chars", dict(o2), {k: rows2[k][:3] for k in o2})
# save map (char -> primary code bytes)
out = {"table_offset": hex(FONT_TABLE_OFF), "count": N, "by_char": {ch: v[0] for ch, v in by_char.items()},
       "multi": {ch: v for ch, v in by_char.items() if len(v) > 1},
       "canonical_diff": [{"char": c, "canon": b, "table": t} for c, b, t in diff]}
json.dump(out, open(os.path.join(ROOT, "work", "r5", "font_codes.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
