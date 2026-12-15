# R5 P0-1 合并 BNS+UI 字符映射 v2 与全量载体图集 entry12_v2 报告

生成脚本：`tools/r5/build_font_v2.py`（可复现；不改 R4 文件，不改 BNS/ISO）。

## 1. 产物

| 产物 | 大小 | 说明 |
|---|---|---|
| `work/r5/entry12_v2.bin` | 4,259,948 B | SHA-256 `1a5abdd04526c2f922675fe6d2e73cde107f5b58f16e3125e5f20152cc19e870`；G1T 0050 重解析通过 |
| `work/r5/char_mapping_v2.json` | 343,317 B | R4 `char_map` 不变 + UI 映射 + 12 冲突修复 + alias/glyph_restore + protect/spare/entry12_v2_sha256 |
| `work/r5/font_v2_verify.json` | 36,903 B | 机器可读校验证据 |
| `work/r5/font_v2_preview.png` | 468,926 B | 26 新载体 + 12 恢复 + UI 样文 |
| `work/r5/carrier_v2_table.tsv` | 1,735 B | 26 新载体平表（含 MAE） |
| `work/r5/glyph_restore_table.tsv` | 660 B | 12 恢复字形平表 |
| `work/r5/ui_new_strings.jsonl` | 2,221,002 B | root 用最终 mapping 重跑 `tools/r5/encode_ui.py` 刷新（5,914 行）；本脚本模拟编码逐行一致、未覆盖 |

- R4 基线：`work/r4/entry12_full.bin` SHA-256 `429230abc04c88190a482f0401c83cb33272f24563c175a033059341ac27293a`（未改动）；原始 entry12 SHA-256 `4076807174afd2f319242212442cb1d1343f53c646c02024a579e1870a87370c`。
- 输出 `entry12_v2.bin`：4,259,948 B，SHA-256 `1a5abdd04526c2f922675fe6d2e73cde107f5b58f16e3125e5f20152cc19e870`；G1T `0050`（4×1024² + 1×256² DXT5；fsize=end）。

## 2. 关键发现：12 个 UI 目标与 R4 载体冲突（必须修复）

R4 为 BNS 把 625 个 spare 槽重绘成缺失简体字，其中 12 个槽的显示字恰好被 R5 UI 用作映射目标；若按 03:37 版 v2 映射编码，UI 会显示 R4 重绘的**错误字形**：

| UI 类别 | UI 源字 | 原 v2 目标 | 目标槽 | R4 槽内实际字形 | R4 槽内字形（错误显示） | UI 出现 | 解码 MAE（R4 槽 vs 原字形） |
|---|---|---|---|---|---|---|---|
| ASCII 全角 | `v` | `ｖ` | 203 | **绑** | `v`→会显示「绑」 | 19 次 | 75.54 |
| ASCII 全角 | `.` | `．` | 4 | **啊** | `.`→会显示「啊」 | 3 次 | 82.98 |
| ASCII 全角 | `w` | `ｗ` | 204 | **羁** | `w`→会显示「羁」 | 2 次 | 96.83 |
| ASCII 全角 | `N` | `Ｎ` | 169 | **喊** | `N`→会显示「喊」 | 1 次 | 82.17 |
| direct | 惠 | 惠 | 3443 | **揍** | 「惠」→会显示「揍」 | 3 次 | 91.97 |
| direct | 鞘 | 鞘 | 1764 | **噜** | 「鞘」→会显示「噜」 | 1 次 | 92.98 |
| borrow | 页→頁 | 頁 | 2863 | **讥** | 「页」→会显示「讥」 | 20 次 | 92.54 |
| borrow | 庙→廟 | 廟 | 2762 | **芒** | 「庙」→会显示「芒」 | 6 次 | 84.22 |
| borrow | 蓝→藍 | 藍 | 3191 | **鲑** | 「蓝」→会显示「鲑」 | 4 次 | 94.01 |
| borrow | 吨→噸 | 噸 | 2501 | **瑕** | 「吨」→会显示「瑕」 | 2 次 | 70.5 |
| borrow | 泼→溌 | 溌 | 2650 | **绚** | 「泼」→会显示「绚」 | 2 次 | 87.68 |
| borrow | 轴→軸 | 軸 | 1528 | **驒** | 「轴」→会显示「驒」 | 2 次 | 79.17 |

样例：`Lv上升` 会显示成「L绑上升」（v→ｖ），`new 武将`→「ne羁 武将」（w→ｗ），`...烦恼`→「啊啊啊烦恼」（.→．），`步行IN_R`→「步行I喊_R」（N→Ｎ），`优惠价格`→「优揍价格」（惠），`寺庙`→「寺芒」（庙→廟），`卷轴`→「卷驒」（轴→軸），`页面翻页`→「讥面翻讥」（页→頁），`活泼`→「活绚」（泼→溌），`吨吨`→「瑕瑕」（吨→噸），`鞘`→「噜」，`蓝色`→「鲑色」（蓝→藍）。

**修复**：从**原始 entry12** 复制这 12 个原字形的 DXT5 块（每字 64 块 = 1,024 B）到 12 个 alias 槽，并把 UI 映射指向 alias 显示字；**不改 R4 625 载体、不改 R4 protected 2,760 槽、不改 root 26 槽分配**。alias 显示字取 root `spare_v2` 中 26 个新载体之后的 12 个真 spare：`勺匂匙匡匪卒卵厘叙吻哩唆`（按 `spare_v2` 排序顺序）。

| 类别 | UI 源字 | 原字形 | R4 错字 | 源槽 | alias 字 | alias 槽 | cp932 | 恢复校验 |
|---|---|---|---|---|---|---|---|---|
| ascii | v | ｖ | 绑 | 203 | 勺 | 1567 | 0x8ED9 | RGBA diff 0 ✅ |
| ascii | . | ． | 啊 | 4 | 匂 | 2535 | 0x93F5 | RGBA diff 0 ✅ |
| ascii | w | ｗ | 羁 | 204 | 匙 | 1412 | 0x8DFA | RGBA diff 0 ✅ |
| ascii | N | Ｎ | 喊 | 169 | 匡 | 953 | 0x8BA7 | RGBA diff 0 ✅ |
| direct | 惠 | 惠 | 揍 | 3443 | 匪 | 2695 | 0x94D9 | RGBA diff 0 ✅ |
| direct | 鞘 | 鞘 | 噜 | 1764 | 卒 | 2092 | 0x91B2 | RGBA diff 0 ✅ |
| borrow | 页 | 頁 | 讥 | 2863 | 卵 | 3187 | 0x9791 | RGBA diff 0 ✅ |
| borrow | 庙 | 廟 | 芒 | 2762 | 厘 | 3250 | 0x97D0 | RGBA diff 0 ✅ |
| borrow | 蓝 | 藍 | 鲑 | 3191 | 叙 | 1688 | 0x8F96 | RGBA diff 0 ✅ |
| borrow | 吨 | 噸 | 瑕 | 2501 | 吻 | 2837 | 0x95AB | RGBA diff 0 ✅ |
| borrow | 泼 | 溌 | 绚 | 2650 | 哩 | 2991 | 0x9689 | RGBA diff 0 ✅ |
| borrow | 轴 | 軸 | 驒 | 1528 | 唆 | 1342 | 0x8DB4 | RGBA diff 0 ✅ |

## 3. 映射 v2（`char_mapping_v2.json`）

| 字段 | 数量 | 说明 |
|---|---|---|
| `char_map` | 3,244 | **R4 原样**（与 `work/r4/char_mapping.json.char_map` 逐项相等） |
| `ui_reuse` | 1877 | UI 用字在 R4 char_map 中 → R4 映射目标（含 `·`→`・`、`—`→`―`；其中 171 个经 R4 载体渲染，正确） |
| `ui_direct` | 92 | UI 用字在字库 → 原字；其中 **惠、鞘** 2 个指向 alias 显示字（原字形恢复） |
| `ui_borrow` | 21 | 借字 → 目标字；其中 **庙/吨/泼/蓝/轴/页** 6 个指向 alias 显示字（原 廟/噸/溌/藍/軸/頁 字形恢复） |
| `ui_new_carrier` | 26 | UI 新缺失字 → carrier 显示字（root `carrier_v2_assignment` 原样） |
| `ui_total_map` | 2016 | UI 非 ASCII 2,016 字全映射（供 UI 编码） |
| `total_map` | 3383 | BNS+UI 并集（3,244 + 139 UI 新增） |
| `ascii_fullwidth` | 69 | BNS 48 ∪ UI 55 = **69**（并集，供任何编码器安全使用；4 项 override 指向 alias） |
| `ascii_fullwidth_ui` | 55 | UI 55 键（root 口径；4 项 override：`.`→匂、`N`→匡、`v`→勺、`w`→匙） |
| `ascii_fullwidth_bns` | 48 | BNS 48 键（与 R4 完全相同；14 个 BNS-only 键不在 UI 55 中） |

说明：root 口径的 UI ASCII 全角 55 键中，47 项保持原全角字（均受保护），4 项（`. N v w`）因原全角字槽位已被 R4 载体占用而改用 alias 显示字；编码后仍是 2 字节 cp932，**字节长度不变**。BNS 48 键与 UI 55 键并集为 69（重叠 34），`ascii_fullwidth` 给并集；UI 编码器只需 UI 55 键（`ascii_fullwidth_ui`），BNS 仍可用 R4 48 键（`ascii_fullwidth_bns`）或并集。

## 4. 保护集 / spare（与 root 口径对账）

| 项目 | 数量 | 说明 |
|---|---|---|
| R4 protected 槽 | 2,760 | 逐字节保留；v2 与 R4/原始 RGBA 差异 0 |
| R4 625 载体槽 | 625 | 逐字节保留；v2 与 R4 RGBA 差异 0 |
| UI 额外保护（direct/borrow 落在 R4 未用 spare） | 10 | `券嶺巷曇械槽橘欄熔磁`（7 direct + 3 borrow 目标；原字形完好，保护） |
| 12 alias 槽 | 12 | 恢复原字形；保护（不允许再被占用） |
| **protect_v2（frozen，含 R4 载体）** | **3,407** | 2,760 + 625 + 10 + 12；`protect_v2` 列表 / `protect_v2_slots` |
| 26 新载体槽 | 26 | root 分配（`ui_new_carrier_slots`）；重绘 |
| **spare_v2 剩余** | **301** | `spare_v2_remaining`（301 个汉字） |
| 合计 | 3,734 | 3,407 + 26 + 301 |

**与 root 口径对账**：root `protect_v2_count=3,395`（R4 2,760 + R4 目标/载体 625 + UI 额外 10；即 `protect_v2` 在 root 处含 R4 载体）与 `spare_v2` 339 = 26 新载体 + 12 alias + 301 剩余 + **0**；`protect_v2_extended_count=3,407` 是加上 12 alias 后的冻结槽总数。`char_mapping_v2.json` 保留 root 字段 `protect_v2_count`/`spare_v2`/`ui_new_carrier_slots`/`new_carrier_to_slot`，并新增 `protect_v2`（3,407 列表）、`protect_v2_breakdown`、`spare_v2_remaining`(301)、`alias_*`、`glyph_restore`。

## 5. 图集 entry12_v2 构建

- 基于 `work/r4/entry12_full.bin`（4,259,948 B，SHA `429230abc04c88190a482f0401c83cb33272f24563c175a033059341ac27293a`）就地 patch：
  - **26 个新载体**：按 root `ui_new_carrier`/`ui_new_carrier_slots`（售→丁 slot2256、兑→丙 2850、瞩→乍 2515、钥→乞 1212、屐→乾 761、碌→亙 3336、浏→亜 381、嘀→亥 451、屿→伶 3266、兹→侮 2808、鹭→俄 636、堇→倖 1218、钧→倣 2903、骷→倹 1118、髅→偵 2329、钏→傍 2939、绯→億 583、鸢→儲 3069、鸱→冴 1387、筱→凸 2492、诘→凹 564、莳→刊 765、绀→剖 2940、翩→剤 1382、跌→劉 3213、袜→勅 2288），用 `render_glyph(target, 30, 'Medium')` 渲染（Noto Sans SC VF、32×32、1px margin），DXT5 alpha 块编码（白 RGB、8 级 alpha）写入对应 64 块；
  - **12 个 alias 槽**：从**原始 entry12** 复制对应原字形的 64 个 DXT5 块（逐字节复制，0 误差）。
- 共触及 38 槽 × 64 = **2,432** 个 DXT5 块（允许范围 38,912 B）；块级比对：**2,368/2,432** 块与 R4 不同，差异字节 **17,186** B（其余字节相同）；page4、header、纹理信息与未触及槽逐字节不变。

## 6. 校验结果

| 校验项 | 结果 |
|---|---|
| 输出大小 4,259,948 B / G1T 0050 重解析 | ✅ 4,259,948 B，4×1024² + 1×256² |
| R4 protected 2,760 槽 vs R4 / 原始 | ✅ alpha 最大差 0、RGBA 最大差 0（2,826,240 px 逐槽解码比对；0 差异像素） |
| R4 625 载体槽 vs R4 | ✅ RGBA 最大差 0（逐槽解码比对；字节亦逐块相同） |
| 未触及 311 槽（301 剩余 spare + 10 UI 额外保护） | ✅ 与 R4/原始 RGBA 最大差 0 |
| 12 alias 恢复 | ✅ 每个 alias 槽与原始对应槽 RGBA 最大差 0；R4 源槽仍保留 R4 载体字形；alias 槽相对 R4 已改变 |
| 26 新载体 | ✅ 26/26 解码非空、alpha 相对 R4 旧字形改变、更接近目标字；MAE 均值 **1.769** / 中位 1.761 / P95 2.527 / 最大 2.741（/255），单像素最大 \|Δ\|=18 |
| 端到端 UI 字形（2,016 非 ASCII + 55 ASCII 全角） | ✅ 0 errors；明细：reuse 经 R4 载体渲染 MAE（171 字，最大 2.978）、reuse 原字形 =0（1706）、direct 原字形 =0（90）、direct 恢复 =0（2）、borrow 原字形 =0（15）、borrow 恢复 =0（6）、new carrier MAE（26 字）、ASCII 原字形 =0（51）、ASCII 恢复 =0（4） |
| UI 映射覆盖 | ✅ 2,016/2,016 UI 非 ASCII 字符全部映射；映射目标均在字库且 2 字节 cp932；PUA 18 码不映射（原样透传）；另 `ui_dst_pua_fixed.json` 引入的 1 个额外字符 `　`(U+3000, 8 处) 已由 R4 `char_map` 直接覆盖（原字形，保护） |
| UI 编码模拟（对齐 root 03:44 版 `encode_ui.py`） | ✅ 5,914 行 0 errors；PUA 顺序/多重集、`[tags]`/`%s`/`＠` token 保持；总字节 **98,496** = 旧 `ui_new_strings.jsonl` 实际总量（逐行长度全同）；与当前 `ui_new_strings.jsonl` 逐行字节一致。注：`ui_charset.new_trans_bytes_est` 87,252 是低估（其 `elen()` 对 raw dst 用 cp932 `replace`，把 4,218 行中不可编码简体字按 1B 计；实际编码 2B） |
| vs `ui_new_strings_old.jsonl`（03:37 旧映射） | ✅ 5,914 行长度全部相同、总量不变（98,496 B）；**51 行** hex 变化 = **45 行** alias 冲突修复（`. N v w 惠 鞘 庙 吨 泼 蓝 轴 页`）+ **6 行** `誾` 表码修正（canonical EE8B → EBOOT FBA7，root 03:44 版编码器；`EUI-02717、EUI-07331、EUI-07382、EUI-07483、EUI-07492、EUI-07773`）；EBOOT pool 布局不受影响 |

## 7. UI 编码影响（`ui_new_strings.jsonl`）

root 已用修正后的 `char_mapping_v2.json` 重跑 `tools/r5/encode_ui.py`（03:44 版，显示字优先 EBOOT 表码 `work/r5/font_codes.json`）；本脚本独立模拟同一编码规则并逐行比对（一致，未覆盖文件）：

- 5,914 行全部编码成功，0 errors；PUA 图标字节、`[tags]`、`%d/%s`、`＠` token 与原文一致。编码器（root 03:44 版 `encode_ui.py`）对显示字优先使用 EBOOT 字库表码（`work/r5/font_codes.json`）：`誾`=FBA7（canonical EE8B）、`ⅰ`=FA40（canonical EEEF）。本脚本模拟编码与当前 `ui_new_strings.jsonl` 逐行逐字节一致。
- 与 `ui_new_strings_old.jsonl`（03:37，旧映射+旧编码器）相比：**行数、每行 new_bytes_len、总字节数（98,496 B）完全一致**；**51 行** `new_bytes_hex` 改变：
  - **45 行** alias 冲突修复（含 `. N v w 惠 鞘 庙 吨 泼 蓝 轴 页` 的行；旧映射会显示成 R4 载体错字），ID 见 `font_v2_verify.json.ui_encoding.affected_rows.ids`；
  - **6 行** `誾` 表码修正（`EUI-02717, EUI-07331, EUI-07382, EUI-07483, EUI-07492, EUI-07773`）：旧编码器用 canonical EE8B，root 03:44 版改用 EBOOT 表码 FBA7（均 2 字节，长度不变），与 alias 修复无关。
- 本次脚本运行时，`ui_new_strings.jsonl` 已由 root 用最终 alias 映射刷新（内容与本脚本预期逐字节一致，SHA-256 `7d0633f3832ea087f12450e96d3dd01d83faaa87e99999a384a6146fd25b3f19`），故脚本未再覆盖（`skipped=True`）。
- 因此 r2-eboot-ui 的 EBOOT 池布局/长度计算无需改动，只需用新的 `ui_new_strings.jsonl` 重新生成 `EBOOT_ui_full.BIN`（若已按旧文件构建，请重建一次）。

## 8. 预览图

`work/r5/font_v2_preview.png`（468,926 B）：① 26 新载体 before→after（R4 旧字形 → 重绘目标，含 slot/cp932/MAE）；② 12 个原字形恢复（左=R4 槽错误字形，右=原字形恢复，含 R4 错字、alias 槽、cp932）；③ 15 条真实 UI 译文样文（用 entry12_v2 解码 alpha 合成；颜色区分 reuse/direct/borrow/new carrier/restored/ASCII/tag·PUA）。

## 9. 复现与限制

```bash
<HOME> tools/r5/build_font_v2.py
```

限制与说明：

1. **不改 R4 文件**：`work/r4/entry12_full.bin`、`work/r4/char_mapping.json` 未改动；R4 625 载体与 R4 protected 2,760 槽在 v2 中逐字节保留（0 差异）。
2. **12 个 alias 槽占用原 R4 未用 spare 汉字**（`勺匂匙匡匪卒卵厘叙吻哩唆`）：这些字在 BNS 新文本与 UI 译文中均未使用；其槽位现存放恢复的原字形（`．Ｎｖｗ惠鞘噸廟溌藍軸頁`），不再显示原汉字；如未来文本用到这些字需重新规划。
3. **PUA 图标**（18 个码，93 行）不经字库：`encode_ui.py` 原样输出 cp932 用户定义区字节；图集不含这些图标字形，EBOOT 侧由原 PUA 机制/图片资源处理（r2-eboot-ui 负责）。预览图中以 □ 灰字示意。
4. **ASCII 全角**：UI 55 键中 4 项（`. N v w`）映射到 alias 显示字（原字形恢复），编码后仍 2 字节；其余 51 项使用原全角字形（受保护）。`ascii_fullwidth` 给 BNS 48 ∪ UI 55 = 69 键；如代码按 UI 口径计 55，请用 `ascii_fullwidth_ui`。
5. **root 的 26 槽分配原样采用**，未重新分配；`spare_v2`（root 339 列表）保留；实际剩余 spare 为 `spare_v2_remaining` 301（339 − 26 新载体 − 12 alias）。
6. **name_kanji 等未盘点表**仍可能含 R4 已重绘的 625 个载体字（R4 已知取舍延续；R4 protected 2,760 保持不动）；本轮 UI 译文中已核对所有用字字形正确。
7. 未运行 RPCS3/未构建 EBOOT；`work/r5/EBOOT_ui_full.BIN` 由 root/r2-eboot-ui 用刷新后的 `ui_new_strings.jsonl` 构建。
8. **载体/alias 方案的文本字节**：`ui_new_strings.jsonl` 解码后的 cp932 文本会出现 carrier/alias 显示字（如 `Ｌ勺上升`=Lv、`優匪`=优惠、`寺厘`=寺庙、`木乾`=木屐、`Ｉ匡＿Ｒ`=IN_R、`叙色`=蓝色），这是载体方案正常现象——对应槽在 `entry12_v2.bin` 中渲染为目标字形；不要以“解码文本是否可读”判断正确性，应以槽位/字形校验（§6 端到端检查）和实机截图为准。

## 10. 附录：26 新载体表

| 目标字 | carrier | slot | cp932 | page | MAE | 最大误差 |
|---|---|---|---|---|---|---|
| 售 | 丁 | 2256 | 0x929A | 2 | 1.431 | 18 |
| 兑 | 丙 | 2850 | 0x95B8 | 2 | 1.425 | 18 |
| 瞩 | 乍 | 2515 | 0x93E1 | 2 | 2.227 | 18 |
| 钥 | 乞 | 1212 | 0x8CEE | 1 | 1.604 | 18 |
| 屐 | 乾 | 761 | 0x8AA3 | 0 | 1.9 | 18 |
| 碌 | 亙 | 3336 | 0x9869 | 3 | 2.154 | 18 |
| 浏 | 亜 | 381 | 0x889F | 0 | 1.191 | 18 |
| 嘀 | 亥 | 451 | 0x88E5 | 0 | 1.756 | 18 |
| 屿 | 伶 | 3266 | 0x97E0 | 3 | 1.32 | 18 |
| 兹 | 侮 | 2808 | 0x958E | 2 | 2.172 | 18 |
| 鹭 | 俄 | 636 | 0x89E2 | 0 | 2.607 | 18 |
| 堇 | 倖 | 1218 | 0x8CF4 | 1 | 0.91 | 18 |
| 钧 | 倣 | 2903 | 0x95ED | 2 | 1.766 | 18 |
| 骷 | 倹 | 1118 | 0x8C90 | 1 | 1.84 | 18 |
| 髅 | 偵 | 2329 | 0x92E3 | 2 | 2.229 | 18 |
| 钏 | 傍 | 2939 | 0x9654 | 2 | 1.36 | 18 |
| 绯 | 億 | 583 | 0x89AD | 0 | 1.773 | 18 |
| 鸢 | 儲 | 3069 | 0x96D7 | 2 | 2.008 | 18 |
| 鸱 | 冴 | 1387 | 0x8DE1 | 1 | 2.284 | 18 |
| 筱 | 凸 | 2492 | 0x93CA | 2 | 1.701 | 18 |
| 诘 | 凹 | 564 | 0x899A | 0 | 1.072 | 17 |
| 莳 | 刊 | 765 | 0x8AA7 | 0 | 1.553 | 18 |
| 绀 | 剖 | 2940 | 0x9655 | 2 | 1.437 | 18 |
| 翩 | 剤 | 1382 | 0x8DDC | 1 | 2.741 | 18 |
| 跌 | 劉 | 3213 | 0x97AB | 3 | 2.012 | 18 |
| 袜 | 勅 | 2288 | 0x92BA | 2 | 1.515 | 18 |

## 11. 附录：12 恢复字形表

| 类别 | UI 字 | 原字形 | R4 错字 | 源槽 | alias | alias 槽 | cp932 | 恢复 RGBA 差 |
|---|---|---|---|---|---|---|---|---|
| ascii | v | ｖ | 绑 | 203 | 勺 | 1567 | 0x8ED9 | 0 |
| ascii | . | ． | 啊 | 4 | 匂 | 2535 | 0x93F5 | 0 |
| ascii | w | ｗ | 羁 | 204 | 匙 | 1412 | 0x8DFA | 0 |
| ascii | N | Ｎ | 喊 | 169 | 匡 | 953 | 0x8BA7 | 0 |
| direct | 惠 | 惠 | 揍 | 3443 | 匪 | 2695 | 0x94D9 | 0 |
| direct | 鞘 | 鞘 | 噜 | 1764 | 卒 | 2092 | 0x91B2 | 0 |
| borrow | 页 | 頁 | 讥 | 2863 | 卵 | 3187 | 0x9791 | 0 |
| borrow | 庙 | 廟 | 芒 | 2762 | 厘 | 3250 | 0x97D0 | 0 |
| borrow | 蓝 | 藍 | 鲑 | 3191 | 叙 | 1688 | 0x8F96 | 0 |
| borrow | 吨 | 噸 | 瑕 | 2501 | 吻 | 2837 | 0x95AB | 0 |
| borrow | 泼 | 溌 | 绚 | 2650 | 哩 | 2991 | 0x9689 | 0 |
| borrow | 轴 | 軸 | 驒 | 1528 | 唆 | 1342 | 0x8DB4 | 0 |

## 12. 附录：UI 样文（预览图 ③）

| 样文 | 说明 | 渲染分类统计 |
|---|---|---|
| 这次将说明第一个[ss]成长[/]。 / 成长指的是设施的Lv上升。 / Lv最多可上升至[ss]3[/]。 | v×2 恢复原全角ｖ；[ss] tag 保持 ASCII | ascii 3 · keep 4 · restored 2 · reuse 29 |
| 不存在可供选择的 new 武将。 / 请从「武家宅邸」选择「武将编辑」 / 来创建 new 武将 | w×2 恢复原全角ｗ；new carrier | ascii 8 · restored 2 · reuse 32 |
| 步行IN_R | N 恢复原全角Ｎ | ascii 3 · restored 1 · reuse 2 |
| ...烦恼的事，能否请您听听呢？ / 铁匠铺的炉子状态不佳，我正打算修理时 / 却发现拿不到用于炉子修理的真砂 | .×3 恢复原全角． | direct 2 · restored 3 · reuse 44 |
| 部分商品正以优惠价格提供！ | 惠 还原原字形（R4 槽原为「揍」） | restored 1 · reuse 12 |
| 寺庙 | 庙→原「廟」字形（R4 槽原为「芒」） | restored 1 · reuse 1 |
| 卷轴 | 轴→原「軸」字形（R4 槽原为「驒」） | restored 1 · reuse 1 |
| 活泼 | 泼→原「溌」字形（R4 槽原为「绚」） | restored 1 · reuse 1 |
| 页面翻页 | 页→原「頁」字形（R4 槽原为「讥」） | restored 2 · reuse 2 |
| 吨吨 | 吨→原「噸」字形（R4 槽原为「瑕」） | restored 2 |
| 鞘 | 鞘 还原原字形（R4 槽原为「噜」） | restored 1 |
| 位于画面左下方的蓝色圆环进度条 / 称为[se]“练技条”[/]。 | 蓝→原「藍」字形（R4 槽原为「鲑」） | keep 2 · restored 1 · reuse 22 |
| 兑换商 | new carrier 兑→丙 | carrier 1 · reuse 2 |
| 出售装备物品 | new carrier 售→丁 | carrier 1 · reuse 5 |
| 可以强化附加在木屐上的技能 | new carrier 屐→乾 | carrier 1 · reuse 12 |
