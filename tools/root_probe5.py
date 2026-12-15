#!/usr/bin/env python3
import re, struct, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
p = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\LINKDATA_PS3.BNS"
f = open(p, "rb")
ents = []
for i in range(2002):
    f.seek(0x10 + i * 8)
    sec, size = struct.unpack(">II", f.read(8))
    ents.append((sec * 2048, size))

def get(i):
    o, s = ents[i]
    f.seek(o)
    return o, s, f.read(s)

def parse_sub(d, base=0):
    if base + 8 > len(d):
        return None
    c = struct.unpack_from(">I", d, base)[0]
    if not (1 <= c <= 5000) or base + 4 + 8 * c > len(d):
        return None
    rows = []
    for j in range(c):
        o, l = struct.unpack_from(">II", d, base + 4 + j * 8)
        if o < 4 + 8 * c or o + l > len(d) or l > 300000:
            return None
        rows.append((o, l))
    if not all(rows[j][0] <= rows[j + 1][0] for j in range(len(rows) - 1)):
        return None
    return c, rows

def jp_runs(sub, limit=5):
    runs = []
    for m in re.finditer(rb"[\x20-\x7e\x81-\x9f\xa1-\xdf\xe0-\xef\r\n]{8,}", sub):
        try:
            t = m.group(0).decode("cp932")
        except UnicodeDecodeError:
            continue
        if sum(1 for ch in t if 0x3040 <= ord(ch) <= 0x30FF or 0x4E00 <= ord(ch) <= 0x9FFF) >= 4:
            runs.append((m.start(), t))
    return runs[:limit]

for idx in [1047, 1045]:
    o, s, d = get(idx)
    print("=== idx", idx, hex(o), hex(s), "head", d[:32].hex())
    c = struct.unpack_from(">I", d, 0)[0]
    print("outer count", c)
    for k in range(min(c, 6)):
        oo, ll = struct.unpack_from(">II", d, 4 + k * 8)
        sub = d[oo:oo + ll]
        print(f" row{k} off={oo:#x} len={ll} head={sub[:32].hex()}")
        r = parse_sub(sub)
        if r:
            cc, rows = r
            print("   nested table count", cc, "first", [(hex(a), hex(b)) for a, b in rows[:4]])
            for j, (a, b) in enumerate(rows[:3]):
                raw = sub[a:a + b]
                print(f"     s{j}: hex={raw[:24].hex()} sjis={raw.decode('cp932', 'replace')[:100]!r}")
        else:
            runs = jp_runs(sub)
            print("   no table; jp runs", [(hex(a), t[:70]) for a, t in runs[:4]])

# Count=3 entries: parse all and see nested text table in row2
text3 = []
for idx in range(2002):
    o, s, d = get(idx)
    if s < 32:
        continue
    c = struct.unpack_from(">I", d, 0)[0]
    if c != 3 or struct.unpack_from(">I", d, 4)[0] != 0x1C:
        continue
    rows = [struct.unpack_from(">II", d, 4 + j * 8) for j in range(3)]
    if not all(rows[j][0] + rows[j][1] <= s for j in range(3)):
        continue
    title = d[rows[1][0]:rows[1][0] + rows[1][1]].decode("cp932", "replace").strip("\x00")
    sub = d[rows[2][0]:rows[2][0] + rows[2][1]]
    r = parse_sub(sub)
    nrows = 0
    chars = 0
    sample = ""
    if r:
        cc, rr = r
        nrows = cc
        texts = [sub[a:a + b].decode("cp932", "replace") for a, b in rr]
        chars = sum(len(t) for t in texts)
        sample = texts[0][:60] if texts else ""
    text3.append((idx, s, title, nrows, chars, sample))
print(f"\ncount=3 entries with off0=0x1c: {len(text3)}")
print("with nested row2 table:", sum(1 for x in text3 if x[3] > 0), "total rows", sum(x[3] for x in text3), "total chars", sum(x[4] for x in text3))
for x in text3[:8]:
    print(" ", x)

# count=4 entries with off0=0x24
text4 = []
for idx in range(2002):
    o, s, d = get(idx)
    if s < 40:
        continue
    c = struct.unpack_from(">I", d, 0)[0]
    if c != 4 or struct.unpack_from(">I", d, 4)[0] != 0x24:
        continue
    rows = [struct.unpack_from(">II", d, 4 + j * 8) for j in range(4)]
    if not all(rows[j][0] + rows[j][1] <= s for j in range(4)):
        continue
    text4.append((idx, s))
print(f"\ncount=4 entries with off0=0x24: {len(text4)}")
f.close()
