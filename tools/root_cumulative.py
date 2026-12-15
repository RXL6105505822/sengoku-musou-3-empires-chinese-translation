#!/usr/bin/env python3
import json, sys
sys.stdout.reconfigure(encoding="utf-8")
d = json.load(open(r"<SM3E_ROOT>\work\font\borrow_coverage2.json", encoding="utf-8"))
missing = set(d["missing"])
common = list(dict.fromkeys("".join(l.strip() for l in open(r"<SM3E_ROOT>\research\prior_font\data__font__vendor__common_3500.txt", encoding="utf-8") if l.strip())))
for n in [500, 1000, 1500, 2000, 2500, 3000, 3500]:
    top = common[:n]
    miss = [c for c in top if c in missing]
    print(f"top {n}: missing {len(miss)} ({len(miss)/n*100:.1f}%) sample {''.join(miss[:20])}")
print("top 2000 missing:", "".join(c for c in common[:2000] if c in missing)[:250])
