# -*- coding: utf-8 -*-
"""Build 0.5-fix release folder + ISO from 0.5 and variantU EBOOT. Does NOT touch 0.5 or T."""
import hashlib, json, os, shutil, sys, time
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
SRC_REL = os.path.join(ROOT, "work", "build", "0.5_SM3E_CN")
DST_REL = os.path.join(ROOT, "work", "build", "0.5-fix_SM3E_CN")
SRC_ISO = os.path.join(ROOT, "work", "test_iso", "sm3e_full_0.5.iso")
DST_ISO = os.path.join(ROOT, "work", "test_iso", "sm3e_full_0.5-fix.iso")
U_BIN = os.path.join(ROOT, "work", "r6", "variantU.BIN")
U_ELF = os.path.join(ROOT, "work", "r6", "variantU.elf")
EBOOT_ISO_OFF = 0x17FC4800
EBOOT_SIZE = 8579992
t0 = time.time()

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

assert os.path.exists(U_BIN) and os.path.getsize(U_BIN) == EBOOT_SIZE
res = {"u_bin_sha256": sha_file(U_BIN), "u_elf_sha256": sha_file(U_ELF),
       "u_bin_size": EBOOT_SIZE, "elapsed": {}}
# 1) release folder
if os.path.exists(DST_REL):
    shutil.rmtree(DST_REL)
for dp, dn, fn in os.walk(SRC_REL):
    rel = os.path.relpath(dp, SRC_REL)
    d = DST_REL if rel == "." else os.path.join(DST_REL, rel)
    os.makedirs(d, exist_ok=True)
    for f in fn:
        s = os.path.join(dp, f); t = os.path.join(d, f); rf = os.path.relpath(s, SRC_REL)
        if rf.endswith("EBOOT.BIN"):
            shutil.copy2(U_BIN, t)
        elif f in ("README_CN_0.5.txt", "README_CN_0.5-fix.txt"):
            continue
        else:
            try:
                os.link(s, t)
            except OSError:
                shutil.copy2(s, t)
res["release_eboot_sha256"] = sha_file(os.path.join(DST_REL, "PS3_GAME", "USRDIR", "EBOOT.BIN"))
res["release_bns_sha256"] = sha_file(os.path.join(DST_REL, "PS3_GAME", "USRDIR", "LINKDATA_PS3.BNS"))
res["elapsed"]["folder"] = round(time.time() - t0, 1)
print("folder", DST_REL, res["release_eboot_sha256"], flush=True)
# 2) ISO copy + EBOOT inject
shutil.copy2(SRC_ISO, DST_ISO)
with open(DST_ISO, "r+b") as f:
    f.seek(EBOOT_ISO_OFF); f.write(open(U_BIN, "rb").read())
res["iso_size"] = os.path.getsize(DST_ISO)
res["iso_sha256"] = sha_file(DST_ISO)
res["iso_eboot_region_sha256"] = sha_file(DST_ISO, EBOOT_ISO_OFF, EBOOT_SIZE)
res["iso_region_matches_u_bin"] = (res["iso_eboot_region_sha256"] == res["u_bin_sha256"])
res["elapsed"]["iso"] = round(time.time() - t0, 1)
print("iso", DST_ISO, res["iso_sha256"], res["iso_region_matches_u_bin"], flush=True)
# 3) full diff vs 0.5 ISO: must be all inside EBOOT region
diff = 0; outside = 0; first = []; CH = 8 << 20; pos = 0
with open(DST_ISO, "rb") as f1, open(SRC_ISO, "rb") as f2:
    while pos < res["iso_size"]:
        n = min(CH, res["iso_size"] - pos)
        b1 = f1.read(n); b2 = f2.read(n)
        if b1 != b2:
            for k, (x, y) in enumerate(zip(b1, b2)):
                if x != y:
                    diff += 1
                    p = pos + k
                    if not (EBOOT_ISO_OFF <= p < EBOOT_ISO_OFF + EBOOT_SIZE):
                        outside += 1
                        if len(first) < 10: first.append(hex(p))
        pos += n
res["diff_vs_0.5"] = {"diff_bytes": diff, "outside_eboot_region": outside, "first_outside": first}
res["elapsed"]["diff"] = round(time.time() - t0, 1)
res["elapsed"]["total"] = round(time.time() - t0, 1)
json.dump(res, open(os.path.join(ROOT, "work", "r6", "build_0.5-fix.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(res, ensure_ascii=False, indent=1))
