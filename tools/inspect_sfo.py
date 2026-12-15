#!/usr/bin/env python3
"""Minimal PARAM.SFO parser and SELF header inspector (read-only)."""
import struct
import sys

SFO_TYPES = {0x0204: "string", 0x0404: "int32"}

def parse_sfo(path):
    data = open(path, "rb").read()
    assert data[:4] == b"\x00PSF", data[:4]
    version = struct.unpack_from("<I", data, 4)[0]
    key_table = struct.unpack_from("<I", data, 8)[0]
    data_table = struct.unpack_from("<I", data, 12)[0]
    count = struct.unpack_from("<I", data, 16)[0]
    out = []
    for i in range(count):
        off = 20 + i * 16
        key_off, fmt, length, max_len, val_off = struct.unpack_from("<HHIII", data, off)
        k = data[key_table + key_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
        raw = data[data_table + val_off:data_table + val_off + length]
        if fmt == 0x0204:
            v = raw.rstrip(b"\0").decode("utf-8", "replace")
        elif fmt == 0x0404 and length == 4:
            v = struct.unpack("<I", raw)[0]
        else:
            v = raw.hex()
        out.append((k, v, fmt, length))
    return version, out

def inspect_self(path):
    data = open(path, "rb").read(0x1000)
    if data[:4] != b"SCE\x00":
        print("not SELF:", data[:16].hex())
        return
    hdr = data[:0x100]
    print("SELF magic:", hdr[:4])
    print("header u32s:", [hex(x) for x in struct.unpack_from(">16I", hdr, 0)])
    # SELF header: magic, version, flags, filesize, meta_offset, header_size, ...
    print("version?", struct.unpack_from(">I", hdr, 4)[0])
    print("flags?", hex(struct.unpack_from(">I", hdr, 8)[0]))
    print("file_size?", struct.unpack_from(">Q", hdr, 0x10)[0])
    # SELF append offset is usually at 0x1C? print u64 at 0x18/0x20/0x28
    for off in (0x08, 0x10, 0x18, 0x20, 0x28, 0x30, 0x40, 0x50, 0x60, 0x70):
        print(f"  off {off:#x}: {hdr[off:off+16].hex()}")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    if sys.argv[1] == "--self":
        inspect_self(sys.argv[2])
    else:
        ver, entries = parse_sfo(sys.argv[1])
        print(f"SFO version={ver:#x}, entries={len(entries)}")
        for k, v, fmt, ln in entries:
            print(f"{k:24s} = {v!r} (fmt={fmt:#x}, len={ln})")
