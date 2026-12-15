#!/usr/bin/env python3
"""Quantify borrowing/carrier coverage for SM3E's embedded font vs common Chinese."""
import struct, json, sys, re
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
EBOOT = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\EBOOT.elf"
d = open(EBOOT, "rb").read()
OFF = 0x7F776E
END = 0x7F949C  # ASCII table starts here
N = (END - OFF) // 2
codes = list(struct.unpack_from(f">{N}H", d, OFF))
table_chars = []
for c in codes:
    try:
        table_chars.append(struct.pack(">H", c).decode("cp932"))
    except Exception:
        table_chars.append("?")
print("font table entries:", N, "first:", repr("".join(table_chars[:10])), "last:", repr("".join(table_chars[-10:])))
# remove multichar/control from set for coverage
font = set(c for c in table_chars if len(c) == 1)
print("single chars:", len(font), "kanji:", sum(1 for c in font if 0x4e00 <= ord(c) <= 0x9fff))

common = [l.strip() for l in open(r"<SM3E_ROOT>\research\prior_font\data__font__vendor__common_3500.txt", encoding="utf-8") if l.strip()]
common = list(dict.fromkeys("".join(common)))
print("common chars:", len(common), "sample", "".join(common[:20]))
m = json.load(open(r"<SM3E_ROOT>\research\prior_font\data__font__simplified_to_jis_map.json", encoding="utf-8"))
mapping = m["mapping"]
unresolved = set(m["unresolved"])

# JIS X 0208 level 1 generated from shift_jis 0x889F..0x9872
jis1 = []
for hi in range(0x88, 0x99):
    for lo in range(0x40, 0xFD):
        if lo == 0x7F:
            continue
        b = bytes([hi, lo])
        if hi == 0x88 and lo < 0x9F:
            continue
        if hi == 0x98 and lo > 0x72:
            continue
        try:
            ch = b.decode("cp932")
            if len(ch) == 1 and 0x4E00 <= ord(ch) <= 0x9FFF:
                jis1.append(ch)
        except Exception:
            pass
jis1 = list(dict.fromkeys(jis1))
miss_jis1 = [c for c in jis1 if c not in font]
print(f"JIS X 0208 L1: {len(jis1)}; in font: {len(jis1)-len(miss_jis1)}; missing: {len(miss_jis1)}")
print("missing JIS L1 sample:", "".join(miss_jis1[:100]))

# coverage of common 3500
def is_cp932(ch):
    try:
        ch.encode("cp932")
        return True
    except Exception:
        return False

direct = []
borrow_only = []
missing = []
details = {}
for ch in common:
    if ch in font:
        direct.append(ch)
        details[ch] = ["direct"]
        continue
    cands = [x for x in mapping.get(ch, []) if x in font]
    if cands:
        borrow_only.append(ch)
        details[ch] = cands
    else:
        missing.append(ch)
        details[ch] = mapping.get(ch, [])
print(f"\ncommon_3500: direct={len(direct)} ({len(direct)/len(common)*100:.1f}%) borrow={len(borrow_only)} ({len(borrow_only)/len(common)*100:.1f}%) total={len(direct)+len(borrow_only)} ({(len(direct)+len(borrow_only))/len(common)*100:.1f}%) missing={len(missing)}")
print("missing sample:", "".join(missing[:120]))
print("borrow sample:", " ".join(f"{c}->{details[c][:2]}" for c in borrow_only[:40]))

# candidate availability: chars usable as carriers = font chars not in (target Chinese chars + punctuation/digits/ascii + fixed essential)
# Assume target text uses common_3500 + ~some game-specific; compute rough required set = direct target chars + borrow outputs (mapped glyphs)
target_glyphs = set(direct)
for ch in borrow_only:
    target_glyphs.add(details[ch][0])
essential = set(c for c in font if (ord(c) < 128 or 0xFF01 <= ord(c) <= 0xFF60 or 0x3000 <= ord(c) <= 0x303F))
# candidate carriers = glyphs not needed for target or essential
carriers = font - target_glyphs - essential
print(f"\nrough target glyphs (direct + borrowed forms): {len(target_glyphs)}; essential symbols/ascii/fullwidth: {len(essential)}; table {len(font)}; rough spare glyphs: {len(carriers)}")
print("spare kanji sample:", "".join(c for c in carriers if 0x4e00 <= ord(c) <= 0x9fff)[:100])

# Save report
out = {
    "table_entries": N,
    "single_chars": len(font),
    "kanji": sum(1 for c in font if 0x4e00 <= ord(c) <= 0x9fff),
    "jis1_total": len(jis1), "jis1_missing": len(miss_jis1), "jis1_missing_sample": "".join(miss_jis1[:200]),
    "common_3500": {"total": len(common), "direct": len(direct), "borrow": len(borrow_only), "missing": len(missing),
                    "missing_chars": "".join(missing), "borrow_chars": "".join(borrow_only)},
    "rough_spare_glyphs": len(carriers),
}
json.dump(out, open(r"<SM3E_ROOT>\work\font\borrow_coverage.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
