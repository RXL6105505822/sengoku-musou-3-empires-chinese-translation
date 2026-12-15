#!/usr/bin/env python3
import json, re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
d = json.load(open(r"<SM3E_ROOT>\work\bns\root_text_inventory2.json", encoding="utf-8"))
seen = set(); rows = []
for t in d["tables"]:
    for r in t["rows"]:
        k = (t["entry"], r["text"])
        if k not in seen:
            seen.add(k); rows.append((t["entry"], r["text"]))
for tok in [r"\[PL\]", r"\[AG\]", r"\[DC\]", r"\[WL\]", r"\[SD\]", r"\[FS\]", r"\[0000\]", r"\[0226\]"]:
    pat = re.compile(tok)
    hits = [(e, s) for e, s in rows if pat.search(s)]
    print(f"\n=== {tok}: {len(hits)} rows ===")
    for e, s in hits[:4]:
        print(f"  e{e}: {s[:150]!r}")
# leading 4-digit IDs
lead = [(e, s) for e, s in rows if re.match(r"^[0-9]{4}", s)]
print(f"\n=== lead4digits: {len(lead)} rows ===")
for e, s in lead[:5]:
    print(f"  e{e}: {s[:120]!r}")
