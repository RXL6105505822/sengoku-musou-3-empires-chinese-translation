# -*- coding: utf-8 -*-
"""Build variant U: original EBOOT ELF layout + in-place translations.
- T's 2866 fit rows: R5 bytes (fullwidth ASCII style).
- 349 over-budget rows: manual concise translations / ASCII-preserved titles (fit).
- 2699 identical rows untouched; 2060 non-translation rows untouched.
"""
import json, os, sys, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shorten_lib import ROOT
from fitlib import fit, auto_candidates, enc_fit
from overrides import OV

orig_path = os.environ.get("SM3E_ORIG_ELF", os.path.join(ROOT, "work", "extracted", "PS3_GAME", "USRDIR", "EBOOT.elf"))
rows = [json.loads(l) for l in open(os.path.join(ROOT, "work", "r5", "ui_new_strings.jsonl"), encoding="utf-8") if l.strip()]
unfit = {r["id"]: r for r in (json.loads(l) for l in open(os.path.join(ROOT, "work", "r6", "unfit349.jsonl"), encoding="utf-8") if l.strip())}
elf = bytearray(open(orig_path, "rb").read())
orig_snapshot = bytes(elf)
report = {"fit_override": 0, "fit_auto": 0, "r5_applied": 0, "same": 0, "unfit_unresolved": 0, "orig_mismatch": 0}
fit_rows = []
unresolved = []
for r in rows:
    rid = r["id"]; off = r["offset"]; ob = bytes.fromhex(r["old_bytes_hex"]); nb_r5 = bytes.fromhex(r["new_bytes_hex"])
    if orig_snapshot[off:off + len(ob)] != ob:
        report["orig_mismatch"] += 1
    if nb_r5 == ob:
        report["same"] += 1
        continue
    if rid in unfit:
        u = unfit[rid]; budget = u["old_bytes_len"]
        nb = None; text = None; how = None
        if rid in OV:
            text = OV[rid]; nb = fit(r["old_text"], budget, text)
            if nb is not None: how = "override"
        if nb is None:
            for tag, cand in auto_candidates(r["old_text"], r["new_text"], budget):
                b = fit(r["old_text"], budget, cand)
                if b is not None:
                    nb = b; text = cand; how = "auto:" + tag; break
        if nb is None:
            report["unfit_unresolved"] += 1; unresolved.append(rid); continue
        elf[off:off + len(nb)] = nb
        elf[off + len(nb):off + len(ob)] = b"\x00" * (len(ob) - len(nb))
        report["fit_override" if how == "override" else "fit_auto"] += 1
        fit_rows.append({"id": rid, "offset": off, "class": r["class"], "subclass": r["subclass"],
                         "old_text": r["old_text"], "new_text": text, "how": how,
                         "old_bytes_len": len(ob), "new_bytes_len": len(nb), "new_bytes_hex": nb.hex()})
    else:
        if len(nb_r5) > len(ob):
            report["unfit_unresolved"] += 1; unresolved.append(rid); continue
        elf[off:off + len(nb_r5)] = nb_r5
        elf[off + len(nb_r5):off + len(ob)] = b"\x00" * (len(ob) - len(nb_r5))
        report["r5_applied"] += 1

out_elf = os.path.join(ROOT, "work", "r6", "variantU.elf")
open(out_elf, "wb").write(elf)
report["sha256"] = hashlib.sha256(elf).hexdigest()
report["unresolved_ids"] = unresolved
json.dump(report, open(os.path.join(ROOT, "work", "r6", "variantU_build.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
json.dump(fit_rows, open(os.path.join(ROOT, "work", "r6", "variantU_fit349.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(report, ensure_ascii=False, indent=1))
