#!/usr/bin/env python3
import json, struct, sys, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
d = open(r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\EBOOT.elf", "rb").read()
OFF, END = 0x7F7770, 0x7F949C
N = (END - OFF) // 2
font = set()
for c in struct.unpack_from(f">{N}H", d, OFF):
    try:
        s = struct.pack(">H", c).decode("cp932")
        if len(s) == 1:
            font.add(s)
    except Exception:
        pass
print("font single chars", len(font))
rows = [json.loads(l) for l in open(r"<HOME>", encoding="utf-8")] if False else [json.loads(l) for l in open(r"<SM3E_ROOT>\work\bns\text_inventory.jsonl", encoding="utf-8") if l.strip()]
text = "".join(r["text"] for r in rows)
uniq = set(text)
jp = set(c for c in uniq if 0x3040 <= ord(c) <= 0x30FF or 0x4E00 <= ord(c) <= 0x9FFF or 0xFF00 <= ord(c) <= 0xFFEF or 0x3000 <= ord(c) <= 0x303F)
missing = sorted(c for c in jp if c not in font)
print("unique chars", len(uniq), "jp/symbol uniq", len(jp), "missing from font", len(missing))
print("missing:", "".join(missing))
for c in missing:
    hits = [r for r in rows if c in r["text"]]
    print(f"  {c} U+{ord(c):04X}: {len(hits)} rows, examples:", [h["text"][:60] for h in hits[:3]])
# effective unique chars (after removing tokens) not needed
