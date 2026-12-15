#!/usr/bin/env python3
import re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
p = r"<SM3E_FILES>/<path>"
lines = open(p, encoding="utf-8", errors="replace").read().splitlines()
print("lines", len(lines))
print("=== key markers ===")
count = 0
for i, l in enumerate(lines):
    if i < 100 or i > 44900:
        continue
    if any(k in l for k in ["Boot successful", "Title:", "Serial:", "cellVdec", "cellDmux", ".pam", "movie",
                            "MPEG", "Save", "save", "FPS", "Emulation has been frozen", "Access violation",
                            "SIG: Thread time", "cellSysutil", "Localized Title"]):
        print(f"{i+1}: {l[:210]}")
        count += 1
        if count >= 120:
            print("... truncated ...")
            break
print("\n=== ranges ===")
for a, b in [(90, 110), (2320, 2360), (2380, 2420), (3000, 3030), (4000, 4020), (44850, 44900)]:
    print(f"--- lines {a}-{b} ---")
    for i in range(a - 1, min(b, len(lines))):
        print(f"{i+1}: {lines[i][:200]}")
