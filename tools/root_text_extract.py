#!/usr/bin/env python3
"""Recursive heuristic text-table extractor for LINKDATA_PS3.BNS (read-only).

Goal: estimate the parseable in-game text inventory for feasibility analysis.
Format observed:
  table = u32be count, then count * (u32be offset, u32be length), offsets
  relative to table base; strings are cp932 (Shift-JIS) with optional NUL and
  inline control bytes (0x0c/0x10 etc.), voice marker '＠NNNN', [AG][0000] etc.
Tables are nested inside containers (entries 5/8/1045/1047 and count=3/4 scripts).

Outputs JSON summary + text-like tables listing.
"""
from __future__ import annotations

import json
import os
import re
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BNS = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\LINKDATA_PS3.BNS"
OUT_JSON = r"<SM3E_ROOT>\work\bns\root_text_inventory.json"
OUT_TXT = r"<SM3E_ROOT>\work\bns\root_text_samples.txt"

MAX_ENTRY_SCAN = 4 * 1024 * 1024
STRONG_JP = re.compile("[\u3040-\u30ff\u4e00-\u9fff]")
CTRL_OK = set(b"\x00\x09\x0a\x0d\x0c\x10\x0f\x1b\x1c\x1d\x1e\x1f")


def load_entries():
    with open(BNS, "rb") as f:
        magic, n, align, zero = struct.unpack(">IIII", f.read(16))
        raw = f.read(n * 8)
    return [(sec * align, size) for sec, size in struct.iter_unpack(">II", raw)]


def textiness(raw: bytes):
    """Return (ok, chars, jp_strong, bad_ratio). raw is the stored string bytes."""
    if not raw:
        return False, "", 0, 1.0
    b = raw
    # trim trailing NULs
    b = b.rstrip(b"\x00")
    # decode cp932 (strict-ish)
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
    # need readable text: at least 2 chars, high printable ratio
    ok = len(s) >= 2 and ratio >= 0.88 and not any(ord(c) < 0x20 and ord(c) not in (9, 10, 13, 12, 16, 15, 27) for c in s)
    return ok, s, jp, 1 - ratio


def parse_table_at(blob: bytes, base: int, depth: int, path: list, results: list, max_count=4000):
    """Try parsing a text table at blob[base:]; recurse if it's a container."""
    if base < 0 or base + 8 > len(blob):
        return None
    count = struct.unpack_from(">I", blob, base)[0]
    if not (1 <= count <= max_count):
        return None
    table_end = base + 4 + 8 * count
    if table_end > len(blob):
        return None
    rows = []
    prev_off = -1
    for i in range(count):
        off, ln = struct.unpack_from(">II", blob, base + 4 + i * 8)
        if ln == 0 or ln > 400000:
            return None
        if i == 0 and off < 4 + 8 * count:
            return None
        if off < prev_off:
            return None
        abs_off = base + off
        if abs_off + ln > len(blob):
            return None
        rows.append((off, ln))
        prev_off = off
    # Score textiness of rows (sample first 8 and all if small)
    sample_idx = list(range(min(count, 8)))
    scores = []
    for i in sample_idx:
        off, ln = rows[i]
        raw = blob[base + off:base + off + ln]
        ok, s, jp, bad = textiness(raw)
        scores.append((ok, jp))
    text_rows = sum(1 for ok, jp in scores if ok)
    jp_rows = sum(1 for ok, jp in scores if ok and jp >= 1)
    # Accept as text table if most sampled rows are text-like, or if all rows are text-like.
    if text_rows < max(1, int(len(scores) * 0.6)):
        return None
    all_rows = []
    for i, (off, ln) in enumerate(rows):
        raw = blob[base + off:base + off + ln]
        ok, s, jp, bad = textiness(raw)
        all_rows.append((base + off, ln, s, jp, ok))
    good = sum(1 for r in all_rows if r[4])
    if good < max(1, int(len(all_rows) * 0.5)):
        return None
    # Real text table (at least half rows text-like)
    results.append({
        "path": path + [base],
        "depth": depth,
        "base": base,
        "count": count,
        "rows": all_rows,
        "jp_rows": sum(1 for r in all_rows if r[4] and r[3] >= 1),
        "text_bytes": sum(r[1] for r in all_rows),
    })
    return rows


def walk(blob: bytes, depth: int, path: list, results: list, seen: set, budget: list):
    """Recursively probe for text tables in a blob."""
    if depth > 5 or budget[0] <= 0 or len(blob) < 16:
        return
    budget[0] -= 1
    # Try obvious table bases: 0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, ...
    # Containers typically have a table at base 0; nested tables at row offsets are visited recursively.
    for base in (0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64):
        if base + 8 > len(blob):
            break
        key = (id(blob), base)
        if key in seen:
            continue
        seen.add(key)
        rows = parse_table_at(blob, base, depth, path, results)
        if rows is None:
            continue
        # Recurse into row payloads and any nested table pointers
        for i, (off, ln) in enumerate(rows):
            if budget[0] <= 0:
                break
            raw = blob[base + off:base + off + ln]
            # nested table likely at start of row payload
            if len(raw) >= 16:
                walk(raw, depth + 1, path + [base, i], results, seen, budget)
        break
    return


def main():
    ents = load_entries()
    all_results = []
    entry_stats = []
    skipped = []
    with open(BNS, "rb") as f:
        for idx, (off, size) in enumerate(ents):
            if size < 16:
                continue
            f.seek(off)
            head = f.read(min(size, 64))
            if head[:4] in (b"G1TG", b"LZP2", b"RIFF") or head[:4] == b"@CSP":
                skipped.append((idx, "binary", size, head[:4].decode("latin1")))
                continue
            if size > MAX_ENTRY_SCAN:
                skipped.append((idx, "large", size, head[:4].decode("latin1")))
                continue
            f.seek(off)
            blob = f.read(size)
            results = []
            seen = set()
            budget = [2000]
            walk(blob, 0, [idx], results, seen, budget)
            for r in results:
                r["entry"] = idx
                r["entry_off"] = off
                r["entry_size"] = size
            all_results.extend(results)
            if results:
                entry_stats.append((idx, size, len(results), sum(x["count"] for x in results),
                                    sum(len(x["rows"]) for x in results),
                                    sum(sum(len(y[2]) for y in x["rows"]) for x in results)))
    # summary
    # Note: nested tables may be counted multiple times? walk only recurses into rows; each table at its own base.
    total_rows = sum(len(r["rows"]) for r in all_results)
    total_chars = sum(sum(len(y[2]) for y in r["rows"]) for r in all_results)
    total_jp_rows = sum(r["jp_rows"] for r in all_results)
    total_bytes = sum(r["text_bytes"] for r in all_results)
    print(f"text tables: {len(all_results)}; rows: {total_rows}; chars: {total_chars}; jp_rows: {total_jp_rows}; bytes: {total_bytes}")
    print("entries with text tables:", len(entry_stats))
    for e in sorted(entry_stats, key=lambda x: -x[5])[:40]:
        print(f"  entry {e[0]:4d} size={e[1]:#x} tables={e[2]:3d} rows={e[4]:5d} chars={e[5]:7d}")
    # category guesses by entry ranges
    by_entry = {}
    for r in all_results:
        by_entry.setdefault(r["entry"], []).append(r)
    summary = {
        "tables": len(all_results),
        "rows": total_rows,
        "chars": total_chars,
        "jp_rows": total_jp_rows,
        "bytes": total_bytes,
        "entries_with_tables": len(entry_stats),
        "entry_stats": [{"entry": e[0], "entry_size": e[1], "tables": e[2], "rows": e[4], "chars": e[5]} for e in sorted(entry_stats, key=lambda x: -x[5])],
    }
    with open(OUT_JSON, "w", encoding="utf-8") as fo:
        json.dump({"summary": summary, "tables": [{
            "entry": r["entry"], "entry_off": r["entry_off"], "entry_size": r["entry_size"],
            "path": r["path"], "depth": r["depth"], "base": r["base"], "count": r["count"],
            "jp_rows": r["jp_rows"], "text_bytes": r["text_bytes"],
            "rows": [{"off": y[0], "len": y[1], "text": y[2]} for y in r["rows"]],
        } for r in all_results]}, fo, ensure_ascii=False, indent=1)
    with open(OUT_TXT, "w", encoding="utf-8") as fo:
        # dump overview per entry + samples
        for e in sorted(entry_stats, key=lambda x: -x[5])[:120]:
            fo.write(f"\n=== entry {e[0]} size={e[1]:#x} tables={e[2]} rows={e[4]} chars={e[5]} ===\n")
            for r in by_entry[e[0]][:3]:
                for y in r["rows"][:4]:
                    fo.write(f"  [{y[0]:#x}] {y[2][:160]!r}\n")
    print("saved", OUT_JSON, OUT_TXT)
    print("skipped count", len(skipped), "large", sum(1 for x in skipped if x[1] == "large"))


if __name__ == "__main__":
    main()
