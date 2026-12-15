#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Encode translated BNS strings into cp932 target bytes (direct/borrow/carrier/fullwidth)."""
import json, os, re, sys
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
RE_TAG = re.compile(r"\[[^\[\]]{1,8}\]")
RE_VOICE = re.compile(r"＠(?:[0-9]+|DummyVoice)")
_FONT_CODES = None

def load_font_codes(path=None):
    """EBOOT font code table (char -> 2-byte cp932 code). Used so chars whose canonical
    Python cp932 code is not in the game font table (e.g. 誾 canonical EE8B, table FBA7)
    are encoded with the table code."""
    global _FONT_CODES
    if path is None:
        path = os.path.join(ROOT, "work", "r5", "font_codes.json")
    if not os.path.exists(path):
        _FONT_CODES = {}
        return _FONT_CODES
    d = json.load(open(path, encoding="utf-8"))
    _FONT_CODES = {ch: int(code) for ch, code in d["by_char"].items()}
    return _FONT_CODES

def load_mapping(path=None):
    path = path or os.path.join(ROOT, "work", "r4", "char_mapping.json")
    d = json.load(open(path, encoding="utf-8"))
    char_map = d.get("char_map") or d.get("mapping") or {}
    ascii_fw = d.get("ascii_fullwidth") or {}
    punct = d.get("punct") or {}
    for k, v in punct.items(): char_map.setdefault(k, v)
    return char_map, ascii_fw

def map_text(text, char_map, ascii_fw, keep_ascii=False, allow_unmapped=False):
    """Map translated text to target cp932 chars; preserve [tags], ＠voice, controls/newlines."""
    out = []; i = 0; n = len(text); missing = []
    while i < n:
        ch = text[i]
        if ch == "[":
            m = RE_TAG.match(text, i)
            if m:
                out.append(m.group(0)); i = m.end(); continue
        if ch == "＠":
            m = RE_VOICE.match(text, i)
            if m:
                out.append(m.group(0)); i = m.end(); continue
        if ch in "\n\r\t\x0c\x10\x0f\x12":
            out.append(ch); i += 1; continue
        o = ord(ch)
        if 0x20 <= o < 0x7f:
            if keep_ascii:
                out.append(ch)
            elif ch in ascii_fw:
                out.append(ascii_fw[ch])
            elif ch == " ":
                out.append("\u3000")
            else:
                out.append(ch)
            i += 1; continue
        tgt = char_map.get(ch)
        if tgt is None:
            if allow_unmapped:
                out.append(ch)
            else:
                missing.append(ch)
        else:
            out.append(tgt)
        i += 1
    return "".join(out), missing

def enc(s):
    fm = _FONT_CODES if _FONT_CODES is not None else load_font_codes()
    if not fm:
        return s.encode("cp932", "strict")
    out = bytearray()
    for ch in s:
        o = ord(ch)
        if o < 0x80 or ch in "\n\r\t\x0c\x10\x0f\x12":
            out.append(o)
        else:
            code = fm.get(ch)
            if code is not None:
                out += code.to_bytes(2, "big")
            else:
                out += ch.encode("cp932", "strict")
    return bytes(out)

def map_for_textpack(text, char_map, ascii_fw):
    mapped, missing = map_text(text, char_map, ascii_fw, keep_ascii=False)
    if missing:
        raise KeyError("unmapped chars: " + "".join(sorted(set(missing))))
    return mapped

def map_for_inline(text, char_map, ascii_fw, target_byte_len):
    """Return cp932 bytes exactly target_byte_len (pad with fullwidth space / keep source if too long)."""
    for keep_ascii in (False, True):
        mapped, missing = map_text(text, char_map, ascii_fw, keep_ascii=keep_ascii)
        if missing:
            continue
        try:
            b = enc(mapped)
        except UnicodeEncodeError:
            continue
        if len(b) == target_byte_len:
            return b, "exact" if not keep_ascii else "exact_ascii"
        if len(b) < target_byte_len:
            diff = target_byte_len - len(b)
            pad = "\u3000" * (diff // 2) + (" " if diff % 2 else "")
            bb = enc(mapped + pad)
            if len(bb) == target_byte_len:
                return bb, "padded_ascii" if keep_ascii else "padded"
    return None, "too_long_or_unmapped"
