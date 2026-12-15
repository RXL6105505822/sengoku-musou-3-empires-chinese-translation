# tools/r5 — R5 EBOOT UI 回写工具

报告：`analysis/r5_eboot_ui_report.md`；产物：`work/r5/README.md`。

| 脚本 | 用途 |
|---|---|
| `eboot_ui_apply.py` | **核心**：`selftest`（identity 逐字节不变 / subset / force-pack）、`build`（按 `ui_new_strings.jsonl` 做 27 个主串 run 的 preserve/pack 重排 + 全量引用更新 + 校验 → `EBOOT_ui_full.elf`/report/offsets）、`fakeself`（由 `EBOOT.elf` 重建 RPCS3 debug SELF，含模拟 MakeElf 校验）、`inject`（把 BIN 写入基底 ISO 的 `EBOOT.BIN` 区，必要时复制基底，输出全量 diff）、`verify-iso`、`verify-elf` |
| `ref_model.py` | 引用模型分析：全文件对齐/非对齐 4B VA 扫描、T1..T6 对比、file-offset-form 引用、interior 指针、代码 `lis/addis` 立即数、未引用串；输出 `work/r5/ref_model.json` |
| `encode_ui.py`（root） | 由 `ui_formal_translated.jsonl` + `ui_dst_pua_fixed.json`（FIX override）+ `char_mapping_v2.json` + `font_codes.json` 编码 `ui_new_strings.jsonl`；EUI-00617 修复在 `ui_dst_pua_fixed.json` |
| `font_codes.py` / `build_font_v2.py` / `fix_pua.py` / `ui_charset.py` / `build_0.5.py` | root/r4-font 侧工具，本轮未改 |

## 关键实现点（复现/维护必读）

- **引用模型**：主串引用 = T1..T6 13,480 项（VA）+ 表外 45 处 VA（PH1）+ **461 处 file-offset-form**（PH1 `0x7de7xx–0x7e2xxx`/`0x7efxxx`，值=旧文件偏移）+ 空串目标（T2 377/T4 2/T5 40 → 统一改指 `0x5fd140`）+ 固定 other/ASCII 目标（±12 小串 + kanji/char/number/ascii，原址不动）。非对齐/内点/代码立即数均为巧合，不更新。详见 `analysis/r5_eboot_ui_report.md` §2。
- **布局**：27 个主串 run；无溢出 → preserve（原地写，不改指针）；有溢出 → 整 run pack（8B 优先，放不下 4B/2B/1B），更新该 run 全部引用。空串 `0x603ec8/0x649768/0x61a6f8` → `0x5fd140`（75 refs）。非主串/二进制/post-pool 不动。EUI-00617 修复后 run1 new_size=11,741。
- **输入**：`build` 默认读 `ui_new_strings.jsonl`（若存在 `ui_new_strings_final.jsonl` 则优先）。改译文时：改 `ui_formal_translated.jsonl`（或 `ui_dst_pua_fixed.json` FIX）→ 跑 `encode_ui.py` → `build` → `fakeself` →（经协调）`inject`。
- **注意**：`encode_ui.py` 中 `FIX.get(i, TR[i]["dst"])` 优先级高于 `ui_formal_translated`；EUI-00617 的 `new` 残留在 `ui_dst_pua_fixed.json`，已修。
- 本机 Python：`<HOME>
