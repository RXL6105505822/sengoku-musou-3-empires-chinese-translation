#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R5: build combined 0.5 (BNS v2 + UI fake SELF) from R4 BNS + entry12_v2 + EBOOT_ui_full.BIN.

Outputs:
  work/r5/LINKDATA_PS3.BNS.v2          (R4 BNS text + entry12_v2; only entry12 differs)
  work/test_iso/sm3e_full_0.5.iso      (original ISO + BNS v2 @0x187F3800 + EBOOT UI @0x17FC4800)
  work/build/0.5_SM3E_CN/              (copy of 0.4 release folder with BNS v2 + EBOOT_ui_full.BIN + README)
  work/r5/build_0.5.json               (hashes/verification)
"""
import hashlib, json, os, shutil, struct, sys, time
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
sys.path.insert(0, os.path.join(ROOT, "tools", "r4"))
import bns_build as B  # noqa: E402
BNS_ISO_OFF = 0x187F3800
EBOOT_ISO_OFF = 0x17FC4800
EBOOT_SIZE = 8579992
ORIG_ISO = os.environ.get("SM3E_ORIG_ISO", "")
R4_BNS = os.path.join(ROOT, "work", "r4", "LINKDATA_PS3.BNS.full")
R4_ISO = os.path.join(ROOT, "work", "test_iso", "sm3e_bns_full.iso")
ATLAS_V2 = os.path.join(ROOT, "work", "r5", "entry12_v2.bin")
EBOOT_UI = os.path.join(ROOT, "work", "r5", "EBOOT_ui_full.BIN")
BNS_V2 = os.path.join(ROOT, "work", "r5", "LINKDATA_PS3.BNS.v2")
ISO_05 = os.path.join(ROOT, "work", "test_iso", "sm3e_full_0.5.iso")
REL04 = os.path.join(ROOT, "work", "build", "0.4_SM3E_CN")
REL05 = os.path.join(ROOT, "work", "build", "0.5_SM3E_CN")
LOG = os.path.join(ROOT, "work", "r5", "build_0.5.json")
def sha_file(p, off=0, size=None):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        if off: f.seek(off)
        rem = size
        while True:
            n = 1 << 22 if rem is None else min(1 << 22, rem)
            if n <= 0: break
            b = f.read(n)
            if not b: break
            h.update(b)
            if rem is not None: rem -= len(b)
    return h.hexdigest()
def log(*a): print(*a, flush=True)
def main():
    t0 = time.time(); res = {}
    for p in (R4_BNS, R4_ISO, ATLAS_V2, EBOOT_UI, ORIG_ISO):
        assert os.path.exists(p), p
    assert os.path.getsize(ATLAS_V2) == 4259948
    assert os.path.getsize(EBOOT_UI) == EBOOT_SIZE, os.path.getsize(EBOOT_UI)
    # 1) BNS v2: replace entry 12 only
    toc = B.parse_toc(R4_BNS) if hasattr(B, "parse_toc") else None
    # use bns_tree parse_toc for robust entry table
    sys.path.insert(0, os.path.join(ROOT, "tools", "r4"))
    import bns_tree as T
    toc = T.parse_toc(R4_BNS)["entries"]
    e12 = toc[12]; off12, size12 = e12["offset"], e12["size"]
    log("entry12", hex(off12), size12)
    assert size12 == 4259948
    log("copying BNS for v2 ...")
    shutil.copy2(R4_BNS, BNS_V2)
    atlas = open(ATLAS_V2, "rb").read()
    with open(BNS_V2, "r+b") as f:
        f.seek(off12); f.write(atlas)
    res["bns_v2_sha256"] = sha_file(BNS_V2); res["bns_v2_size"] = os.path.getsize(BNS_V2)
    res["entry12_v2_sha256"] = sha_file(ATLAS_V2)
    log("BNS v2", res["bns_v2_size"], res["bns_v2_sha256"])
    # 2) ISO: copy R4 ISO, write EBOOT; BNS v2 region is same size, write both for clarity
    log("copying ISO -> 0.5 (7.9GB) ...")
    shutil.copy2(R4_ISO, ISO_05)
    with open(ISO_05, "r+b") as f:
        f.seek(EBOOT_ISO_OFF); f.write(open(EBOOT_UI, "rb").read())
        f.seek(BNS_ISO_OFF); f.write(open(BNS_V2, "rb").read())
    res["iso_05_sha256"] = sha_file(ISO_05); res["iso_05_size"] = os.path.getsize(ISO_05)
    res["iso_eboot_region_sha256"] = sha_file(ISO_05, EBOOT_ISO_OFF, EBOOT_SIZE)
    res["iso_bns_region_sha256"] = sha_file(ISO_05, BNS_ISO_OFF, res["bns_v2_size"])
    log("ISO 0.5", res["iso_05_size"], res["iso_05_sha256"], "time", round(time.time() - t0, 1))
    # 3) verify ISO differs from R4 ISO only in EBOOT region (BNS region is written identically to R4? v2 differs only entry12)
    log("diff vs R4 ISO (skipping EBOOT+BNS regions) ...")
    h1 = hashlib.sha256(); h2 = hashlib.sha256()
    CH = 8 << 20; pos = 0
    with open(ISO_05, "rb") as f1, open(R4_ISO, "rb") as f2:
        while pos < res["iso_05_size"]:
            n = min(CH, res["iso_05_size"] - pos); b1 = f1.read(n); b2 = f2.read(n)
            def skip(p):
                return (EBOOT_ISO_OFF <= p < EBOOT_ISO_OFF + EBOOT_SIZE) or (BNS_ISO_OFF <= p < BNS_ISO_OFF + res["bns_v2_size"])
            if pos + n <= EBOOT_ISO_OFF or (pos >= EBOOT_ISO_OFF + EBOOT_SIZE and pos + n <= BNS_ISO_OFF) or pos >= BNS_ISO_OFF + res["bns_v2_size"]:
                h1.update(b1); h2.update(b2)
            else:
                for k in range(n):
                    if not skip(pos + k):
                        h1.update(b1[k:k+1]); h2.update(b2[k:k+1])
            pos += n
    res["iso_diff_outside_eboot_bns"] = (h1.hexdigest() == h2.hexdigest())
    log("diff outside EBOOT+BNS", res["iso_diff_outside_eboot_bns"])
    # 4) release folder
    log("building release folder 0.5 ...")
    if os.path.exists(REL05):
        # refresh only the two files + README (avoid wiping unrelated)
        pass
    else:
        shutil.copytree(REL04, REL05)
    shutil.copy2(BNS_V2, os.path.join(REL05, "PS3_GAME", "USRDIR", "LINKDATA_PS3.BNS"))
    shutil.copy2(EBOOT_UI, os.path.join(REL05, "PS3_GAME", "USRDIR", "EBOOT.BIN"))
    res["release_bns_sha256"] = sha_file(os.path.join(REL05, "PS3_GAME", "USRDIR", "LINKDATA_PS3.BNS"))
    res["release_eboot_sha256"] = sha_file(os.path.join(REL05, "PS3_GAME", "USRDIR", "EBOOT.BIN"))
    log("release", REL05, res["release_bns_sha256"], res["release_eboot_sha256"])
    res["elapsed"] = round(time.time() - t0, 1)
    json.dump(res, open(LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log("done", LOG)
if __name__ == "__main__":
    main()
