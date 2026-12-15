#!/usr/bin/env python3
import struct, sys
sys.path.insert(0, r"<SM3E_ROOT>\tools")
import root_text_inventory2 as M
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ents = M.load_entries()
with open(M.BNS, "rb") as f:
    for idx in [8, 5, 1046]:
        off, size = ents[idx]
        f.seek(off)
        blob = f.read(size)
        print(f"=== entry {idx} size={size:#x} head={blob[:16].hex()}")
        count = struct.unpack_from(">I", blob, 0)[0]
        print("count", count)
        rows = []
        for i in range(min(count, 100)):
            o, l = struct.unpack_from(">II", blob, 4 + i * 8)
            rows.append((o, l))
        print("first rows", [(hex(o), hex(l)) for o, l in rows[:5]])
        gaps = [rows[i + 1][0] - (rows[i][0] + rows[i][1]) for i in range(len(rows) - 1)]
        print("gaps first 30", gaps[:30], "min/max", min(gaps) if gaps else None, max(gaps) if gaps else None)
        cont = sum(1 for g in gaps if -4 <= g <= 16)
        print("cont ratio", cont / len(gaps) if gaps else None)
        # entry 5 row0 parse details
        if idx == 5:
            raw = blob[0x7c:0x7c + 0x106c4]
            c = struct.unpack_from(">I", raw, 0)[0]
            print("row0 count", c)
            for base_off in [0]:
                rr = []
                for i in range(c):
                    o, l = struct.unpack_from(">II", raw, 4 + i * 8)
                    rr.append((o, l))
                print("row0 table", [(hex(o), hex(l)) for o, l in rr])
                print("table end expected", hex(4 + 8 * c), "off0", hex(rr[0][0]), "last end", hex(rr[-1][0] + rr[-1][1]), "len", hex(len(raw)))
