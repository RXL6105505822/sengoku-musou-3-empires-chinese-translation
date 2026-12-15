#!/usr/bin/env python3
"""Scan EBOOT.elf (and selected BNS blobs) for sorted cp932 / JIS charset tables."""
import struct, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
EBOOT = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\EBOOT.elf"
BNS = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\LINKDATA_PS3.BNS"


def is_cp932_pair(v):
    if not (0x8140 <= v <= 0x9FFC or 0xE040 <= v <= 0xEFFC):
        return False
    lo = v & 0xFF
    return 0x40 <= lo <= 0xFC and lo != 0x7F


def decode_pair(v):
    try:
        return struct.pack(">H", v).decode("cp932")
    except Exception:
        return None


def scan_runs(data, step, endian, minlen=100, label=""):
    """Find runs of sorted cp932 pairs stored as u16/u32."""
    n = len(data)
    hits = []
    i = 0
    while i + step * minlen <= n:
        # check first few
        ok = 0
        for k in range(6):
            v = struct.unpack_from(endian + ("H" if step == 2 else "I"), data, i + k * step)[0]
            if is_cp932_pair(v):
                ok += 1
        if ok < 5:
            i += step
            continue
        j = i
        vals = []
        while j + step <= n:
            v = struct.unpack_from(endian + ("H" if step == 2 else "I"), data, j + step)[0]
            if not is_cp932_pair(v):
                break
            if vals and v < vals[-1]:
                break
            vals.append(v)
            j += step
        if len(vals) >= minlen:
            chars = "".join((decode_pair(v) or "?") for v in vals)
            hits.append((i, len(vals), chars, vals))
            print(f"[{label}] hits @ {i:#x} len={len(vals)} step={step} {endian} first={chars[:50]!r} last={chars[-20:]!r}")
            i = j
            continue
        i += step
    return hits


for path, name in [(EBOOT, "EBOOT")]:
    d = open(path, "rb").read()
    print("===", name, len(d), "===")
    for step in (2, 4):
        for endian in (">", "<"):
            scan_runs(d, step, endian, minlen=150, label=f"{name}")

# Selected BNS entries
with open(BNS, "rb") as f:
    magic, cnt, align, zero = struct.unpack(">IIII", f.read(16))
    raw = f.read(cnt * 8)
ents = [(sec * align, size) for sec, size in struct.iter_unpack(">II", raw)]
with open(BNS, "rb") as f:
    for idx in [0, 1, 2, 4, 5, 6, 7, 11, 12, 13, 14]:
        off, size = ents[idx]
        if size > 4 * 1024 * 1024:
            continue
        f.seek(off)
        d = f.read(size)
        print(f"=== BNS entry {idx} off={off:#x} size={size:#x} ===")
        for step in (2, 4):
            for endian in (">", "<"):
                scan_runs(d, step, endian, minlen=100, label=f"BNS{idx}")
