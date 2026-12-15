# -*- coding: utf-8 -*-
"""Encoder/validator for in-place UI shortening (replicates R5 encode_ui.py rules)."""
import json, os, re, sys
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
M = json.load(open(os.path.join(ROOT, "work", "r5", "char_mapping_v2.json"), encoding="utf-8"))
FM = {ch: int(code) for ch, code in json.load(open(os.path.join(ROOT, "work", "r5", "font_codes.json"), encoding="utf-8"))["by_char"].items()}
C = dict(M["char_map"])
C.update(M.get("ui_reuse", {})); C.update(M.get("ui_direct", {})); C.update(M.get("ui_borrow", {})); C.update(M.get("ui_new_carrier", {}))
FW = dict(M["ascii_fullwidth"])
for k in ("・", "―"):
    C.setdefault(k, k)
RE_KEEP = re.compile(r"\[[^\]]{1,8}\]|%[-0-9.]*[sd]|＠(?:[0-9]+|DummyVoice)")
def ispua(c):
    return 0xE000 <= ord(c) <= 0xF8FF
def pua(s):
    return [c for c in s if ispua(c)]
def tokens(s):
    return [m.group(0) for m in re.finditer(r"\[[^\]]{1,8}\]|%[-0-9.]*[sd]|＠(?:[0-9]+|DummyVoice)", s)]
def enc_char(ch):
    if ispua(ch):
        return ch.encode("cp932")
    code = FM.get(ch)
    if code is not None:
        return code.to_bytes(2, "big")
    return ch.encode("cp932")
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
def is_compatible(old_text, new_text):
    """Same PUA sequence and same structural tokens (%/tags/voice) as source."""
    return pua(old_text) == pua(new_text) and tokens(old_text) == tokens(new_text)
def try_fit(old_text, old_len, cand):
    """Return bytes if cand is valid for in-place slot, else None."""
    if not is_compatible(old_text, cand):
        return None
    nb, misses = enc_dst(cand)
    if misses:
        return None
    if len(nb) > old_len:
        return None
    return nb
if __name__ == "__main__":
    rows = [json.loads(l) for l in open(os.path.join(ROOT, "work", "r5", "ui_new_strings.jsonl"), encoding="utf-8") if l.strip()]
    ok = bad = 0; bad_examples = []
    for r in rows:
        nb, miss = enc_dst(r["new_text"])
        if bytes.fromhex(r["new_bytes_hex"]) == nb and not miss:
            ok += 1
        else:
            bad += 1
            if len(bad_examples) < 8:
                bad_examples.append((r["id"], len(nb), r["new_bytes_len"], miss[:2], r["new_text"][:20]))
    print("encoder exact match:", ok, "mismatch:", bad, bad_examples)
