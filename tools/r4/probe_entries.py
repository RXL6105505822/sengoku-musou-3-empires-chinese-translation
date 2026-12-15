#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, os, struct, sys
sys.path.insert(0, r"<SM3E_ROOT>\tools\bns")
import bns_text as BT
from bns_common import parse_toc
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
BNS = os.path.join(ROOT, "work", "extracted", "PS3_GAME", "USRDIR", "LINKDATA_PS3.BNS")
toc = parse_toc(BNS)
with open(BNS, "rb") as f:
    for ei in [5, 8, 9, 10, 1045, 1047, 1048, 1050, 1055, 1059, 1315, 1359, 1466, 1494, 1594, 1600, 2001]:
        e = toc["entries"][ei]; f.seek(e["offset"]); d = f.read(e["size"])
        pairs = BT.try_parse_container(d)
        top = "container" if pairs is not None else "raw"
        info = {"entry": ei, "size": len(d), "top": top}
        if pairs is not None:
            info["count"] = len(pairs)
            info["first_off"] = pairs[0][0]
            info["last_end"] = pairs[-1][0] + pairs[-1][1]
            info["trailing"] = len(d) - info["last_end"]
            # child types
            types = []
            for o, s in pairs[:6]:
                ch = d[o:o+s]
                if BT.try_parse_container(ch) is not None: types.append("C")
                elif BT.split_strings(ch) is not None: types.append("T")
                else: types.append("B")
            info["types"] = "".join(types)
        else:
            # inline scan
            items = BT.find_inline_strings(d, e["offset"], set())
            info["inline"] = len(items)
            info["inline_sample"] = [x["text"][:20] for x in items[:3]]
        print(json.dumps(info, ensure_ascii=False))
# event leaf extra bytes
with open(BNS, "rb") as f:
    for ei in [8, 1594, 1600]:
        e = toc["entries"][ei]; f.seek(e["offset"]); d = f.read(e["size"])
        pairs = BT.try_parse_container(d)
        if pairs is None: continue
        for k, (o, s) in enumerate(pairs[:3]):
            ch = d[o:o+s]
            print("event leaf", ei, k, "pair_size", s, "rawtail", ch[-8:], "nul_at", ch.find(b"\x00"), "len", len(ch))
