#!/usr/bin/env python3
import sys
sys.path.insert(0, r"<SM3E_ROOT>\tools\font")
import ktfont

ents = ktfont.load_bns_entries()
for idx in list(range(0, 40)) + [991, 992, 993, 994]:
    o, s = ents[idx]
    d = ktfont.entry_bytes(ktfont.BNS, ents, idx)
    blobs = []
    if d[:4] == b"LZP2":
        try:
            blobs = [("lzp2", ktfont.decompress_lzp2(d))]
        except Exception as e:
            print(idx, "lzp2 err", e)
            continue
    else:
        blobs = [("raw", d)]
    for tag, b in blobs:
        for pos, ver, fsz, texs, end in ktfont.find_g1ts(b):
            print(f"entry {idx} {tag} @{pos:#x} ver={ver} size={fsz:#x} textures={len(texs)}")
            for t in texs[:12]:
                print("   ", t)
