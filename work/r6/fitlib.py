# -*- coding: utf-8 -*-
"""In-place fit encoder (ASCII kept 1-byte like original strings) + validation."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shorten_lib import C, RE_KEEP, ispua, enc_char, pua, tokens, ROOT
from try_shorten import phrase_reduce, punct_reduce

def enc_fit(s):
    out = []; i = 0; miss = []
    while i < len(s):
        ch = s[i]
        if ispua(ch):
            out.append(enc_char(ch)); i += 1; continue
        m = RE_KEEP.match(s, i)
        if m:
            out.append(m.group(0).encode('ascii')); i = m.end(); continue
        if ch in '\n\r\t' or 0x20 <= ord(ch) < 0x7f:
            out.append(ch.encode('ascii')); i += 1; continue
        tgt = C.get(ch)
        if tgt is None:
            miss.append(ch); i += 1; continue
        out.append(enc_char(tgt)); i += 1
    return b''.join(out), miss

def fit(old_text, budget, cand):
    if pua(old_text) != pua(cand) or tokens(old_text) != tokens(cand):
        return None
    b, m = enc_fit(cand)
    if m or len(b) > budget:
        return None
    return b

def auto_candidates(old, new, budget):
    """Gentle candidates only (no ugly truncation): as-is, punct, phrase, phrase_iter."""
    out = []
    stages = [("asis", new)]
    c = punct_reduce(new); stages.append(("punct", c))
    p = punct_reduce(phrase_reduce(new)); stages.append(("phrase", p))
    c2 = p
    for _ in range(8):
        c3 = punct_reduce(phrase_reduce(c2))
        if c3 == c2:
            break
        c2 = c3
    stages.append(("phrase_iter", c2))
    for tag, cand in stages:
        out.append((tag, cand))
    return out
