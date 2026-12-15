#!/usr/bin/env python3
"""Root-level coarse scan for text-like tables in LINKDATA_PS3.BNS.

Read-only. Parses the 2002-entry BNS directory (header 16B, entries 8B BE
{offset_sector, size}, alignment 2048) and heuristically detects:
  * header + count + count*(offset,length) tables (cp932 / utf-16 / raw)
  * entries with significant cp932/UTF-8 Japanese runs
Outputs JSON + human summary to stdout.
"""
import json
import os
import re
import struct
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BNS = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\LINKDATA_PS3.BNS"
OUT = r"<SM3E_ROOT>\work\bns\root_text_probe.json"


def read_entries(f):
    f.seek(0)
    magic, n, align, zero = struct.unpack(">IIII", f.read(16))
    raw = f.read(n * 8)
    ents = []
    for i, (sec, size) in enumerate(struct.iter_unpack(">II", raw)):
        ents.append((i, sec * align, size))
    return magic, n, align, ents


def jp_score(b):
    """Decode bytes as cp932; return (score, decoded). Score counts strong Japanese chars."""
    try:
        s = b.decode("cp932")
    except UnicodeDecodeError:
        s = b.decode("cp932", "ignore")
    strong = 0
    for ch in s:
        o = ord(ch)
        if 0x3040 <= o <= 0x30FF:  # kana
            strong += 2
        elif 0x4E00 <= o <= 0x9FFF:  # kanji
            strong += 1
        elif 0xFF01 <= o <= 0xFF60:
            strong += 1
    bad = sum(1 for ch in s if ch == "\ufffd" or (ord(ch) < 0x20 and ch not in "\n\r\t"))
    return strong, bad, s


def table_candidates(d):
    """Try locating a {count, (offset,length)*count} table at small header offsets."""
    res = []
    if len(d) < 64:
        return res
    for hdr_len in (4, 8, 12, 16):
        if len(d) < hdr_len + 8:
            continue
        count = struct.unpack_from(">I", d, hdr_len - 4)[0]
        if not (4 <= count <= 5000):
            continue
        table_end = hdr_len + count * 8
        if table_end > len(d) or table_end > 8 * 1024 * 1024:
            continue
        rows = []
        ok = True
        min_off = 1 << 62
        for i in range(count):
            off, ln = struct.unpack_from(">II", d, hdr_len + i * 8)
            if off < table_end - 8 or off + ln > len(d) or ln > 200000:
                ok = False
                break
            if off < min_off:
                min_off = off
            rows.append((off, ln))
        if not ok:
            continue
        # continuity: offsets ordered and close to contiguous
        ordered = all(rows[i][0] <= rows[i + 1][0] for i in range(len(rows) - 1))
        if not ordered:
            continue
        cont = 0
        for i in range(len(rows) - 1):
            gap = rows[i + 1][0] - (rows[i][0] + rows[i][1])
            if -2 <= gap <= 8:
                cont += 1
        ratio = cont / max(1, len(rows) - 1)
        if ratio < 0.8:
            continue
        # inspect encoding from first sample
        samples = []
        for off, ln in rows[:5]:
            raw = d[off:off + min(ln, 400)]
            st, bad, s = jp_score(raw)
            samples.append({"off": off, "len": ln, "jp": st, "bad": bad, "text": s[:120]})
        res.append({
            "hdr_len": hdr_len, "count": count, "table_end": table_end,
            "first_off": min_off, "cont_ratio": round(ratio, 3), "samples": samples,
        })
    return res


def scan_entry(d):
    info = {"size": len(d), "text_tables": [], "cp932_runs": 0, "cp932_bytes": 0,
            "utf8_jp_runs": 0, "samples": []}
    if len(d) < 32:
        return info
    info["text_tables"] = table_candidates(d)
    # cp932 runs heuristic: find valid shift-jis sequence runs that contain >= 4 strong jp chars
    # restrict to first 8MB for speed on huge entries
    seg = d[: min(len(d), 8 * 1024 * 1024)]
    # find candidate runs by splitting on long zero/ff runs; then scan chunks
    # Use a regex to find sequences of ascii/cp932 bytes likely text; simpler: iterate chunks of 2KB windows
    for m in re.finditer(rb"[\x20-\x7e\x81-\x9f\xa1-\xdf\xe0-\xef\r\n]{8,}", seg):
        raw = m.group(0)
        if len(raw) < 8:
            continue
        st, bad, s = jp_score(raw)
        if st >= 4 and bad <= len(s) * 0.05:
            info["cp932_runs"] += 1
            info["cp932_bytes"] += len(raw)
            if len(info["samples"]) < 6:
                info["samples"].append(s[:160])
    # utf8 japanese runs
    for m in re.finditer(rb"(?:[\xe3-\xe9][\x80-\xbf]{2}|[\x20-\x7e\r\n]){8,}", seg):
        raw = m.group(0)
        try:
            s = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        if any(0x3040 <= ord(c) <= 0x30FF for c in s) and len(s) >= 4:
            info["utf8_jp_runs"] += 1
            if len(info["samples"]) < 6:
                info["samples"].append("[utf8] " + s[:140])
    return info


def main():
    with open(BNS, "rb") as f:
        magic, n, align, ents = read_entries(f)
        results = []
        for i, off, size in ents:
            f.seek(off)
            head = f.read(min(size, 1024 * 1024))
            # quick prefilter: skip obviously non-text huge blobs unless table-like or sjis bytes
            tables = table_candidates(head) if size <= 8 * 1024 * 1024 else []
            sj = sum(1 for x in head[:200000] if 0x81 <= x <= 0x9F or 0xE0 <= x <= 0xEF)
            if not tables and sj < 50 and size > 2 * 1024 * 1024:
                results.append({"entry": i, "off": off, "size": size, "skip": True})
                continue
            f.seek(off)
            d = f.read(size)
            info = scan_entry(d)
            info.update({"entry": i, "off": off})
            results.append(info)
            if info["text_tables"] or info["cp932_bytes"] > 2000:
                print(f"entry {i:4d} off {off:#x} size {size:#x}: tables={len(info['text_tables'])} "
                      f"cp932_runs={info['cp932_runs']} bytes={info['cp932_bytes']} utf8={info['utf8_jp_runs']}", flush=True)
                for t in info["text_tables"][:2]:
                    print(f"    table hdr={t['hdr_len']} count={t['count']} cont={t['cont_ratio']} sample={t['samples'][0]['text'][:80]!r}", flush=True)
                if not info["text_tables"]:
                    print(f"    sample={info['samples'][0][:100]!r}", flush=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"magic": magic, "n": n, "align": align, "entries": results}, f, ensure_ascii=False, indent=1)
    print("saved", OUT, "entries", len(results))


if __name__ == "__main__":
    main()
