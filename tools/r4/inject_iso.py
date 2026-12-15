#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Inject a full BNS into an ISO copy (same fixed offset/size) and verify diffs."""
import hashlib, os, shutil, sys, time
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
ISO_ORIG = os.environ.get("SM3E_ORIG_ISO", "")
BNS_ORIG = os.path.join(ROOT, "work", "extracted", "PS3_GAME", "USRDIR", "LINKDATA_PS3.BNS")
ISO_BNS_OFF = 0x187F3800
BNS_SIZE = 2611531776

def main():
    bns_new = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "work", "r4", "LINKDATA_PS3.BNS.full")
    iso_out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "work", "test_iso", "sm3e_bns_full.iso")
    assert os.path.getsize(bns_new) == BNS_SIZE, os.path.getsize(bns_new)
    assert os.path.getsize(ISO_ORIG) == 7892107264
    t0 = time.time()
    print("copying ISO ->", iso_out)
    if os.path.exists(iso_out):
        os.remove(iso_out)
    shutil.copyfile(ISO_ORIG, iso_out)
    print("copy done", round(time.time() - t0, 1))
    with open(iso_out, "r+b") as f:
        f.seek(ISO_BNS_OFF)
        with open(bns_new, "rb") as g:
            while True:
                b = g.read(1 << 24)
                if not b: break
                f.write(b)
        f.flush(); os.fsync(f.fileno())
    print("write done", round(time.time() - t0, 1))
    # hash output ISO and verify BNS region
    h = hashlib.sha256(); hb = hashlib.sha256()
    with open(iso_out, "rb") as f:
        while True:
            b = f.read(1 << 22)
            if not b: break
            h.update(b)
        f.seek(ISO_BNS_OFF)
        rem = BNS_SIZE
        while rem > 0:
            b = f.read(min(1 << 22, rem))
            if not b: break
            hb.update(b); rem -= len(b)
    # BNS diff stats
    d = 0; first = None; last = None
    with open(BNS_ORIG, "rb") as a, open(bns_new, "rb") as b:
        pos = 0
        while True:
            x = a.read(1 << 22); y = b.read(1 << 22)
            if not x: break
            if x != y:
                for i, (p, q) in enumerate(zip(x, y)):
                    if p != q:
                        d += 1
                        if first is None: first = pos + i
                        last = pos + i
            pos += len(x)
    print("ISO", iso_out, "size", os.path.getsize(iso_out), "sha256", h.hexdigest())
    print("BNS region sha256", hb.hexdigest(), "bns_new_sha", hashlib.sha256(open(bns_new, "rb").read()).hexdigest())
    print("BNS diff bytes", d, "first", first, "last", last, "elapsed", round(time.time() - t0, 1))

if __name__ == "__main__":
    main()
