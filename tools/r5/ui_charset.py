#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R5: compute combined BNS+UI character requirements / protection / carrier budget / EBOOT pool estimate."""
import collections, json, os, re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
os.makedirs(os.path.join(ROOT, "work", "r5"), exist_ok=True)
def load(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
INV = load(os.path.join(ROOT, "work", "ui", "eboot_ui_inventory.jsonl"))
UITR = {r["id"]: r for r in load(os.path.join(ROOT, "work", "translation", "translations", "ui_formal_translated.jsonl"))}
COV = json.load(open(os.path.join(ROOT, "work", "font", "coverage_report.json"), encoding="utf-8"))
FONT = set(COV["slot_of"])
R4M = json.load(open(os.path.join(ROOT, "work", "r4", "char_mapping.json"), encoding="utf-8"))
R4MAP = R4M["char_map"]; R4CAR = set(R4M["carrier"].values()); R4PROT = set(R4M["protected_chars"])
BORROW = {}
for k in ("borrow_map", "borrow_st", "borrow_jp"):
    BORROW.update(COV["common_3500"][k])

ui_dst_chars = collections.Counter(); ui_src_chars = collections.Counter()
pua_dst = collections.Counter(); pua_rows = 0; pua_mismatch = []
untrans_chars = collections.Counter()
trans_rows = []; untrans_rows = []
for r in INV:
    tr = UITR.get(r["id"])
    if r.get("translatable") and tr and tr.get("dst"):
        trans_rows.append((r, tr)); 
        for c in tr["dst"]:
            if 0xE000 <= ord(c) <= 0xF8FF: pua_dst[c] += 1
            elif not (0x20 <= ord(c) < 0x7f) and c not in "\n\r\t": ui_dst_chars[c] += 1
        sa = [c for c in r["text"] if 0xE000 <= ord(c) <= 0xF8FF]
        da = [c for c in tr["dst"] if 0xE000 <= ord(c) <= 0xF8FF]
        if sa or da:
            pua_rows += 1
            if sa != da: pua_mismatch.append((r["id"], "".join(sa).encode("unicode_escape").decode(), "".join(da).encode("unicode_escape").decode()))
        for c in r.get("text", ""):
            if not (0x20 <= ord(c) < 0x7f) and c not in "\n\r\t": ui_src_chars[c] += 1
    else:
        untrans_rows.append(r)
        for c in r.get("text", ""):
            if not (0x20 <= ord(c) < 0x7f) and c not in "\n\r\t": untrans_chars[c] += 1
print("translated UI rows", len(trans_rows), "untranslated rows", len(untrans_rows))
print("UI dst unique nonascii", len(ui_dst_chars), "untranslated UI chars", len(untrans_chars))
print("PUA: rows", pua_rows, "dst pua chars", len(pua_dst), "mismatch rows", len(pua_mismatch), pua_mismatch[:8])
# classify UI dst
reuse = [c for c in ui_dst_chars if c in R4MAP]
punct = [c for c in ui_dst_chars if c not in R4MAP and c in "·—"]
direct = [c for c in ui_dst_chars if c not in R4MAP and c not in "·—" and c in FONT]
borrow = [c for c in ui_dst_chars if c not in R4MAP and c not in FONT and c in BORROW and BORROW[c] in FONT]
newcar = [c for c in ui_dst_chars if c not in R4MAP and c not in FONT and not (c in BORROW and BORROW[c] in FONT) and c not in "·—"]
print("UI dst: reuse R4map", len(reuse), "direct", len(direct), "borrow", len(borrow), "punct", len(punct), "new carrier", len(newcar))
print("new carrier chars:", "".join(sorted(newcar)))
# fullwidth targets needed for UI translated text (outside tags/%tokens)
FW = {}
for c, n in ui_dst_chars.items():
    pass
ascii_counts = collections.Counter()
RE_KEEP = re.compile(r"\[[^\]]{1,8}\]|%[-0-9.]*[sd]|＠(?:[0-9]+|DummyVoice)")
for r, tr in trans_rows:
    s = tr["dst"]
    # remove kept tokens/control before counting ascii
    s2 = RE_KEEP.sub("", s)
    for c in s2:
        if 0x20 <= ord(c) < 0x7f: ascii_counts[c] += 1
for c in ascii_counts:
    if c == " ": fw = "\u3000"
    else:
        code = ord(c) + 0xFEE0; fw = chr(code) if 0xFF01 <= code <= 0xFF5E else None
    if fw and fw in FONT: FW[c] = fw
print("UI text ascii counts", "".join(sorted(ascii_counts)), "fw mapped", len(FW), "missing", [c for c in ascii_counts if c not in FW])
# combined protect v2
protect_ui_untrans = set(c for c in untrans_chars if c in FONT)
direct_targets = set(direct)
borrow_targets = set(BORROW[c] for c in borrow)
protect = set(R4PROT) | protect_ui_untrans | set(R4MAP.get(c) for c in reuse if c in R4MAP) | direct_targets | borrow_targets | {"・", "―"} | set(FW.values())
# R4PROT already includes R4 direct/borrow targets and BNS new chars; ensure all R4 char_map targets protected
for c in R4MAP.values():
    if c in FONT: protect.add(c)
spare = set(FONT) - protect - R4CAR
print("protect_v2", len(protect), "R4 carriers", len(R4CAR), "spare_v2", len(spare), "need new carriers", len(newcar), "fits", len(newcar) <= len(spare))
print("spare by kind:", collections.Counter(("hanzi" if 0x4e00 <= ord(c) <= 0x9fff else "other") for c in spare))
# estimate EBOOT pool bytes
def elen(s): return len(s.encode("cp932", "replace"))
old_trans_bytes = sum(elen(r["text"]) for r, tr in trans_rows)
new_trans_bytes = 0
for r, tr in trans_rows:
    s = tr["dst"]
    # approximate: non-ascii 2B, tags/%tokens ASCII 1B, other ASCII mapped fullwidth 2B, newlines 1B
    out = []; i = 0
    while i < len(s):
        ch = s[i]
        if ch == "[":
            m = re.match(r"\[[^\]]{1,8}\]", s[i:])
            if m: out.append(m.group(0)); i += len(m.group(0)); continue
        if ch == "%":
            m = re.match(r"%[-0-9.]*[sd]", s[i:])
            if m: out.append(m.group(0)); i += len(m.group(0)); continue
        if ch == "＠":
            m = re.match(r"＠(?:[0-9]+|DummyVoice)", s[i:])
            if m: out.append(m.group(0)); i += len(m.group(0)); continue
        if ch in "\n\r\t": out.append(ch); i += 1; continue
        if 0x20 <= ord(ch) < 0x7f:
            out.append(FW.get(ch, ch)); i += 1; continue
        out.append(ch); i += 1
    new_trans_bytes += elen("".join(out))
old_nontrans = sum(elen(r["text"]) for r in untrans_rows)
all_old = sum(elen(r["text"]) for r in INV)
print("EBOOT: old translatable bytes", old_trans_bytes, "new translatable est", new_trans_bytes, "delta", new_trans_bytes - old_trans_bytes)
print("old untranslated bytes", old_nontrans, "old total", all_old, "est new total", all_old - old_trans_bytes + new_trans_bytes)
# pool region size from R3
print("pool region 0x5fa430..0x64a74b =", 0x64a74b - 0x5fa430)
out = {"translated_rows": len(trans_rows), "untranslated_rows": len(untrans_rows),
       "ui_dst_chars": dict(ui_dst_chars), "untrans_chars": dict(untrans_chars),
       "reuse": reuse, "direct": direct, "borrow": {c: BORROW[c] for c in borrow}, "punct": punct,
       "new_carrier": newcar, "ascii_counts": dict(ascii_counts), "ascii_fullwidth": FW,
       "protect_count": len(protect), "spare_v2": sorted(spare), "spare_count": len(spare),
       "r4_carriers": sorted(R4CAR), "r4_protected": sorted(R4PROT),
       "pua_dst": {("%04X" % ord(c)): n for c, n in pua_dst.items()}, "pua_rows": pua_rows, "pua_mismatch": pua_mismatch,
       "old_trans_bytes": old_trans_bytes, "new_trans_bytes_est": new_trans_bytes,
       "old_ui_total_bytes": all_old}
json.dump(out, open(os.path.join(ROOT, "work", "r5", "ui_charset.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
