#!/usr/bin/env python3
import struct, sys
sys.path.insert(0, r"<SM3E_ROOT>\tools")
import root_text_inventory2 as M
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ents = M.load_entries()
with open(M.BNS, "rb") as f:
    for idx in [5, 8, 1046]:
        off, size = ents[idx]
        f.seek(off)
        blob = f.read(size)
        rows = M.parse_table(blob, 0)
        print(f"=== entry {idx} size={size:#x} parse_table(0) ->", None if rows is None else f"{len(rows)} rows first={rows[:3]}")
        if rows:
            for i, (o, ln) in enumerate(rows[:3]):
                raw = blob[o:o + ln]
                ev = M.textiness(raw)
                print(f"  row{i} off={o:#x} len={ln:#x} rawhead={raw[:16].hex()} textiness={ev[0]} jp={ev[2]} s={ev[1][:40]!r}")
                # try nested
                rr = M.parse_table(raw, 0)
                print(f"    sub parse_table ->", None if rr is None else f"{len(rr)} rows first={rr[:2]}")
                if rr:
                    for j, (oo, ll) in enumerate(rr[:2]):
                        raw2 = raw[oo:oo + ll]
                        e2 = M.textiness(raw2)
                        print(f"      subrow{j} off={oo:#x} len={ll:#x} ok={e2[0]} jp={e2[2]} s={e2[1][:60]!r}")
        # count how many tables walk finds
        tabs = []
        M.walk(blob, 0, [idx], tabs, set(), [3000])
        print("  walk found tables:", len(tabs))
