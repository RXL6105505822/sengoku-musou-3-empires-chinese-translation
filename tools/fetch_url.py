#!/usr/bin/env python3
"""Small URL fetch helper using Python stdlib (curl schannel is broken in this environment).

Usage:
  python fetch_url.py URL [OUTFILE] [--max N]
"""
import sys
import urllib.request

def main() -> int:
    args = [a for a in sys.argv[1:]]
    max_n = 500000
    if "--max" in args:
        i = args.index("--max")
        max_n = int(args[i + 1])
        del args[i:i + 2]
    if not args:
        print(__doc__)
        return 2
    url = args[0]
    out = args[1] if len(args) > 1 else None
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (research; local feasibility study)"})
    with urllib.request.urlopen(req, timeout=45) as r:
        data = r.read(max_n)
    if out:
        with open(out, "wb") as f:
            f.write(data)
        print(f"saved {len(data)} bytes -> {out}")
    else:
        sys.stdout.buffer.write(data)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
