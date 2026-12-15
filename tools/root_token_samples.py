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
for tok in ["[PL]", "[AG]", "[DC]", "[WL]", "[0000]", "\\x0c", "\\x10", "＠"]:
    pat = re.compile(tok)
    hits = [(e, s) for e, s in rows if pat.search(s)]
    print(f"\n=== {tok}: {len(hits)} rows ===")
    for e, s in hits[:5]:
        print(f"  e{e}: {s[:140]!r}")
# rows with newline
hits = [(e, s) for e, s in rows if "\n" in s]
print(f"\n=== newline: {len(hits)} ===")
for e, s in hits[:4]:
    print(f"  e{e}: {s[:120]!r}")
