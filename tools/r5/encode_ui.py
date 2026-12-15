#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R5: encode fixed UI translations to cp932 bytes with mapping v2; emit work/r5/ui_new_strings.jsonl.
Rules:
- Keep PUA (U+E000..U+F8FF) raw (cp932 user-defined area) -- already repaired to match source.
- Keep tags `[...]` (1-8 chars), printf tokens `%[-0-9.]*[sd]`, `＠...`, newlines/tabs raw ASCII.
- Map other ASCII display chars to fullwidth (mapping_v2.ascii_fullwidth); non-ASCII via total map.
- Validate: PUA multiset/order preserved; tags/%token sequences preserved; no mapping misses; encode cp932 strict.
"""
import collections, json, os, re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
INV = {r["id"]: r for r in (json.loads(l) for l in open(os.path.join(ROOT, "work", "ui", "eboot_ui_inventory.jsonl"), encoding="utf-8") if l.strip())}
TR = {r["id"]: r for r in (json.loads(l) for l in open(os.path.join(ROOT, "work", "translation", "translations", "ui_formal_translated.jsonl"), encoding="utf-8") if l.strip())}
FIX = json.load(open(os.path.join(ROOT, "work", "r5", "ui_dst_pua_fixed.json"), encoding="utf-8"))["dst"]
M = json.load(open(os.path.join(ROOT, "work", "r5", "char_mapping_v2.json"), encoding="utf-8"))
FM = {ch: int(code) for ch, code in json.load(open(os.path.join(ROOT, "work", "r5", "font_codes.json"), encoding="utf-8"))["by_char"].items()}
# total char map for UI: BNS R4 char_map + UI additions
C = dict(M["char_map"])
C.update(M.get("ui_reuse", {})); C.update(M.get("ui_direct", {})); C.update(M.get("ui_borrow", {})); C.update(M.get("ui_new_carrier", {}))
FW = dict(M["ascii_fullwidth"])
for k in ("・", "―"):
    C.setdefault(k, k)
RE_KEEP = re.compile(r"\[[^\]]{1,8}\]|%[-0-9.]*[sd]|＠(?:[0-9]+|DummyVoice)")
def ispua(c): return 0xE000 <= ord(c) <= 0xF8FF
def pua(s): return [c for c in s if ispua(c)]
def enc_char(ch):
    """Encode one display char: PUA raw user-area; non-ASCII prefer EBOOT font-table code
    (e.g. 誾 -> FBA7, not canonical EE8B); fallback canonical cp932."""
    if ispua(ch):
        return ch.encode("cp932")
    code = FM.get(ch)
    if code is not None:
        return code.to_bytes(2, "big")
    return ch.encode("cp932")
def enc_plain(s):
    """Encode original/plain text (tags/%/ASCII/controls raw; non-ASCII via font map)."""
    out = []
    for ch in s:
        if 0x20 <= ord(ch) < 0x7f or ch in "\n\r\t":
            out.append(ch.encode("ascii"))
        else:
            out.append(enc_char(ch))
    return b"".join(out)
def tokens(s):
    return [m.group(0) for m in re.finditer(r"\[[^\]]{1,8}\]|%[-0-9.]*[sd]|＠(?:[0-9]+|DummyVoice)", s)]
def enc_dst(s):
    out = []; i = 0; misses = []
    while i < len(s):
        ch = s[i]
        if ispua(ch):
            out.append(enc_char(ch)); i += 1; continue
        m = RE_KEEP.match(s, i)
        if m:
            out.append(m.group(0).encode("ascii")); i = m.end(); continue
        if ch in "\n\r\t":
            out.append(ch.encode("ascii")); i += 1; continue
        if 0x20 <= ord(ch) < 0x7f:
            fw = FW.get(ch)
            if fw is None:
                misses.append((ch, "ascii-no-fw")); i += 1; continue
            out.append(enc_char(fw)); i += 1; continue
        tgt = C.get(ch)
        if tgt is None:
            misses.append((ch, "unmapped")); i += 1; continue
        out.append(enc_char(tgt)); i += 1
    return b"".join(out), misses
rows = []; errs = []; total_old = 0; total_new = 0
for i, r in INV.items():
    if not (r.get("translatable") and i in TR and TR[i].get("dst")): continue
    src = r["text"]; dst = FIX.get(i, TR[i]["dst"])
    # audit tokens/PUA
    if pua(src) != pua(dst): errs.append((i, "pua", pua(src), pua(dst)))
    if tokens(src) != tokens(dst): errs.append((i, "tokens", tokens(src), tokens(dst)))
    nb, miss = enc_dst(dst)
    if miss: errs.append((i, "enc", miss[:4], dst[:60]))
    old = enc_plain(src)
    rows.append({"id": i, "offset": r["offset"], "va": r["va"], "class": r["class"], "subclass": r.get("subclass"),
                 "align8": r.get("align8"), "pad_nuls": r.get("pad_nuls"),
                 "old_text": src, "new_text": dst, "old_bytes_len": len(old), "new_bytes_len": len(nb),
                 "old_bytes_hex": old.hex(), "new_bytes_hex": nb.hex()})
    total_old += len(old); total_new += len(nb)
print("encoded rows", len(rows), "errors", len(errs), "old bytes", total_old, "new bytes", total_new, "delta", total_new - total_old)
for e in errs[:10]: print("ERR", e[0], e[1], str(e[2])[:160], str(e[3])[:120])
if errs: sys.exit(1)
outp = os.path.join(ROOT, "work", "r5", "ui_new_strings.jsonl")
with open(outp, "w", encoding="utf-8") as f:
    for row in rows: f.write(json.dumps(row, ensure_ascii=False) + "\n")
print("wrote", outp, os.path.getsize(outp))
