#!/usr/bin/env python3
"""Recursive structural text-table inventory for LINKDATA_PS3.BNS (read-only, v2).

Finds candidate tables {count, (off,len)*count} at base 0/4/8/12 of blobs,
recurses into container tables, and records text-like tables. cp932.
"""
from __future__ import annotations
import json, re, struct, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BNS = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\LINKDATA_PS3.BNS"
OUT_JSON = r"<SM3E_ROOT>\work\bns\root_text_inventory2.json"
OUT_TXT = r"<SM3E_ROOT>\work\bns\root_text_samples2.txt"
MAX_ENTRY_SCAN = 8 * 1024 * 1024
STRONG_JP = re.compile("[\u3040-\u30ff\u4e00-\u9fff]")


def load_entries():
    with open(BNS, "rb") as f:
        magic, n, align, zero = struct.unpack(">IIII", f.read(16))
        raw = f.read(n * 8)
    return [(sec * align, size) for sec, size in struct.iter_unpack(">II", raw)]


def textiness(raw: bytes):
    b = raw.rstrip(b"\x00")
    if not b:
        return False, "", 0, 1.0
    try:
        s = b.decode("cp932")
    except UnicodeDecodeError:
        s = b.decode("cp932", "ignore")
    if not s:
        return False, "", 0, 1.0
    jp = len(STRONG_JP.findall(s))
    printable = 0
    for ch in s:
        o = ord(ch)
        if o in (0, 9, 10, 13, 12, 16, 15, 27) or 0x20 <= o <= 0x7E or 0x3000 <= o <= 0x9FFF or 0xFF00 <= o <= 0xFFEF:
            printable += 1
    ratio = printable / len(s)
    bad = any(ord(c) < 0x20 and ord(c) not in (9, 10, 13, 12, 16, 15, 27) for c in s)
    ok = len(s) >= 2 and ratio >= 0.88 and not bad
    return ok, s, jp, 1 - ratio


def parse_table(blob: bytes, base: int):
    """Return rows if structurally table-like; else None."""
    if base < 0 or base + 8 > len(blob):
        return None
    count = struct.unpack_from(">I", blob, base)[0]
    if not (1 <= count <= 3000):
        return None
    table_end = base + 4 + 8 * count
    if table_end > len(blob):
        return None
    rows = []
    prev_off = -1
    for i in range(count):
        off, ln = struct.unpack_from(">II", blob, base + 4 + i * 8)
        if ln > 500000:
            return None
        if off < 4 + 8 * count:
            return None
        if off < prev_off:
            return None
        if base + off + ln > len(blob):
            return None
        rows.append((off, ln))
        prev_off = off
    # Continuity check: strings/sub-blobs usually near-contiguous (small gaps allowed)
    cont = 0
    for i in range(len(rows) - 1):
        gap = rows[i + 1][0] - (rows[i][0] + rows[i][1])
        if -4 <= gap <= 16:
            cont += 1
    if len(rows) >= 3 and cont / (len(rows) - 1) < 0.6:
        return None
    return rows


def walk(blob: bytes, depth: int, path: list, tables: list, seen: set, budget: list):
    if depth > 6 or budget[0] <= 0 or len(blob) < 16:
        return
    budget[0] -= 1
    for base in (0, 4, 8, 12, 16, 20, 24, 28, 32, 36):
        if base + 8 > len(blob):
            break
        rows = parse_table(blob, base)
        if rows is None:
            continue
        # Evaluate textiness
        evals = []
        for off, ln in rows:
            raw = blob[base + off:base + off + ln]
            evals.append(textiness(raw))
        nonempty = [e for e in evals if e[1]]
        text_rows = sum(1 for ok, s, jp, bad in nonempty if ok)
        jp_rows = sum(1 for ok, s, jp, bad in nonempty if ok and jp >= 1)
        if nonempty and text_rows >= max(1, int(len(nonempty) * 0.5)) and jp_rows >= 1:
            # record text table
            tables.append({
                "path": path + [base], "depth": depth, "base": base, "count": len(nonempty),
                "rows": [(blob[base + o:base + o + l], e[1], e[2]) for (o, l), e in zip(rows, evals) if e[1]],
                "jp_rows": jp_rows,
                "text_bytes": sum(l for o, l in rows),
                "text_chars": sum(len(e[1]) for e in evals),
            })
            # still recurse into long rows? skip for text tables (strings only)
            break
        # container table: recurse into row payloads
        for i, (off, ln) in enumerate(rows):
            if budget[0] <= 0:
                break
            raw = blob[base + off:base + off + ln]
            if len(raw) >= 16:
                walk(raw, depth + 1, path + [base, i], tables, seen, budget)
        break


def main():
    ents = load_entries()
    all_tables = []
    entry_stats = {}
    skipped = []
    with open(BNS, "rb") as f:
        for idx, (off, size) in enumerate(ents):
            if size < 16:
                continue
            f.seek(off)
            head = f.read(min(size, 64))
            if head[:4] in (b"G1TG", b"LZP2", b"RIFF") or head[:4] == b"@CSP":
                skipped.append((idx, "binary", size))
                continue
            if size > MAX_ENTRY_SCAN:
                skipped.append((idx, "large", size))
                continue
            f.seek(off)
            blob = f.read(size)
            tables = []
            walk(blob, 0, [idx], tables, set(), [3000])
            for t in tables:
                t["entry"] = idx
                t["entry_off"] = off
                t["entry_size"] = size
            all_tables.extend(tables)
            if tables:
                entry_stats[idx] = {
                    "entry_size": size,
                    "tables": len(tables),
                    "rows": sum(t["count"] for t in tables),
                    "chars": sum(t["text_chars"] for t in tables),
                    "jp_rows": sum(t["jp_rows"] for t in tables),
                }
    total_rows = sum(t["count"] for t in all_tables)
    total_chars = sum(t["text_chars"] for t in all_tables)
    total_jp = sum(t["jp_rows"] for t in all_tables)
    print(f"text tables: {len(all_tables)}; entries: {len(entry_stats)}; rows: {total_rows}; chars: {total_chars}; jp_rows: {total_jp}")
    for idx, st in sorted(entry_stats.items(), key=lambda kv: -kv[1]["chars"])[:60]:
        print(f"  entry {idx:4d} size={st['entry_size']:#9x} tables={st['tables']:3d} rows={st['rows']:5d} chars={st['chars']:7d} jp_rows={st['jp_rows']:5d}")
    print("large skipped:", sum(1 for x in skipped if x[1] == "large"), "binary skipped:", sum(1 for x in skipped if x[1] == "binary"))
    with open(OUT_JSON, "w", encoding="utf-8") as fo:
        json.dump({"summary": {"tables": len(all_tables), "entries": len(entry_stats), "rows": total_rows, "chars": total_chars, "jp_rows": total_jp},
                   "entry_stats": entry_stats,
                   "tables": [{"entry": t["entry"], "entry_off": t["entry_off"], "entry_size": t["entry_size"],
                               "path": t["path"], "depth": t["depth"], "count": t["count"], "jp_rows": t["jp_rows"],
                               "text_bytes": t["text_bytes"], "text_chars": t["text_chars"],
                               "rows": [{"text": e[1], "jp": e[2]} for e in t["rows"]]} for t in all_tables]}, fo, ensure_ascii=False, indent=1)
    with open(OUT_TXT, "w", encoding="utf-8") as fo:
        for idx, st in sorted(entry_stats.items(), key=lambda kv: -kv[1]["chars"])[:80]:
            fo.write(f"\n=== entry {idx} size={st['entry_size']:#x} tables={st['tables']} rows={st['rows']} chars={st['chars']} ===\n")
            for t in [t for t in all_tables if t["entry"] == idx][:2]:
                for e in t["rows"][:5]:
                    fo.write(f"  {e[1][:180]!r}\n")
    print("saved", OUT_JSON, OUT_TXT)


if __name__ == "__main__":
    main()
