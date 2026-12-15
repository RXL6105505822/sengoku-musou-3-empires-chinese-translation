#!/usr/bin/env python3
"""Decode the EBOOT cp932 glyph table and analyze Chinese coverage."""
import struct, sys, json, re, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
EBOOT = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\EBOOT.elf"
d = open(EBOOT, "rb").read()
OFF = 0x7F7770
N = 3734
codes = list(struct.unpack_from(f">{N}H", d, OFF))
chars = []
bad = []
for i, c in enumerate(codes):
    try:
        ch = struct.pack(">H", c).decode("cp932")
    except Exception:
        ch = "?"
        bad.append((i, hex(c)))
    chars.append(ch)
print("table entries", len(codes), "decoded", len(chars), "bad", bad[:10], "dups", len(codes) - len(set(codes)))
print("first 64:", "".join(chars[:64]))
print("last 32:", "".join(chars[-32:]))
for pg in range(4):
    seg = chars[pg * 1024:(pg + 1) * 1024]
    print(f"page{pg}: first 32={''.join(seg[:32])!r}")
    print(f"        last 16={''.join(seg[-16:])!r}")
# categories
def cat(ch):
    if len(ch) != 1:
        return "control"
    o = ord(ch)
    if 0x3040 <= o <= 0x309F: return "hiragana"
    if 0x30A0 <= o <= 0x30FF: return "katakana"
    if 0x4E00 <= o <= 0x9FFF: return "kanji"
    if 0xFF01 <= o <= 0xFF60: return "fullwidth_ascii"
    if 0xFF61 <= o <= 0xFF9F: return "halfwidth_kana"
    if o < 128: return "ascii"
    return "symbol_other"
cnt = collections.Counter(cat(c) for c in chars)
print("categories:", dict(cnt))
print("after table:", d[OFF + N * 2:OFF + N * 2 + 128].hex())
# search nearby for float 32.0 / 33.0
for patname, pat in [("f32_32", struct.pack(">f", 32.0)), ("f32_33", struct.pack(">f", 33.0)), ("f32_2048", struct.pack(">f", 2048.0))]:
    pos = [m.start() for m in re.finditer(re.escape(pat), d[OFF:OFF + 0x10000])]
    print(patname, "near table:", [hex(OFF + p) for p in pos[:10]], "count", len(pos))

# ---- coverage against GB2312 level 1 / all ----
gb1 = []
for hi in range(0xB0, 0xD8):
    for lo in range(0xA1, 0xFF):
        try:
            ch = bytes([hi, lo]).decode("gb2312")
            gb1.append(ch)
        except Exception:
            pass
gb_all = []
for hi in range(0xA1, 0xF8):
    for lo in range(0xA1, 0xFF):
        try:
            ch = bytes([hi, lo]).decode("gb2312")
            gb_all.append(ch)
        except Exception:
            pass
print("GB2312 level1:", len(gb1), "all:", len(gb_all))
table_set = set(chars)

# cp932 encodability
def cp932_ok(ch):
    try:
        ch.encode("cp932")
        return True
    except Exception:
        return False

for name, lst in [("GB2312-L1", gb1), ("GB2312-all", gb_all)]:
    direct = [c for c in lst if c in table_set]
    enc = [c for c in lst if cp932_ok(c)]
    enc_in_table = [c for c in lst if cp932_ok(c) and c in table_set]
    enc_not_in_table = [c for c in lst if cp932_ok(c) and c not in table_set]
    not_enc = [c for c in lst if not cp932_ok(c)]
    print(f"\n{name}: total={len(lst)} direct_in_table={len(direct)} ({len(direct)/len(lst)*100:.1f}%) cp932_encodable={len(enc)} ({len(enc)/len(lst)*100:.1f}%) enc_and_table={len(enc_in_table)} enc_not_table={len(enc_not_in_table)} not_cp932={len(not_enc)}")
    print("  enc_not_table sample:", "".join(enc_not_in_table[:80]))
    print("  not_cp932 sample:", "".join(not_enc[:80]))

# game text characters from root inventory
try:
    inv = json.load(open(r"<SM3E_ROOT>\work\bns\root_text_inventory2.json", encoding="utf-8"))
    txt = "".join(r["text"] for t in inv["tables"] for r in t["rows"])
    uniq = sorted(set(txt))
    jp = [c for c in uniq if 0x3040 <= ord(c) <= 0x30FF or 0x4E00 <= ord(c) <= 0x9FFF]
    miss = [c for c in jp if c not in table_set]
    print(f"\ngame extracted text unique={len(uniq)}; jp/kana unique={len(jp)}; not in font table={len(miss)}: {''.join(miss[:80])!r}")
    print("  in table: kana", sum(1 for c in jp if 0x3040 <= ord(c) <= 0x30FF and c in table_set), "/", sum(1 for c in jp if 0x3040 <= ord(c) <= 0x30FF))
except Exception as e:
    print("text coverage skipped:", e)
