#!/usr/bin/env python3
import struct, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
p = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\LINKDATA_PS3.BNS"
f = open(p, "rb")
ents = []
for i in range(2002):
    f.seek(0x10 + i * 8)
    sec, size = struct.unpack(">II", f.read(8))
    ents.append((sec * 2048, size))

def get(i):
    off, size = ents[i]
    f.seek(off)
    return off, size, f.read(size)

def show_table(i, maxrows=6):
    off, size, d = get(i)
    count = struct.unpack_from(">I", d, 0)[0]
    print(f"\n=== entry {i} off={off:#x} size={size:#x} count={count} ===")
    for k in range(min(count, maxrows)):
        o, ln = struct.unpack_from(">II", d, 4 + k * 8)
        raw = d[o:o + ln] if o + ln <= len(d) else b"<OOB>"
        try:
            s = raw.decode("cp932")
        except UnicodeDecodeError:
            s = raw.decode("cp932", "replace")
        print(f"  row{k} off={o:#x} len={ln} raw={raw[:24].hex()} text={s[:140]!r}")

for i in [1054, 1314, 1594, 1045, 1046, 1047, 1050, 1055, 1980, 2001]:
    show_table(i, 5)

# parse entry 9 all rows stats
off, size, d = get(9)
count = struct.unpack_from(">I", d, 0)[0]
rows = [struct.unpack_from(">II", d, 4 + k * 8) for k in range(count)]
txt = "".join(d[o:o + ln].decode("cp932", "replace") for o, ln in rows)
print(f"\nentry9: rows={count} chars={len(txt)} uniq_chars={len(set(txt))} placeholders={sum(1 for c in txt if c in '＠%{}[]<>')}")

# entry 10 all rows
off, size, d = get(10)
count = struct.unpack_from(">I", d, 0)[0]
rows = [struct.unpack_from(">II", d, 4 + k * 8) for k in range(count)]
txt = "".join(d[o:o + ln].decode("cp932", "replace") for o, ln in rows)
print(f"entry10: rows={count} chars={len(txt)} uniq_chars={len(set(txt))}")

# entry 8 outer 71 subtables stats
off, size, d = get(8)
count = struct.unpack_from(">I", d, 0)[0]
rows = [struct.unpack_from(">II", d, 4 + k * 8) for k in range(count)]
tot_rows = 0
tot_chars = 0
subinfo = []
for k, (base, ln) in enumerate(rows):
    sub = d[base:base + ln]
    if len(sub) < 8:
        continue
    c = struct.unpack_from(">I", sub, 0)[0]
    if c < 1 or 4 + 8 * c > len(sub):
        subinfo.append((k, base, ln, "badhdr", c))
        continue
    ok = True
    txts = []
    for j in range(c):
        o, l = struct.unpack_from(">II", sub, 4 + j * 8)
        if o + l > len(sub) or o < 4 + 8 * c:
            ok = False
            break
        txts.append(sub[o:o + l].decode("cp932", "replace"))
    subinfo.append((k, base, ln, "ok" if ok else "badrows", c, sum(len(x) for x in txts)))
    if ok:
        tot_rows += c
        tot_chars += sum(len(x) for x in txts)
print(f"\nentry8: subtables={len(rows)} parsed_rows={tot_rows} parsed_chars={tot_chars}")
for s in subinfo[:10]:
    print(" ", s)
print("  bad:", [s for s in subinfo if s[3] != "ok"][:5])

# entry 5 outer 15 chapters: parse inner format
off, size, d = get(5)
c = struct.unpack_from(">I", d, 0)[0]
print(f"\nentry5: chapters={c}")
for k in range(c):
    base, ln = struct.unpack_from(">II", d, 4 + k * 8)
    sub = d[base:base + ln]
    print(f"  ch{k}: base={base:#x} len={ln:#x} head={sub[:32].hex()} ascii={''.join(chr(x) if 32<=x<127 else '.' for x in sub[:32])}")
    # print strings at end / cp932 runs
    import re
    runs = []
    for m in re.finditer(rb"[\x20-\x7e\x81-\x9f\xa1-\xdf\xe0-\xef\r\n]{6,}", sub):
        raw = m.group(0)
        try:
            s = raw.decode("cp932")
        except UnicodeDecodeError:
            continue
        if sum(1 for ch in s if 0x3040 <= ord(ch) <= 0x30FF or 0x4E00 <= ord(ch) <= 0x9FFF) >= 3:
            runs.append((m.start(), s))
    print(f"    jp runs={len(runs)}:", [(hex(pos), s[:50]) for pos, s in runs[:3]])
f.close()
