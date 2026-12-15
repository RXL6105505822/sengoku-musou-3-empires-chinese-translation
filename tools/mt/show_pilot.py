#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
for fn in ("pilot_ui_mt.jsonl", "pilot_mt.jsonl"):
    rs = [json.loads(l) for l in open(ROOT + r"\work\translation\\" + fn, encoding="utf-8")]
    print("\n" + "=" * 30, fn, len(rs), "=" * 30)
    for r in rs:
        flag = ("ISSUE " + ",".join(r["issues"])) if r["issues"] else ""
        print(f"[{r.get('kind','')}] {flag}")
        print(" S:", r["src"].replace("\n", "\\n"))
        print(" T:", (r["dst"] or "").replace("\n", "\\n"))
