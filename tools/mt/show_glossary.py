#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
d = json.load(open(r"<SM3E_ROOT>\work\mt\glossary_retry.json", encoding="utf-8"))
print("parsed:", d["parsed"], "usage:", d["record"]["usage"])
for r in d["items"]:
    print("\n[" + r["kind"] + "]", r["issues"])
    print(" S:", r["src"].replace("\n", "\\n"))
    print(" T:", (r["dst"] or "").replace("\n", "\\n"))
