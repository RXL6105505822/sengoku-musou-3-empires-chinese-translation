#!/usr/bin/env python3
"""Koei/PS3 LINKDATA_PS3.BNS + LZP2 + G1T helpers for Sengoku Musou 3 Empires font analysis.

Derived empirically from the shipped files (see analysis/font_analysis.md).
No external dependencies beyond the standard library; PIL/numpy are used by preview scripts.
"""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

BNS = Path("work/extracted/PS3_GAME/USRDIR/LINKDATA_PS3.BNS")
EBOOT = Path("work/extracted/PS3_GAME/USRDIR/EBOOT.BIN")


# ---------------------------------------------------------------------------
# BNS archive (index merged at front)
# ---------------------------------------------------------------------------
def load_bns_entries(path: Path = BNS):
    """Return list of (offset, size) for the 2002 entries.

    Header: 0x00 u32be unknown(=105901), 0x04 u32be count(2002), 0x08 u32be align(0x800), 0x0c 0
    Table : count * 8 bytes big-endian: (offset_in_sectors, byte_size); data starts at 0x4000.
    """
    with open(path, "rb") as f:
        head = f.read(16)
        magic, count, align, zero = struct.unpack(">IIII", head)
        assert count == 2002 and align == 0x800, (magic, count, align)
        raw = f.read(count * 8)
    ents = [struct.unpack_from(">II", raw, i * 8) for i in range(count)]
    return [(o * 0x800, s) for o, s in ents]


def entry_bytes(path: Path, ents, index: int) -> bytes:
    off, size = ents[index]
    with open(path, "rb") as f:
        f.seek(off)
        return f.read(size)


# ---------------------------------------------------------------------------
# LZP2 decompression (Koei; DW5Tools / SW2E recomp compatible)
# ---------------------------------------------------------------------------
def is_lzp2(data: bytes) -> bool:
    return data[:4] == b"LZP2"


def decompress_lzp2(b: bytes) -> bytes:
    """Decode an LZP2 blob.

    Header (LE):
      0x00 'LZP2'
      0x04 u32 constant (0x3F828F5C in this game; 0x3F8147AE in SW2E; not interpreted)
      0x08 u32 decompressed_size
      0x0C u32 compressed_payload_size
      0x10 stream
    Stream control byte:
      top bits 00: literal run length (0x01..0x3F), followed by that many bytes
      0x40..0x7F : repeated-byte run: len = ((c & 0x3F) << 8) + next + 4, then value byte
      0x80..0xFF : back-reference: length = 3 + bits 3..6, offset = ((c & 7) << 8 | next) + 1
    """
    comp_len = struct.unpack_from("<I", b, 12)[0]
    end = 0x10 + comp_len
    it = 0x10
    out = bytearray()
    gap = 0
    n = len(b)
    while end > it:
        if gap == 0:
            if it >= n:
                break
            if b[it] & 0xC0 == 0:
                gap = b[it]
                it += 1
        for _ in range(gap):
            out.append(b[it])
            it += 1
        if it >= n:
            break
        c = b[it]
        if c & 0x80:
            flag = 3
            if c & 0x08:
                flag += 1
            if c & 0x10:
                flag += 2
            if c & 0x20:
                flag += 4
            if c & 0x40:
                flag += 8
            it += 1
            off = b[it] + ((c & 7) << 8) + 1
            if off == 1:
                byte = out[-1]
                out += bytes([byte]) * flag
            else:
                for _ in range(flag):
                    out.append(out[-off])
            gap = 0
        elif c & 0x40:
            it += 1
            amount = b[it] + 3 + ((c & 0x3F) << 8)
            it += 1
            val = b[it]
            out += bytes([val]) * (amount + 1)
            gap = 0
        else:
            gap = c
        it += 1
    return bytes(out)


def decode_entry(b: bytes):
    """Return (kind, payload) where kind is 'raw' or 'lzp2'."""
    if is_lzp2(b):
        return "lzp2", decompress_lzp2(b)
    return "raw", b


# ---------------------------------------------------------------------------
# G1T texture container
# ---------------------------------------------------------------------------
# texture format byte -> (name, bytes_per_pixel or block descriptor)
GFMT = {
    0x00: ("RGBA8", "linear", 4),
    0x01: ("BGRA8", "linear", 4),
    0x02: ("R32", "linear", 4),
    0x03: ("RGBA16", "linear", 8),
    0x04: ("RGBA32", "linear", 16),
    0x06: ("DXT1", "dxt", 8),
    0x07: ("DXT3", "dxt", 16),
    0x08: ("DXT5", "dxt", 16),
    0x0A: ("BGRA8", "linear", 4),
    0x0B: ("R32", "linear", 4),
    0x0F: ("A8", "linear", 1),
    0x10: ("DXT1-morton", "dxt", 8),
    0x12: ("DXT5-morton", "dxt", 16),
    0x34: ("B5G6R5", "linear", 2),
    0x35: ("A1B5G5R5", "linear", 2),
    0x36: ("A4B4G4R4", "linear", 2),
    0x3C: ("DXT1", "dxt", 8),
    0x3D: ("DXT1", "dxt", 8),
    0x5B: ("DXT5", "dxt", 16),
}


class G1TTexture:
    def __init__(self, index, fmt, dxdy, w, h, info_off, data_off, extra):
        self.index = index
        self.fmt = fmt
        self.fmt_name = GFMT.get(fmt, (f"fmt_0x{fmt:02x}", "?", 0))[0]
        self.dxdy = dxdy
        self.w = w
        self.h = h
        self.info_off = info_off
        self.data_off = data_off
        self.extra = extra

    def expected_size(self):
        if self.fmt in (0x06, 0x07, 0x08, 0x10, 0x12, 0x3C, 0x3D, 0x5B):
            bw = (self.w + 3) // 4
            bh = (self.h + 3) // 4
            return bw * bh * GFMT[self.fmt][2]
        return self.w * self.h * GFMT.get(self.fmt, ("", "", 1))[2]

    def __repr__(self):
        return (f"<tex#{self.index} {self.w}x{self.h} {self.fmt_name}(0x{self.fmt:02x}) "
                f"info@0x{self.info_off:x} data@0x{self.data_off:x} sz=0x{self.expected_size():x}>")


def parse_g1t(data: bytes, base: int = 0, strict: bool = True):
    """Parse one G1T container starting at data[base:].

    Returns (version, file_size, textures, end_off) where end_off = base + file_size.
    """
    magic = data[base:base + 8]
    if magic[:4] != b"G1TG":
        raise ValueError("not G1TG")
    ver = magic[4:8].decode("ascii", "replace")
    file_size, table_off, count, platform = struct.unpack_from(">IIII", data, base + 8)
    if count > 512 or file_size < 0x20 or base + file_size > len(data):
        raise ValueError(f"bad G1T header ver={ver} size={file_size} count={count} base=0x{base:x}")
    textures = []
    if ver == "0050":
        offs = struct.unpack_from(f">{count}I", data, base + table_off)
        for i, o in enumerate(offs):
            io = base + table_off + o
            mip, fmt, dxdy, u3, u4, u5, u6, u7 = struct.unpack_from(">8B", data, io)
            w = 1 << (dxdy & 0xF)
            h = 1 << (dxdy >> 4)
            data_off = io + 8
            textures.append(G1TTexture(i, fmt, dxdy, w, h, io, data_off, (u3, u4, u5, u6, u7)))
    elif ver == "0060":
        offs = struct.unpack_from(f">{count}I", data, base + table_off)
        for i, o in enumerate(offs):
            io = base + table_off + o
            mip, fmt, dxdy, u3, u4, u5, u6, u7 = struct.unpack_from(">8B", data, io)
            w = 1 << (dxdy & 0xF)
            h = 1 << (dxdy >> 4)
            data_off = io + 8
            extra = None
            # after the 8-byte info: u32 extra_size (usually 12), then two u32 (usually 1,1)
            tail = struct.unpack_from(">III", data, io + 8)
            if tail[0] in (0x0C, 0x10, 0x14, 0x18, 0x1C, 0x20) and tail[1] < 0x10000 and tail[2] < 0x10000:
                extra = tail
                data_off = io + 8 + tail[0]
            textures.append(G1TTexture(i, fmt, dxdy, w, h, io, data_off, extra))
    else:
        raise ValueError(f"unsupported G1T version {ver}")
    # sanity
    if strict:
        for t in textures:
            if t.data_off + t.expected_size() > base + file_size + 0x40:
                raise ValueError(f"texture {t.index} overruns file: {t} data_end=0x{t.data_off + t.expected_size():x} file_end=0x{base + file_size:x}")
    return ver, file_size, textures, base + file_size


def find_g1ts(blob: bytes, validate: bool = True):
    """Find all G1TG0050/0060 containers embedded in a decompressed blob."""
    out = []
    pos = 0
    while True:
        i = blob.find(b"G1TG00", pos)
        if i < 0:
            break
        pos = i + 1
        if blob[i + 6:i + 8] not in (b"50", b"60"):
            continue
        try:
            ver, fsz, texs, end = parse_g1t(blob, i, strict=validate)
        except Exception:
            continue
        out.append((i, ver, fsz, texs, end))
        pos = max(pos, i + 8)
    return out


# ---------------------------------------------------------------------------
# DXT5 / DXT1 decode (linear)
# ---------------------------------------------------------------------------
def _dxt5_alpha_table(a0, a1):
    if a0 > a1:
        return [a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
    return [a0, a1] + [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)] + [0, 255]


def _dxt_color_table(c0, c1):
    def c565(v):
        r = (v >> 11) & 31
        g = (v >> 5) & 63
        b = v & 31
        return ((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2))
    p0 = c565(c0)
    p1 = c565(c1)
    if c0 > c1:
        tab = [p0, p1,
               tuple((2 * a + b) // 3 for a, b in zip(p0, p1)),
               tuple((a + 2 * b) // 3 for a, b in zip(p0, p1))]
    else:
        tab = [p0, p1,
               tuple((a + b) // 2 for a, b in zip(p0, p1)),
               (0, 0, 0)]
    return tab


def decode_dxt5(data: bytes, w: int, h: int):
    """Decode linear DXT5 -> numpy uint8 array (h, w, 4) RGBA."""
    import numpy as np
    bw = (w + 3) // 4
    bh = (h + 3) // 4
    need = bw * bh * 16
    if len(data) < need:
        raise ValueError(f"DXT5 data too short: {len(data)} < {need}")
    out = np.zeros((bh * 4, bw * 4, 4), dtype=np.uint8)
    pos = 0
    for by in range(bh):
        for bx in range(bw):
            blk = data[pos:pos + 16]
            pos += 16
            a0, a1 = blk[0], blk[1]
            atab = _dxt5_alpha_table(a0, a1)
            abits = int.from_bytes(blk[2:8], "little")
            c0 = blk[8] | (blk[9] << 8)
            c1 = blk[10] | (blk[11] << 8)
            ctab = _dxt_color_table(c0, c1)
            cbits = int.from_bytes(blk[12:16], "little")
            for py in range(4):
                for px in range(4):
                    idx = py * 4 + px
                    a = atab[(abits >> (3 * idx)) & 7]
                    ci = (cbits >> (2 * idx)) & 3
                    r, g, b = ctab[ci]
                    out[by * 4 + py, bx * 4 + px] = (r, g, b, a)
    return out[:h, :w]


def decode_dxt1(data: bytes, w: int, h: int):
    import numpy as np
    bw = (w + 3) // 4
    bh = (h + 3) // 4
    need = bw * bh * 8
    if len(data) < need:
        raise ValueError(f"DXT1 data too short: {len(data)} < {need}")
    out = np.zeros((bh * 4, bw * 4, 4), dtype=np.uint8)
    pos = 0
    for by in range(bh):
        for bx in range(bw):
            blk = data[pos:pos + 8]
            pos += 8
            c0 = blk[0] | (blk[1] << 8)
            c1 = blk[2] | (blk[3] << 8)
            ctab = _dxt_color_table(c0, c1)
            cbits = int.from_bytes(blk[4:8], "little")
            for py in range(4):
                for px in range(4):
                    idx = py * 4 + px
                    ci = (cbits >> (2 * idx)) & 3
                    r, g, b = ctab[ci]
                    out[by * 4 + py, bx * 4 + px] = (r, g, b, 255)
    return out[:h, :w]


def decode_texture(blob: bytes, tex: G1TTexture):
    raw = blob[tex.data_off:tex.data_off + tex.expected_size()]
    if tex.fmt in (0x08, 0x5B):
        return decode_dxt5(raw, tex.w, tex.h)
    if tex.fmt == 0x06:
        return decode_dxt1(raw, tex.w, tex.h)
    if tex.fmt in (0x00, 0x01, 0x0A):
        import numpy as np
        a = np.frombuffer(raw, dtype=np.uint8)[:tex.w * tex.h * 4].reshape(tex.h, tex.w, 4)
        if tex.fmt == 0x0A:
            a = a.reshape(tex.h, tex.w * 4)  # not linear; caller should avoid
        return a.copy()
    if tex.fmt in (0x02, 0x0B):
        import numpy as np
        a = np.frombuffer(raw, dtype=np.uint8)[:tex.w * tex.h].reshape(tex.h, tex.w)
        return np.stack([a, a, a, np.full_like(a, 255)], axis=-1)
    if tex.fmt == 0x0F:
        import numpy as np
        a = np.frombuffer(raw, dtype=np.uint8)[:tex.w * tex.h].reshape(tex.h, tex.w)
        return np.stack([a, a, a, a], axis=-1)
    raise ValueError(f"unsupported texture format 0x{tex.fmt:02x}")


if __name__ == "__main__":
    import sys
    ents = load_bns_entries()
    print("entries:", len(ents))
    idx = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    raw = entry_bytes(BNS, ents, idx)
    kind, blob = decode_entry(raw)
    print("entry", idx, kind, "raw", len(raw), "blob", len(blob))
    ver, fsz, texs, end = parse_g1t(blob, 0)
    print("G1T", ver, "size", fsz, "textures", len(texs))
    for t in texs:
        print(" ", t)
