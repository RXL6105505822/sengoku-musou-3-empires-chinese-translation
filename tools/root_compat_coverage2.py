#!/usr/bin/env python3
import struct, json, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
EBOOT = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\EBOOT.elf"
d = open(EBOOT, "rb").read()
OFF, END = 0x7F7770, 0x7F949C
N = (END - OFF) // 2
chars = []
for c in struct.unpack_from(f">{N}H", d, OFF):
    try:
        chars.append(struct.pack(">H", c).decode("cp932"))
    except Exception:
        chars.append("?")
font = set(c for c in chars if len(c) == 1)

common = list(dict.fromkeys("".join(l.strip() for l in open(r"<SM3E_ROOT>\research\prior_font\data__font__vendor__common_3500.txt", encoding="utf-8") if l.strip())))
m = json.load(open(r"<SM3E_ROOT>\research\prior_font\data__font__simplified_to_jis_map.json", encoding="utf-8"))
jmap = m["mapping"]

st = {}
for line in open(r"<SM3E_ROOT>\research\prior_font\vendor__opencc_STCharacters.txt", encoding="utf-8"):
    if not line or line.startswith("#"):
        continue
    parts = line.split()
    if len(parts) >= 2:
        st[parts[0]] = parts[1:]

direct, via_map, via_st, missing = [], [], [], []
how = {}
for ch in common:
    if ch in font:
        direct.append(ch); how[ch] = ("direct", ch); continue
    c1 = [x for x in jmap.get(ch, []) if x in font]
    if c1:
        via_map.append(ch); how[ch] = ("map", c1[0]); continue
    c2 = [x for x in st.get(ch, []) if x in font]
    if c2:
        via_st.append(ch); how[ch] = ("st", c2[0]); continue
    missing.append(ch); how[ch] = ("missing", "")
print(f"common={len(common)} direct={len(direct)} via_map={len(via_map)} via_st={len(via_st)} borrow_total={len(via_map)+len(via_st)} covered={len(direct)+len(via_map)+len(via_st)} ({(len(direct)+len(via_map)+len(via_st))/len(common)*100:.1f}%) missing={len(missing)} ({len(missing)/len(common)*100:.1f}%)")
print("missing:", "".join(missing))
print("ST sample:", " ".join(f"{c}->{how[c][1]}" for c in via_st[:50]))
# glyphs needed if we use direct + replacement glyph for every common char
needed = set(direct) | set(how[c][1] for c in via_map + via_st)
essential = set(c for c in font if (ord(c) < 128 or 0xFF01 <= ord(c) <= 0xFF60 or 0x3000 <= ord(c) <= 0x303F))
spare = font - needed - essential
print(f"target glyphs={len(needed)} essential={len(essential)} spare={len(spare)}")
# Save
json.dump({"common": len(common), "direct": len(direct), "via_map": len(via_map), "via_st": len(via_st), "missing": "".join(missing), "missing_count": len(missing), "needed_glyphs": len(needed), "spare": len(spare), "how": {k: list(v) for k, v in how.items() if k in missing}}, open(r"<SM3E_ROOT>\work\font\borrow_coverage2.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
