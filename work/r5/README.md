# work/r5 — R5 P0-2 EBOOT UI 全量汉化回写

报告：`analysis/r5_eboot_ui_report.md`；工具：`tools/r5/eboot_ui_apply.py`、`tools/r5/ref_model.py`。

## 最终交付（SHA 稳定，勿覆盖）

| 文件 | 说明 |
|---|---|
| `EBOOT_ui_full.elf` | 全量 UI 汉化 ELF；8,577,560B；SHA-256 `7c383128e8196d2711e0a1d1129d5776fdd883aaaa269256adaca912ea5c4781` |
| `EBOOT_ui_full.BIN` | E1 fake/debug SELF（RPCS3 用；真机不可用）；8,579,992B；SHA-256 `723a23536be5f74948585570d0ba30e31ef8eeeba42a369cd0011b8a45ef8ccd` |
| `ui_new_strings.jsonl` | **最终编码**：5,914 行；old 120,221B → new **98,480B**；含 EUI-00617 修复（70B）、alias v2、`誾`→FBA7；SHA-256 `9ce4f81a5e5d9c6d137e3344da86c569363ef214406b1d1f52e8e934e6550e3b` |
| `ui_new_offsets.jsonl` | 每行 old/new offset/VA、run、是否 translated、old/new text（7,973 in-run + 1 boundary fixed） |
| `eboot_ui_apply_report.json` | 构建+校验全量报告（verify.ok=true；file_refs 461/397；refs 8,843/8,356；tables/reading/t5/content 0 bad） |
| `selftest_report.json` | identity 逐字节不变 / subset / force-pack 自测（pass=true） |
| `fakeself_report.json` | fake SELF + 模拟 MakeElf 重建校验（pass=true） |
| `ref_model.json` | 引用模型分析原始数据 |
| `entry12_v2.bin` / `char_mapping_v2.json` / `LINKDATA_PS3.BNS.v2` | r4-font/root 产物，本轮未改（char_mapping SHA `e220ba9b…b6fb`；entry12 SHA `1a5abdd0…e870`；BNS v2 SHA `7bd87b6e…`） |
| `ui_dst_pua_fixed.json` / `ui_formal_translated.pre_eui617_fix.jsonl` / `ui_new_strings.pre_eui617_fix.jsonl` | EUI-00617 修复前的备份（`ui_dst_pua_fixed.json` 是 encode 的 FIX override，已把 EUI-00617 改为「新武将」） |
| `_selftest_subset.jsonl` | selftest 临时输入（可删） |

## 输入/依赖

- `work/ui/eboot_ui_inventory.jsonl`（7,974 行 / 5,914 translatable）
- `work/r5/ui_new_strings.jsonl` 由 `tools/r5/encode_ui.py` 从 `work/translation/translations/ui_formal_translated.jsonl`（+ `ui_dst_pua_fixed.json` FIX override）+ `char_mapping_v2.json` + `font_codes.json` 生成。
- 上游 `work/translation/translations/ui_formal_translated.jsonl` 中 EUI-00617 已同步修正；备份在 `ui_formal_translated.pre_eui617_fix.jsonl`。

## 实机证据

- 旧 BIN（`5724dda5…`，无 file-form 修正）ISO `work/test_iso/sm3e_ui_full.iso`（SHA `4f758556…`）：`r5_ui_cold_*`、`r5_ui_full_*`、`r5_root_ui_*`（截图/日志 `artifacts/`）。
- 新 BIN（`723a2353…`）离线验证通过；按 lead 协调未再注入 ISO / 未再启动 RPCS3；root 以新 BIN 构建 0.5 并跑最终实机。
- 已知边界/R6 清单见报告 §7。
