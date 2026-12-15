#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Dump raw structure of specific entries."""
import sys, os, json, struct
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
BNS = os.path.join(ROOT, "work", "extracted", "PS3_GAME", "USRDIR", "LINKDATA_PS3.BNS")
sys.path.insert(0, os.path.join(ROOT, "tools", "bns"))
import bns_text as B
toc = B.parse_toc(BNS); E = toc["entries"]
f = open(BNS, "rb")

def try_container(seg):
    n = len(seg)
    if n < 12: return None
    c = struct.unpack(">I", seg[:4])[0]
    if c < 1 or c > 5000 or 4 + 8 * c > n: return None
    pairs = [struct.unpack(">II", seg[4+8*k:12+8*k]) for k in range(c)]
    if pairs[0][0] != 4 + 8 * c: return None
    offs = [p[0] for p in pairs]
    if any(offs[k] > offs[k+1] for k in range(c-1)): return None
    if offs[-1] > n: return None
    for o, s in pairs:
        if o + s > n + 64: return None
        if o == n and s != 0: return None
    return pairs

def dump(seg, depth=0, path="", maxdepth=6, maxleaves=8, show_bytes=24):
    ind = "  " * depth
    pairs = try_container(seg) if depth < maxdepth else None
    if pairs is not None:
        n = len(seg)
        print(f"{ind}C path={path or '-'} len={n} count={len(pairs)} hdr={4+8*len(pairs)}")
        for k, (o, s) in enumerate(pairs):
            child = seg[o:min(o+s, n)]
            ov = "" if o+s <= n else f" OVERFLOW={o+s-n}"
            gap = ""
            if k > 0:
                pe = pairs[k-1][0] + pairs[k-1][1]
                if o != pe: gap = f" gap_from_prev={o-pe}"
            if s == 0:
                print(f"{ind}  [{k}] off={o} size=0 (EMPTY)")
                continue
            # leaf preview
            end = child.find(b"\x00") if len(child) else -1
            raw = child if end < 0 else child[:end]
            extra = b"" if end < 0 else child[end+1:]
            txt = None
            try:
                t = raw.decode("cp932")
                if (raw == b"" and len(child) == 1) or B.is_text_bytes(raw):
                    txt = t
            except UnicodeDecodeError:
                pass
            if txt is not None:
                print(f"{ind}  [{k}] off={o} size={s} LEAFLEN={len(child)} nul_at={end} extra={len(extra)} text={txt[:50]!r} extrahex={extra[:16].hex() if 0 < len(extra) <= 16 else ('len'+str(len(extra)) if extra else '')}")
            else:
                sub = try_container(child) if depth < maxdepth else None
                if sub is not None:
                    dump(child, depth+1, path+f".{k}", maxdepth, maxleaves, show_bytes)
                else:
                    print(f"{ind}  [{k}] off={o} size={s} BIN head={child[:show_bytes].hex()}{ov}{gap}")
        if 4+8*len(pairs) + sum(s for _, s in pairs) < n:
            pass
    else:
        n = len(seg)
        end = seg.find(b"\x00")
        print(f"{ind}L path={path or '-'} len={n} nul_at={end} head={seg[:show_bytes].hex()}")

for a in sys.argv[1:]:
    i = int(a)
    e = E[i]
    f.seek(e["offset"]); d = f.read(e["size"])
    print(f"\n===== entry {i} off={e['offset']:#x} size={e['size']} =====")
    dump(d, 0, "", maxdepth=5)
f.close()
