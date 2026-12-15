#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build 0.5 deliverables: copy report, pack evidence+scripts."""
import os, shutil, sys, zipfile
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
D = os.path.join(ROOT, "deliverables"); EV = os.path.join(D, "0.5_evidence")
shutil.copy2(os.path.join(ROOT, "analysis", "r5_ui_full_report.md"), os.path.join(D, "0.5_bns_ui_report.md"))
PACK = os.path.join(D, "0.5_bns_ui_pack.zip")
with zipfile.ZipFile(PACK, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.writestr("README.md", """# 0.5 BNS+UI 包（R5）

- reports/0.5_bns_ui_report.md：R5 主报告（EBOOT UI 5,914 回写、字库 v2、BNS v2、0.5 构建、实机、限制、R6）
- reports/0.5_playtest_checklist.md：人工试玩清单（战斗需人工）
- reports/r5_eboot_ui_report.md、font_v2_report.md、r4_bns_carrier_report.md：UI/字库/BNS 详情
- evidence/：16 张实机截图（EBOOT 中文证据 + 图片标签日文边界 + BNS 底栏 + 0.5 新 BIN）、校验 JSON、映射/表、metadata
- scripts/：UI 编码/字体码表/图集/BNS 重建/EBOOT apply/0.5 构建/导航
- 可玩构建不在包内（7.35GB）：work/build/0.5_SM3E_CN/；ISO：work/test_iso/sm3e_full_0.5.iso（SHA-256 261cc071…a7bf）
- 仅 RPCS3（EBOOT 为 fake/debug SELF）；UI 图片标签/ ruby 仍日文；详见报告。
""")
    for rel in ["deliverables/0.5_bns_ui_report.md", "deliverables/0.5_playtest_checklist.md",
                "analysis/r5_eboot_ui_report.md", "work/r5/font_v2_report.md", "analysis/r4_bns_carrier_report.md"]:
        p = os.path.join(ROOT, rel)
        if os.path.exists(p): z.write(p, os.path.join("reports", os.path.basename(rel)))
        else: print("MISSING", p)
    for f in sorted(os.listdir(EV)):
        z.write(os.path.join(EV, f), os.path.join("evidence", f))
    for rel in ["tools/r5/ui_charset.py", "tools/r5/fix_pua.py", "tools/r5/encode_ui.py", "tools/r5/font_codes.py",
                "tools/r5/build_font_v2.py", "tools/r5/build_0.5.py", "tools/r5/eboot_ui_apply.py", "tools/r5/ref_model.py",
                "tools/r5/make_r5_pack.py", "tools/r4/build_full.py", "tools/r4/verify_build.py", "tools/r4/encoding.py",
                "work/r4/send_keys.py", "tools/rpcs3/run_rpcs3_test.py"]:
        p = os.path.join(ROOT, rel)
        if os.path.exists(p): z.write(p, os.path.join("scripts", os.path.basename(rel)))
        else: print("MISSING", p)
print("pack", PACK, os.path.getsize(PACK), "evidence", len(os.listdir(EV)))
