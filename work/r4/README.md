# work/r4 — BNS 文本盘点/重建数据

保留 BNS 流水线文本与元数据（**不含** BNS/字体图集二进制）：

- `strings.jsonl`：BNS 文本源/译对照（16,908 行；`old/new/changed/category/inline/ruby/...`）
- `char_mapping.json`、`charset.json`、`carrier_table.tsv`：R4 字库映射/载体表
- `bns_structure_matrix.json`、`tree_coverage.json`、`tree_roundtrip.json`、`strings_stats.json`：结构/覆盖/回环记录
- `bns_layout_report.md`、`font_full_report.md`、`inv_dump.txt`：盘点/字库报告
- `*.py`：原 `work/r4` 分析/构建/校验脚本（路径用 `SM3E_ROOT`/环境变量）

未包含：`LINKDATA_PS3.BNS.*`、`entry12_full.bin`、字体预览 PNG、`.out` 日志、`nav_recipe.md`（个人测试导航）等。构建见 [../../docs/BUILD.md](../../docs/BUILD.md)。
