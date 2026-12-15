#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Copy R4 deliverables/evidence and build 0.4_bns_carrier_pack.zip."""
import os, shutil, sys, zipfile
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
D = os.path.join(ROOT, "deliverables"); EV = os.path.join(D, "0.4_evidence"); os.makedirs(EV, exist_ok=True)
shutil.copy2(os.path.join(ROOT, "analysis", "r4_bns_carrier_report.md"), os.path.join(D, "0.4_bns_carrier_report.md"))
shutil.copy2(os.path.join(ROOT, "work", "build", "0.4_SM3E_CN", "README_CN_0.4.txt"), os.path.join(D, "0.4_README_CN.txt"))
# evidence extras
for src, dst in [
    ("work/r4/nav_recipe.md", "nav_recipe.md"),
    ("work/r4/bns_layout_report.md", "bns_layout_report.md"),
    ("work/r4/char_mapping.json", "char_mapping.json"),
    ("work/r4/font_full_report.md", "font_full_report.md"),
    ("work/r4/carrier_table.tsv", "carrier_table.tsv"),
    ("work/r4/strings_stats.json", "strings_stats.json"),
    ("work/r4/tree_roundtrip.json", "tree_roundtrip.json"),
    ("work/r4/root_build_verification.json", "root_build_verification.json"),
    ("work/test_iso/README.md", "test_iso_README.md"),
]:
    p = os.path.join(ROOT, src)
    if os.path.exists(p): shutil.copy2(p, os.path.join(EV, dst))
PACK = os.path.join(D, "0.4_bns_carrier_pack.zip")
def add(z, paths, prefix):
    for rel in paths:
        p = os.path.join(ROOT, rel)
        if os.path.exists(p): z.write(p, os.path.join(prefix, os.path.basename(rel)))
        else: print("MISSING", p)
with zipfile.ZipFile(PACK, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.writestr("README.md", """# 0.4 BNS 载体 MVP 包（R4）

- `reports/0.4_bns_carrier_report.md`：R4 主报告（BNS 回写、625 字载体图集、构建、实机验证、限制、R5 计划）
- `reports/0.4_README_CN.txt`：可玩构建 `work/build/0.4_SM3E_CN/` 的说明（运行/限制/回滚）
- `evidence/`：实机截图（BNS 章节说明中文、全汉化 ISO 政略画面、字体预览）、校验 JSON、映射/载体表、字库报告、BNS 结构独立复核、导航配方、metadata
- `scripts/`：字符集/编码/BNS 回写/验证/ISO 注入/图集生成/导航辅助
- 可玩构建不在包内（7.35GB）：`work/build/0.4_SM3E_CN/`；ISO 副本：`work/test_iso/sm3e_bns_full.iso`（SHA-256 06de4716…dd61）
- 说明：UI 仍日文（E4）；ruby/隐藏控制叶仍日文；MT 初译未逐条精校；详见报告。
""")
    add(z, ["deliverables/0.4_bns_carrier_report.md", "deliverables/0.4_README_CN.txt"], "reports")
    for f in sorted(os.listdir(EV)):
        z.write(os.path.join(EV, f), os.path.join("evidence", f))
    add(z, ["tools/r4/analyze.py", "tools/r4/charset.py", "tools/r4/build_strings.py", "tools/r4/encoding.py",
            "tools/r4/build_full.py", "tools/r4/verify_build.py", "tools/r4/inject_iso.py", "tools/r4/bns_build.py",
            "tools/r4/build_full_atlas.py", "tools/r4/make_r4_pack.py", "work/r4/send_keys.py",
            "tools/rpcs3/run_rpcs3_test.py", "tools/rpcs3/bns_iso_poc.py"], "scripts")
print("pack", PACK, os.path.getsize(PACK), "evidence", len(os.listdir(EV)))
