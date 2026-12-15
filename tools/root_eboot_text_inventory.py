#!/usr/bin/env python3
"""Coarse inventory of cp932 text strings in decrypted EBOOT.elf (UI/system/tutorial/help)."""
import re, sys, collections, json
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
p = r"<SM3E_ROOT>\work\extracted\PS3_GAME\USRDIR\EBOOT.elf"
d = open(p, "rb").read()

def valid_cp932_pair(b1, b2):
    return (0x81 <= b1 <= 0x9F or 0xE0 <= b1 <= 0xEF) and 0x40 <= b2 <= 0xFC and b2 != 0x7F

runs = []
i = 0
n = len(d)
while i < n:
    b = d[i]
    if b == 0 or not (0x20 <= b < 0x7F or 0x81 <= b <= 0x9F or 0xA1 <= b <= 0xDF or 0xE0 <= b <= 0xEF or b in (0x0A, 0x0D, 0x09)):
        i += 1
        continue
    j = i
    ok = True
    while j < n:
        b = d[j]
        if b == 0:
            break
        if 0x20 <= b < 0x7F or b in (0x0A, 0x0D, 0x09):
            j += 1
            continue
        if 0xA1 <= b <= 0xDF:  # halfwidth kana
            j += 1
            continue
        if 0x81 <= b <= 0x9F or 0xE0 <= b <= 0xEF:
            if j + 1 < n and valid_cp932_pair(b, d[j + 1]):
                j += 2
                continue
        ok = False
        break
    if ok and j - i >= 4:
        raw = d[i:j]
        try:
            s = raw.decode("cp932")
        except UnicodeDecodeError:
            s = None
        if s is not None:
            jp = sum(1 for c in s if 0x3040 <= ord(c) <= 0x30FF or 0x4E00 <= ord(c) <= 0x9FFF)
            printable = sum(1 for c in s if 0x20 <= ord(c) <= 0x7E or 0x3000 <= ord(c) <= 0x9FFF or 0xFF00 <= ord(c) <= 0xFFEF)
            if jp >= 1 and printable / len(s) >= 0.8:
                runs.append((i, s))
                i = j + 1
                continue
    i = max(j, i + 1)

print("candidate cp932 JP strings:", len(runs))
uniq = {}
for off, s in runs:
    uniq.setdefault(s, off)
print("unique:", len(uniq), "chars total:", sum(len(s) for s in uniq))
# clusters by 0x10000 page
pages = collections.Counter(off >> 16 for off, s in runs)
print("pages:", [(hex(k << 16), v) for k, v in sorted(pages.items(), key=lambda kv: -kv[1])[:15]])
# stats
alltext = "".join(uniq)
print("chars uniq:", len(alltext), "total char occurrences:", sum(len(s) for off, s in runs))
for pat_name, pat in [("pct_s", r"%s"), ("pct_d", r"%d"), ("pct_any", r"%[sd]"), ("ss_tag", r"\[ss\]|\[/\]"), ("bracket", r"\[[^\]]+\]"), ("voice", r"＠"), ("newline", r"\n")]:
    n = sum(1 for s in uniq if re.search(pat, s))
    print(f"unique strings with {pat_name}: {n}")
# location ranges
offs = sorted(off for off, s in uniq.items())
print("offset range:", hex(min(offs)), hex(max(offs)))
# samples in main UI region
sel = [(off, s) for s in uniq for off, ss in runs if s == ss and 0x5e0000 <= off <= 0x680000]
print("UI region unique:", len(sel))
for off, s in sorted(sel)[:10]:
    print(f"  {off:#x}: {s[:100]!r}")
print("...")
for off, s in sorted(sel)[-10:]:
    print(f"  {off:#x}: {s[:100]!r}")
# Save
json.dump([{"offset": off, "text": s} for s, off in sorted(uniq.items(), key=lambda kv: kv[1])], open(r"<SM3E_ROOT>\work\bns\eboot_text_candidates.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
