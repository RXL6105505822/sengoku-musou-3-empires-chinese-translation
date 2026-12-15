#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R4 analysis: reconstruct translated BNS strings, audit controls/lengths, char coverage."""
import collections, json, os, re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
os.makedirs(os.path.join(ROOT, "work", "r4"), exist_ok=True)
def load(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
INV = load(os.path.join(ROOT, "work", "bns", "text_inventory.jsonl"))
TR = load(os.path.join(ROOT, "work", "translation", "translations", "bns_translated.jsonl"))
COV = json.load(open(os.path.join(ROOT, "work", "font", "coverage_report.json"), encoding="utf-8"))
FONT = set(COV["slot_of"])
BORROW = {}
for k in ("borrow_map", "borrow_st", "borrow_jp"):
    BORROW.update(COV["common_3500"][k])

RE_SPK = re.compile(r"^\[[0-9]{4}\]")
RE_VOICE_END = re.compile(r"＠(?:[0-9]+|DummyVoice)$")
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
    prefix = (spk or "") + "\r" * lead
    suffix = "\r" * trail + (voice or "")
    assert prefix + body + suffix == t, (prefix, body, suffix, t)
    return body, prefix, suffix

body_map = {}; cx_map = {}; ruby_n = 0
for r in TR:
    if r.get("category") == "ruby_text":
        ruby_n += 1; continue
    if r["id"].startswith("bns_mt_"):
        body_map[r["src"]] = r["dst"]
    elif r["id"].startswith("bns_cx_"):
        cx_map[r["src"]] = r["dst"]
print("maps: mt bodies", len(body_map), "complex", len(cx_map), "ruby rows skipped", ruby_n)

unchanged = changed = 0
cat_changed = collections.Counter()
ctrl_mismatch = []
nl_mismatch = 0
new_rows = []
ctrl_re = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
for r in INV:
    t = r["text"]
    if not t:
        continue
    body, prefix, suffix = route(t)
    nt = t
    kind = None
    if body in body_map and not (r["category"] == "ruby_text"):
        nt = prefix + body_map[body] + suffix; kind = "mt"
    elif t in cx_map and not (r["category"] == "ruby_text"):
        nt = cx_map[t]; kind = "cx"
    if nt != t:
        changed += 1; cat_changed[r["category"]] += 1
    else:
        unchanged += 1
    # control / newline audit for changed
    if nt != t:
        cs, cd = ctrl_re.findall(t), ctrl_re.findall(nt)
        if len(cs) != len(cd):
            ctrl_mismatch.append({"category": r["category"], "entry": r["entry"], "path": r["path"],
                                  "src_ctrl": [hex(ord(x)) for x in cs], "dst_ctrl": [hex(ord(x)) for x in cd],
                                  "src": t[:120], "dst": nt[:120]})
        if t.count("\n") != nt.count("\n"):
            nl_mismatch += 1
    new_rows.append({"entry": r["entry"], "path": r["path"], "category": r["category"],
                     "abs": r["abs_offset"], "old_len": len(t.encode("cp932", "replace")) if False else len(t),
                     "old": t, "new": nt, "kind": kind})
print("inventory text rows", len(new_rows), "changed", changed, "unchanged", unchanged)
print("changed by cat", dict(cat_changed))
print("control mismatches", len(ctrl_mismatch), "newline mismatches", nl_mismatch)
for x in ctrl_mismatch[:10]:
    print("  CTRL", x["category"], x["src_ctrl"], "->", x["dst_ctrl"], "|", x["src"][:60].replace("\n", " / "))

# byte estimates: original cp932 len vs translated target length (assuming non-ascii 2B, ASCII 1B for now)
def elen(s):
    return sum(1 if ord(c) < 0x80 else 2 for c in s)
old_total = sum(elen(x["old"]) for x in new_rows)
new_total = sum(elen(x["new"]) for x in new_rows)
longer = sum(1 for x in new_rows if elen(x["new"]) > elen(x["old"]))
shorter = sum(1 for x in new_rows if elen(x["new"]) < elen(x["old"]))
equal = len(new_rows) - longer - shorter
print("byte est old", old_total, "new", new_total, "delta", new_total - old_total, "longer", longer, "shorter", shorter, "equal", equal)

# char coverage of new strings
allchars = collections.Counter()
for x in new_rows:
    if x["new"] != x["old"]:
        for c in x["new"]:
            allchars[c] += 1
ascii_set = {c for c in allchars if 0x20 <= ord(c) < 0x7f}
nonascii = [c for c in allchars if not (0x20 <= ord(c) < 0x7f) and c not in "\n\r\t\x0c\x10"]
direct = [c for c in nonascii if c in FONT]
borrow_ok = [c for c in nonascii if c not in FONT and c in BORROW and BORROW[c] in FONT]
carrier = [c for c in nonascii if c not in FONT and not (c in BORROW and BORROW[c] in FONT)]
print("unique chars in changed dst: total", len(allchars), "ascii", len(ascii_set), "nonascii", len(nonascii),
      "direct", len(direct), "borrow", len(borrow_ok), "carrier", len(carrier))
print("carrier chars:", "".join(sorted(carrier))[:400])
print("rare nonascii not in font and not borrow, count", len(carrier))
# ASCII chars used
print("ascii chars:", "".join(sorted(ascii_set)))
# punctuation / missing symbols
for c in ["·", "—", "“", "”", "‘", "’", "…", "～", "－", "•", "×", "→", "←", "★", "☆"]:
    if c in allchars:
        print("punct", repr(c), "count", allchars[c], "in_font", c in FONT, "borrow", BORROW.get(c))

# per-entry size estimate delta (using elen)
entry_old = collections.Counter(); entry_new = collections.Counter()
for x in INV:
    pass
for r in INV:
    t = r["text"]
    if not t: continue
    body, prefix, suffix = route(t)
    nt = t
    if body in body_map and r["category"] != "ruby_text": nt = prefix + body_map[body] + suffix
    elif t in cx_map and r["category"] != "ruby_text": nt = cx_map[t]
    entry_old[r["entry"]] += elen(t); entry_new[r["entry"]] += elen(nt)
deltas = [(e, entry_new[e] - entry_old[e]) for e in entry_old]
deltas.sort(key=lambda x: x[1])
print("entries with text", len(deltas), "total delta", sum(d for _, d in deltas))
print("top +delta:", deltas[-10:])
print("top -delta:", deltas[:10])
json.dump({"changed": changed, "unchanged": unchanged, "cat_changed": dict(cat_changed),
           "control_mismatch": ctrl_mismatch[:200], "control_mismatch_count": len(ctrl_mismatch),
           "nl_mismatch": nl_mismatch, "old_est": old_total, "new_est": new_total,
           "chars": {"ascii": sorted(ascii_set), "direct": sorted(direct), "borrow": sorted(borrow_ok), "carrier": sorted(carrier),
                     "counts": dict(allchars)},
           "entry_deltas": deltas}, open(os.path.join(ROOT, "work", "r4", "analysis.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
