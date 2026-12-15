#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Copy R3 deliverables/evidence and build 0.3_translation_pack.zip."""
import json, os, shutil, sys, zipfile
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
D = os.path.join(ROOT, "deliverables")
EV = os.path.join(D, "0.3_evidence"); os.makedirs(EV, exist_ok=True)

# 1) copy key evidence to deliverables/0.3_evidence
ev_map = {
    "work/mt/r3_translation_summary.json": "r3_translation_summary.json",
    "work/translation/qa/qa_samples_bns.md": "qa_samples_bns.md",
    "work/translation/qa/qa_samples_ui.md": "qa_samples_ui.md",
    "work/translation/qa/needs_review.md": "needs_review.md",
    "work/translation/qa/kana_warnings.md": "kana_warnings.md",
    "work/translation/glossary_r3.json": "glossary_r3.json",
    "work/translation/manual_fixes.jsonl": "manual_fixes.jsonl",
    "work/translation/splits/split_stats.json": "split_stats.json",
    "work/ui/eboot_ui_inventory.jsonl": "eboot_ui_inventory.jsonl",
}
for src, dst in ev_map.items():
    p = os.path.join(ROOT, src)
    if os.path.exists(p):
        shutil.copy2(p, os.path.join(EV, dst))
# 2) copy report
shutil.copy2(os.path.join(ROOT, "analysis", "r3_translation_report.md"), os.path.join(D, "0.3_translation_report.md"))
shutil.copy2(os.path.join(ROOT, "analysis", "r2_eboot_ui_poc.md"), os.path.join(D, "0.3_r2_eboot_ui_poc.md"))

# 3) build pack
PACK = os.path.join(D, "0.3_translation_pack.zip")
def add_tree(z, base, prefix, files):
    for rel in files:
        p = os.path.join(base, rel)
        if os.path.exists(p):
            z.write(p, os.path.join(prefix, rel))
        else:
            print("MISSING", p)
with zipfile.ZipFile(PACK, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    readme = """# 0.3 翻译与 PoC 包（R3）

- `reports/0.3_translation_report.md`：第 3 轮主报告（全量 MT 翻译 + QA + EBOOT/字体摘要 + R4 计划）
- `reports/0.3_r2_eboot_ui_poc.md`：EBOOT UI 正式盘点 + E3/E1/E2 + 载体字体实机 PoC
- `translations/bns_translated.jsonl`：11,863 条 BNS 译文（0 blocking）
- `translations/ui_formal_translated.jsonl`：5,914 条正式 UI 译文（0 blocking）
- `translations/manual_fixes.jsonl`：23 条人工兜底修订
- `translations/glossary_r3.json`、`split_stats.json`
- `qa/`：抽样、kana 提醒、needs_review（空）
- `evidence/`：截图（载体字体 AutoSave、E3、E1 fake SELF）、UI/字体/ISO 校验 JSON、E3 补丁、统计
- `ui/`：正式 inventory、summary、diff、E1 fake SELF 产物、补丁
- `tools/`：本轮翻译/合并/UI/补丁/字体脚本
- `summaries/`：各任务 summary 与 per-model usage ledger
- 说明：MT 初译为未逐条精校版本；下一轮 R4 做 BNS 回写/构建、EBOOT 变长 UI 回写、载体全量字库。
"""
    z.writestr("README.md", readme)
    add_tree(z, D, "reports", ["0.3_translation_report.md", "0.3_r2_eboot_ui_poc.md"])
    add_tree(z, os.path.join(ROOT, "work", "translation", "translations"), "translations",
             ["bns_translated.jsonl", "ui_formal_translated.jsonl", "all_translated.jsonl"])
    add_tree(z, os.path.join(ROOT, "work", "translation"), "translations", ["manual_fixes.jsonl", "glossary_r3.json"])
    add_tree(z, os.path.join(ROOT, "work", "translation", "splits"), "translations", ["split_stats.json"])
    add_tree(z, os.path.join(ROOT, "work", "translation", "qa"), "qa",
             ["qa_samples_bns.md", "qa_samples_ui.md", "needs_review.md", "kana_warnings.md"])
    add_tree(z, EV, "evidence", sorted(os.listdir(EV)))
    add_tree(z, os.path.join(ROOT, "work", "ui"), "ui",
             ["eboot_ui_inventory.jsonl", "eboot_ui_summary.json", "eboot_ui_coarse_diff.json", "eboot_ui_diff_samples.md",
              "eboot_ui_pool_other.jsonl", "EBOOT_fakeself_patched.BIN", "README.md"])
    # patches
    pdir = os.path.join(ROOT, "work", "ui", "patches")
    if os.path.isdir(pdir):
        for f in os.listdir(pdir):
            z.write(os.path.join(pdir, f), os.path.join("ui", "patches", f))
    # summaries + ledgers
    sm = os.path.join(ROOT, "work", "mt")
    for f in sorted(os.listdir(sm)):
        if f.startswith("translation_") and f.endswith("_summary.json") or f in ("r3_translation_summary.json",):
            z.write(os.path.join(sm, f), os.path.join("summaries", f))
        elif f.startswith("usage_ledger") and f.endswith(".jsonl"):
            z.write(os.path.join(sm, f), os.path.join("summaries", f))
    # scripts
    for rel in ["mt/translate_worklist.py", "mt/translate_sep.py", "mt/merge_and_qa.py", "mt/build_remaining.py",
                "mt/build_final_rem.py", "mt/build_fix_worklist.py", "mt/build_fix2.py", "mt/build_ui_worklist.py",
                "mt/split_worklist.py", "mt/mt_client.py", "mt/retry_failed.py", "mt/make_r3_pack.py",
                "ui/eboot_ui_inventory.py", "rpcs3/eboot_ui_patch.py", "rpcs3/eboot_self_poc.py", "rpcs3/font_iso_poc.py"]:
        p = os.path.join(ROOT, "tools", rel)
        if os.path.exists(p): z.write(p, os.path.join("tools", rel))
print("pack", PACK, os.path.getsize(PACK))
print("evidence files:", len(os.listdir(EV)))
