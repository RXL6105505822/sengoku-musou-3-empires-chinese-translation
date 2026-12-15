#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R4 BNS builder: generic gap-preserving container tree parse/serialize, inline equal-length,
text-pack leaf replacement, TOC rebuild, verification. No original files modified."""
import collections, json, os, re, struct, sys, time
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
sys.path.insert(0, os.path.join(ROOT, "tools", "bns"))
sys.path.insert(0, os.path.join(ROOT, "tools", "r4"))
import bns_text as BT
from bns_common import parse_toc
import encoding as E

BNS = os.path.join(ROOT, "work", "extracted", "PS3_GAME", "USRDIR", "LINKDATA_PS3.BNS")
RUBY_ENTRIES = set(range(1466, 1495))
LOGICAL_ENTRIES = {8} | set(range(1594, 2002))

class Node:
    __slots__ = ("kind", "raw", "tail", "text", "abs", "logical", "children", "gaps", "trailing", "flagical")
    def __init__(self, kind):
        self.kind = kind; self.raw = b""; self.tail = b""; self.text = ""; self.abs = 0; self.logical = False
        self.children = []; self.gaps = []; self.trailing = b""; self.flagical = False

def parse_entry(data, entry_off, logical_entry):
    """Return (node, ok) where ok means container tree parsed; raw entries return binary node."""
    pairs = BT.try_parse_container(data)
    if pairs is None:
        n = Node("binary"); n.raw = data; n.abs = entry_off; return n, False
    return _parse_container(data, 0, entry_off, logical_entry), True

def _parse_container(seg, base, entry_off, logical_entry):
    pairs = BT.try_parse_container(seg)
    n = Node("container"); n.abs = entry_off + base
    cnt = len(pairs)
    last_phys = 4 + 8 * cnt
    # children physical spans: for each child determine physical end
    parsed = []
    for k, (o, s) in enumerate(pairs):
        ch = seg[o:o + s]
        if BT.try_parse_container(ch) is not None:
            child = _parse_container(ch, base + o, entry_off, logical_entry)
            phys_end = o + len(ch)
            parsed.append((o, s, child, phys_end))
        else:
            nul = ch.find(b"\x00")
            is_leaf = False; leaf_tail = b""
            if len(ch) == 1 and ch[0] == 0:
                is_leaf = True
            elif nul > 0 and BT.is_text_bytes(ch[:nul]):
                if nul + 1 == len(ch) or logical_entry:
                    is_leaf = True
                elif all(b == 0 for b in ch[nul + 1:]):
                    is_leaf = True; leaf_tail = ch[nul + 1:]
            if is_leaf:
                child = Node("leaf")
                child.abs = entry_off + base + o
                child.raw = ch[:nul + 1]
                child.tail = leaf_tail
                child.text = ch[:nul].decode("cp932")
                child.logical = logical_entry
                phys_end = o + nul + 1
                child.flagical = s  # original pair size
                parsed.append((o, s, child, phys_end))
            else:
                child = Node("binary"); child.raw = ch; child.abs = entry_off + base + o
                phys_end = o + s
                parsed.append((o, s, child, phys_end))
    # gaps between physical end and next child start (if positive); trailing after last physical end
    gaps = []
    nxt = 4 + 8 * cnt
    for k, (o, s, child, phys_end) in enumerate(parsed):
        # gap before this child from previous physical end (stored after previous)
        if k == 0:
            # prefix should be none (first offset == header end)
            if o > nxt:
                n.gaps_prefix = seg[nxt:o] if False else None
        next_off = parsed[k + 1][0] if k + 1 < len(parsed) else len(seg)
        if next_off >= phys_end:
            gaps.append(seg[phys_end:next_off])
        else:
            gaps.append(b"")
        n.children.append(child)
    n.gaps = gaps
    n.trailing = b""
    return n

def serialize(node, repl):
    """repl: abs_offset -> new cp932 bytes (without NUL)."""
    if node.kind == "binary":
        return node.raw, len(node.raw)
    if node.kind == "leaf":
        if node.abs in repl:
            tb = repl[node.abs]
            newtext = tb.decode("cp932")
            b = tb + b"\x00"
            lf = newtext.count("\n")
        else:
            b = node.raw
            if node.tail:
                b = b + node.tail
            lf = node.text.count("\n")
        psize = len(b) + (lf if node.logical else 0)
        return b, psize
    # container
    cnt = len(node.children)
    body = bytearray(4 + 8 * cnt)
    struct.pack_into(">I", body, 0, cnt)
    off = 4 + 8 * cnt
    for k, child in enumerate(node.children):
        cb, psize = serialize(child, repl)
        struct.pack_into(">II", body, 4 + 8 * k, off, psize)
        body += cb
        off += len(cb)
        g = node.gaps[k] if k < len(node.gaps) else b""
        if g:
            body += g; off += len(g)
    # trailing zero padding: recompute? preserve original trailing length? store trailing
    if getattr(node, "trailing", b""):
        body += node.trailing
    return bytes(body), len(body)

def count_nodes(node):
    if node.kind == "container":
        c = 1
        for ch in node.children: c += count_nodes(ch)
        return c
    return 1

def test_roundtrip():
    toc = parse_toc(BNS)
    ok = bad = raw_n = 0; bad_list = []
    with open(BNS, "rb") as f:
        for e in toc["entries"]:
            i = e["index"]
            if i in RUBY_ENTRIES:
                raw_n += 1; continue
            f.seek(e["offset"]); d = f.read(e["size"])
            node, isc = parse_entry(d, e["offset"], i in LOGICAL_ENTRIES)
            if not isc:
                raw_n += 1; continue
            out, _ = serialize(node, {})
            if out == d:
                ok += 1
            else:
                bad += 1
                if len(bad_list) < 10:
                    bad_list.append((i, len(d), len(out), next((k for k in range(min(len(d), len(out))) if d[k] != out[k]), None)))
    print("roundtrip container ok", ok, "bad", bad, "raw/ruby", raw_n, "bad_list", bad_list)
    return ok, bad

if __name__ == "__main__":
    test_roundtrip()
