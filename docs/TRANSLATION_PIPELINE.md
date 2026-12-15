# 翻译 / 编码 / 回写流水线

> 数据与脚本在仓库；构建产物（BNS/EBOOT/ELF/ISO/字体图集）不随仓库分发；复现见 [BUILD.md](BUILD.md)。

## 1. 文本分流

### 1.1 BNS（`work/translation/` + `work/r4/`）
- 源：`LINKDATA_PS3.BNS`（2002 条目；文本叶 + 内联）。
- 盘点：`work/r4/strings.jsonl`（16,908 行；`entry/path/abs/byte_len/category/inline/ruby/mode/old/new/changed`）。
- 译文：`work/translation/translations/bns_translated.jsonl`（11,863 行；`src/dst/category/...`；`request_id` 已移除）。
- 术语/人工修正：`glossary_r3.json`、`glossary_pilot.json`、`manual_fixes.jsonl`、`fix1/fix2.jsonl`、`translations/fix*.jsonl`；QA：`qa/`、`pilot_review.md`。
- 分片/清单：`splits/`、`bns_mt_worklist.jsonl`、`bns_complex_worklist.jsonl`、`bns_skip.jsonl` 等。
- 重建：`tools/r4/` → BNS full + 字体图集；R5 entry12 v2（`tools/r5/build_font_v2.py`）；输出 BNS v2（SHA `7bd87b6e…`）。

### 1.2 EBOOT UI（`work/r5/` + `work/r6/`）
- 源：EBOOT 主串池（ELF 约 `0x5FA430` 起）+ 固定表；盘点 7,974 行（可译 5,914）。
- 译文：`work/translation/translations/ui_formal_translated.jsonl`（5,914；`id/offset/text/dst/class/subclass/...`）。
- R5 编码：`work/r5/ui_new_strings.jsonl`（5,914；`old/new_bytes_hex`、`old/new_bytes_len`）；偏移/引用：`ui_new_offsets.jsonl`（7,973）、`_id_offsets.jsonl`、`ui_dst_pua_fixed.json`。
- 映射/字库：`char_mapping_v2.json`、`font_codes.json`、`ui_charset.json`、`carrier_v2_assignment.json`、`carrier_v2_table.tsv`、`glyph_restore_table.tsv`、`pua_auto.json`；`work/r4/char_mapping.json`、`charset.json`、`carrier_table.tsv`。
- 0.5-fix：`work/r6/overrides.py`（325 压缩）、`unfit349.jsonl`（原 349 超长）、`variantU_fit349.json`（最终 349）、`variantU_build.json`。

## 2. EBOOT 编码规则

- cp932 双字节码 + BNS v2 字形重映射/载体字；字体码表 `0x7F7770`（3,734 码）；`font_codes.json`、`char_mapping_v2.json`。
- 规则（`tools/r5/encode_ui.py`；`work/r6/fitlib.py` 复用）：
  - PUA（`U+E000`–`U+F8FF`）原样；
  - `[se]...[/]`/`[ss]...[/]`/`[sa]...[/]` 标签原样；
  - `%s/%d/%02d`、`＠voice`、`\n/\r/\t` 原样；
  - R5：普通 ASCII 映射全角（2B）；**0.5-fix 的 349 条压缩/标题使用 `enc_fit` 保留 ASCII 1B**（` - `、`LV1`、`%d` 等原宽，节省槽位）；
  - 中文经 `char_mapping_v2` 编码；`誾` 用码表特例 `FBA7`（非 `EE8B`）；
  - 校验：PUA 序列、token 序列、可编码、无未映射、`new_len ≤ old_len`。
- 字体图集：R4 625 载体 + 保护槽；R5 `entry12_v2.bin`（4,259,948B；+26 载体/12 alias；**不随仓库分发**）；映射表在 `glyph_restore_table.tsv`、`carrier_v2_table.tsv`、`font_v2_report.md`。

## 3. 0.5-fix UI 回写（U）

- 原版 ELF 布局/指针/引用/代码不动，只改字符串区：
  - 同形（2,699）不写；
  - 未压缩 fit（2,866）写 R5 `new_bytes_hex`，补 NUL；
  - 349 条超长写 `overrides.py`/标题原宽 fit 字节；
  - 2,060 非翻译保持原样。
- 输出 `variantU.elf` → `fakeself` → `variantU.BIN`；`build_0.5fix.py` 组装 folder/ISO；ISO 仅换 EBOOT。
- 禁止：重新使用 0.5 的布局重排/file-form 更新。

## 4. 349 条压缩

- 0.5/T 中 349 条 R5 译文 > 原槽位（+1:13、+2:235、+4:53、+6:28、+8:5、+10:5、其他 10）。
- 325 条人工压缩（`overrides.py`）+ 24 条 ` - ` 标题原宽 ASCII；`unfit_unresolved=0`。
- 语义较 R5 略简；改 `overrides.py` 后需重跑 `build_u.py`、校验、按 MEMO 测试。
- 压缩条目仍须保持 token/PUA/换行与原意；禁扩写单字/短标签。

## 5. MT 工具与密钥

- `tools/mt/`：TokenHub（OpenAI 兼容）客户端 + 清单/分片/合并/QA/重试；`mt_client.py` 的 base/model 仅公开地址/模型名。
- 密钥仅从环境变量：`TOKENHUB_API_KEY` 或 `TOKENHUB_KEY_FILE`（不得提交）；无默认密钥路径。
- 仓库数据已移除 `request_id`；不含请求/响应头或账号信息。

## 6. 数据说明

| 文件 | 说明 |
|---|---|
| `work/translation/translations/bns_translated.jsonl` | BNS 最终译文（11,863） |
| `work/translation/translations/ui_formal_translated.jsonl` | UI 最终译文（5,914） |
| `work/translation/translations/all_translated.jsonl` | BNS+UI+ruby 汇总（历史） |
| `work/translation/splits/`、`*.jsonl` | MT 清单/分片/重试（历史） |
| `work/r4/strings.jsonl` | BNS 源/译对照（16,908） |
| `work/r5/ui_new_strings.jsonl` | UI R5 编码（0.5-fix 基础） |
| `work/r5/ui_new_offsets.jsonl` | 0.5 新布局/引用模型（0.5-fix 不使用） |
| `work/r6/overrides.py` | 349 条压缩译文 |
| `work/r6/variantU_fit349.json` | 349 条最终写入记录 |
| `work/r6/fitlib.py` / `shorten_lib.py` | fit 编码/校验 |

## 7. 限制

- 固定/贴图/ruby/说话人名牌/读音/调试文本仍日文；简繁/借字混排；BNS 控制符/换行取舍；349 条压缩略简；75 条同形含假名专名；MT+人工未逐条母语审校（欢迎 PR，遵守 token/字节规则）。
