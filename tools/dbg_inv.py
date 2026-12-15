#!/usr/bin/env python3
import json, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
p = r"<SM3E_ROOT>\work\bns\root_text_inventory2.json"
d = json.load(open(p, encoding="utf-8"))
for e in [5, 8, 9, 10, 1045, 1046, 1047, 1048]:
    ts = [t for t in d["tables"] if t["entry"] == e]
    print("entry", e, "tables", len(ts), "rows", sum(t["count"] for t in ts), "chars", sum(t["text_chars"] for t in ts))
    for t in ts[:3]:
        print("   path", t["path"], "count", t["count"], "first", repr(t["rows"][0]["text"][:80]) if t["rows"] else None)
