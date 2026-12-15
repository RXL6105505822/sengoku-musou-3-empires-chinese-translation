# R5 P0-2：EBOOT UI 全量汉化回写（字符串池重排 + 引用更新 + fake SELF + RPCS3 实机）

> 任务：`task-11`（R5 P0-2；执行：`r2-eboot-ui`）
> 日期：2026-12-15（Asia/Hong_Kong）
> 输入：`work/ui/eboot_ui_inventory.jsonl`（R3 正式盘点 7,974 行 / 5,914 可译）、`work/r5/ui_new_strings.jsonl`（root 最终编码，含 EUI-00617 修复，5,914 行；old 120,221B → new 98,480B）、`work/r5/char_mapping_v2.json`（SHA `e220ba9b…b6fb`）、`work/r5/entry12_v2.bin`（SHA `1a5abdd0…e870`）、`work/test_iso/sm3e_bns_v2.iso`（SHA `aca89dec…bfa2`）
> 环境：RPCS3 `v0.0.44-20769-33afa21f`（`rpcs3_sandbox_workaround.exe`；官方 exe 未动）Vulkan 窗口模式 1280×720；原始 ISO/`<SM3E_FILES>` 只读，未改。
> **结论**：**EBOOT UI 5,914 条全量回写完成**（`EBOOT_ui_full.elf` / `EBOOT_ui_full.BIN`）；引用模型查清并全量更新：**T1..T6 13,480 项 + 表外 45 处 VA 引用 + 461 处“文件偏移形式”引用（新发现，397 处更新）+ 75 处空串重映射**；未译/reading/调试/post-pool/kanji/char/number/ASCII/二进制全部原样保留；fake SELF 通过 RPCS3 `MakeElf` 模拟校验；**RPCS3 实机已确认 EBOOT 正文类 UI 中文正常渲染**（trophy 对话框、AutoSave 提示、读档完成提示、主菜单特典弹窗正文、設定確認问句），无崩溃/花屏/缺字。主菜单 brush 标签、刷字标题、難易度选项等为**烘焙图片/另一套资源**（非 EBOOT 文本），仍日文 → 需 R6 图片资源本地化（见 §7）。

> 注意：本报告中的 `EBOOT_ui_full.elf/.BIN` SHA 为**最终版**（含 file-offset-form 修复 + EUI-00617 修复）。**RPCS3 已有截图（`r5_ui_cold` / `r5_ui_full` / root `r5_root_ui`）使用的是旧 BIN `5724dda5…`（file-offset-form 修正前、EUI-00617 未修）**；旧 BIN 已能证明 EBOOT 中文渲染/引用/布局可用；offset 表引用的 397 个串在旧 BIN 下可能仍日文/错位（新 BIN 已修，离线校验通过）。新 BIN 的 ISO 注入与（若时间允许）补跑见 §6。

---

## 1. 交付物（最终 SHA）

| 产物 | 大小 | SHA-256 | 说明 |
|---|---:|---|---|
| `work/r5/EBOOT_ui_full.elf` | 8,577,560 | **`7c383128e8196d2711e0a1d1129d5776fdd883aaaa269256adaca912ea5c4781`** | 全量 UI 汉化后的 ELF（仅 .rodata 主串 run + PH1 引用变化；ELF 大小/节/头不变） |
| `work/r5/EBOOT_ui_full.BIN` | 8,579,992 | **`723a23536be5f74948585570d0ba30e31ef8eeeba42a369cd0011b8a45ef8ccd`** | E1 fake/debug SELF（`se_flags=0x8013`；RPCS3 用；真机不可用） |
| `work/r5/ui_new_strings.jsonl` | 2,220,966 | `9ce4f81a5e5d9c6d137e3344da86c569363ef214406b1d1f52e8e934e6550e3b` | 最终编码（5,914 行；new 98,480B；EUI-00617 已修 70B）；由 `tools/r5/encode_ui.py` 生成 |
| `work/r5/ui_new_offsets.jsonl` | — | — | 逐行 old/new offset/VA、run、对齐、bytes、class、old/new text 映射（7,973 行 in-run + 1 boundary fixed） |
| `work/r5/eboot_ui_apply_report.json` | — | — | 构建/校验全量报告（verify.ok=true） |
| `work/r5/selftest_report.json` | — | — | identity/subset/force-pack 自测（pass=true） |
| `work/r5/fakeself_report.json` | — | — | fake SELF 构建 + 模拟 MakeElf 校验（pass=true） |
| `work/r5/ref_model.json` | — | — | 引用模型分析原始数据（VA/非对齐/file-form/interior/代码扫描） |
| `work/test_iso/sm3e_ui_full.iso` | 7,892,107,264 | `4f75855642a4595b9885ba33bc447b2d1ff3043c44a9d6d33f07fc785d2ffc29` | **旧 BIN（`5724dda5…`）状态**，用于 `r5_ui_cold`/`r5_ui_full`/`r5_root_ui` 实机；按 lead 协调**未再注入**；root 以新 BIN `723a2353…` 构建 0.5。基于 `sm3e_bns_v2.iso` 仅替换 EBOOT.BIN 区；`sm3e_bns_v2.iso` 未改 |
| `tools/r5/eboot_ui_apply.py` | — | — | 构建/自测/fake SELF/ISO 注入/校验全流程脚本（可复现） |
| `tools/r5/ref_model.py` | — | — | 引用模型分析脚本 |

输入/依赖未改：`work/extracted/.../EBOOT.elf`（SHA `20df4af4…a637`）、`EBOOT.BIN`（`85771649…35d1`）、`work/r5/entry12_v2.bin`（`1a5abdd0…e870`）、`work/r5/char_mapping_v2.json`（`e220ba9b…b6fb`，我未改）、`work/test_iso/sm3e_bns_v2.iso`（`aca89dec…bfa2`）、`sm3e_bns_full.iso`、`sm3e_bns_eqlen.iso`、原 ISO（`a2098634…`）均未改。

---

## 2. 引用模型（全量扫描结论；`tools/r5/ref_model.py` + 补充扫描）

EBOOT ELF：VA = 文件偏移 + `0x10000`；UI 主串池 `0x5fa430–0x64a74b`（`0x64a750` 起为 post-pool ASCII/键/指针表）；PH1 data `0x7c0000–0x82b0bc`。

### 2.1 主串引用只有两类（外加空串重映射）

| 引用形式 | 数量 | 位置 | 处理 |
|---|---:|---|---|
| **VA 形式**（u32 = VA = old_off+0x10000）在 T1..T6 | 13,480 表项（T1 512、T2 8,216、T3 452、T4 71、T5 3,953、T6 276） | `0x7c0738`/`0x7c4574`/`0x820edc`/`0x8216f4`/`0x829a54`/`0x82ad4c` | 全部校验目标合法（main/固定 other/空串 0x5fd140/固定小串）；指向 moved 行的表项全部更新 |
| **VA 形式**表外（PH1 data 小表） | **45** | `0x7c4b68`(×2 标题)、`0x7e33fc/0x7e3404/0x7e342c`(debug)、`0x7ec5c4…0x7ee558`(状态标签)、`0x7f0294`(标题)、`0x82a274–0x82a2dc`(help 标题表 23 项，含 `侵攻戦について` @`0x82a2ac`) | 全部快照并更新（moved 的 29 处更新；其余目标在 preserved run 不变） |
| **文件偏移形式**（u32 = old file offset；**本轮新发现**） | **461** | PH1 data `0x7de000–0x7e2fff`（59+164+126+100+10 处）+ `0x7ef000` 2 处；所在表位于 `0x7de788–0x7e2xxx`/`0x7ef0xx` | 全部快照；目标 moved 397 → 更新为 new file offset；目标 preserved 64 → 不变 |
| 空串目标（指向 NUL 位置） | T2 377（0x5fd140×331 + 间隙 0x603ec8×33 等 46）、T4 2（0x649768）、T5 40（0x61a6f8） | 表内 | 非 0x5fd140 的 75 个引用统一改指固定空槽 `0x5fd140`（VA `0x60d140`，kanji 表全零槽，永不修改） |
| 固定小 ASCII/符号目标 | T2 12 处（`ＶＳ`/`－－`/`＋%d`/`％`/`（%s）\n` 等）+ T5 5 单字（`! ? , . )`）+ T6 4（`Pos/LookAt/UpAxis/Clip`）+ other 池（kanji 3,236、char 336、number 303、ascii 2,883） | 固定区/间隙 | 原地址不动；表中指向它们的项保持不变 |

> **file-form 发现过程**：R3 只扫了 VA（inventory `ref_count` 仅对齐 VA）；本轮全量扫描对齐 u32 时发现 461 个值恰为**旧串文件偏移**（不是 VA）。经上下文核对：位置集中在 `0x7de7xx–0x7e2xxx`，目标为 menu label 153、system dialog 130、help description 49、name title 33、facility reading 29、template message 24、help profile 14、system message 10、button guide 7、help_template 6、tutorial message 4、placeholder dummy 2；无歧义（`both=0`：file-form 值域 0x6034a0–0x60a3d0 与 VA 值域不相交；且不在 T1..T6 内）。**旧 BIN 未更新这 461 处 → 其中 397 个 moved 目标在旧 BIN 下会读到旧位置（内容已变/为 0）或日文**；新 BIN 已全部更新并校验。

### 2.2 已排除的伪引用（不更新）

- **非对齐 4B 命中**：2,318 处（371 个串）——经上下文核对为 PPC 指令跨边界/字节巧合（如 `0xced29` 的 `00 63 7a d0` 来自指令 `ec00637a`+`d0030000`；`0x243`、`0x5bf1a` 等同理），**不更新**。
- **interior（池内非起点的对齐 u32）**：2,767 处，2,763 处不落在任何已知串内（多为指向 ASCII/二进制/数据表的指针）；仅 4 处落在已知串内 —— `0x5f2b18/0x5f2b58`（rodata u16 表 `00 61 00 62 00 63…` 巧合）、`0x7f9520`（u16 表巧合）、`0x82ddf4`（shstrtab 巧合），均非真实字符串指针。
- **代码立即数/基址索引**：扫描 SH2 code（0x240–0x5bc314）`lis/addis` hi `0x60–0x65` 共 89 条（88 条 `ra=0` + 1 条 `addis r9,r24,0x62`）。逐条检查：`0x389e78 addis r9,r24,0x62; addi r9,r9,-0x5800` 实际计算 `(r9 & 0xff9e5800) + 0x61a800` → 结果只可能为 `0` 或常量 `0x61a800`（hash/标志 idiom，非指针；`0x61a800` 无任何数据引用）；28 条 `lis r28,0x64` 后 `lwz …,0(r28)` 访问 `0x640000`=file `0x630000` 的**浮点表**（`3f22f983…`），非字符串。**结论：无代码立即数或 base+index 直接寻址主串**（所有串间访问走指针表；表本身不移动）。
- **156 条 "unreferenced"**（R3 口径）：`item_name` 53、`item_reading` 48、`army_name` 33、`debug_message` 13、`menu label` 9 —— 本轮 VA+file-form+非对齐+代码扫描后仍无任何引用；他们随所在 run 平移/翻译（内容保留），若存在隐藏索引访问则为残余风险（见 §7-6）。注意：这 156 条并非全部未译（其中 `item_name` 53 已译；`item_reading` 48/`debug` 13 不译）。
- 其它形式（u16 相对偏移、`rodata-relative` 等）：扫描到 33 处 `v+0x5bedc0` 命中，均为巧合；未发现真实使用。

### 2.3 关键校验（最终 build，`eboot_ui_apply_report.json`）

- `refs_total=8,843`（T1..T6 中指向映射目标 + 表外 45 + 空串重映射 75），`refs_updated=8,356`；`ref_bad=[]`。
- `file_refs_total=461`，`file_refs_updated=397`；`file_ref_bad=[]`；`file_refs_target_moved=397`（preserved 64 不变）。
- `table_bad=[]`：T1 209 main+303 fixed；T2 4,205 main + 3,634 other + 377 empty→fixed；T3 452 main；T4 69+2；T5 3,627 main + 326 fixed；T6 162 main + 114 fixed（合计 13,480）。
- `reading_rows=1,746`，`reading_bad=[]`（reading 字节原样保留；按行校验）；`t5_pair_bad=[]`（T5 每项旧目标文本 == 新目标文本）；`content_bad=[]`（每个 main 行新偏移处字节==期望，NUL 结尾，槽内其余为 0）；`changed_outside_allowed=0`；`post_pool_unchanged=True`；`ph1_tail_unchanged=True`；`non_run_pool_changed=0`；`code_changed=0`；`header_unchanged=True`；`shdrs_unchanged=True`。
- `changed=176,352`（runs 158,560 + refs 17,792）；`new_main_raw=129,231` vs `old_main_raw=150,972`（**−21,741**）。

---

## 3. 池布局与重排（混合：原地 + 整 run 重排）

- 池 `0x5fa430–0x64a74b` 被 kanji 表（`0x5fcf10–0x603438`）、数字表（`0x5fc548–0x5fcec0`）、字符表（`0x632760–0x6343c0`）、ASCII、二进制与间隙分隔为 **27 个主串 run**（7,973 行；另 1 行 boundary extra `0x62d9f0` `無効ゲート` 嵌在二进制块内、不译、原地址不动）。
- 每 run 规则：
  - 若该 run 所有行新字节 ≤ 原槽（`bytes+pad_nuls`）→ **preserve**：行保持原 offset，原地写新串 + NUL + 余槽清零；**不改任何指针**。共 **19 runs / 395 行**。
  - 否则 **pack**：整个 run 内按原顺序紧凑重排；优先 8B 对齐，若放不下依次 4/2/1B；该 run 全部行改 offset，所有指向它们的引用（VA + file-form）更新。共 **8 runs / 7,578 行**：
    | run | 行数 | 超原槽行 | 新布局 | 对齐 | 旧 raw→新 raw |
    |---|---:|---:|---:|---:|---:|
    | `0x603438–0x606d88` | 460 | 25 | new_size 11,741 | 8B | 12,990→10,042（含 EUI-00617 −16） |
    | `0x606d90–0x6076e0` | 81 | 3 | 1,767 | 8B | 2,060→1,459 |
    | `0x608658–0x608c38` | 58 | 2 | 1,121 | 8B | 1,285→909 |
    | `0x608c40–0x60b148` | 411 | 5 | 7,701 | 8B | 7,967→6,218 |
    | `0x60b160–0x60e2b0` | 277 | 3 | 9,739 | 8B | 11,623→8,665 |
    | `0x60e398–0x62c1bc` | 6,124 | 78 | 114,225 | 8B | 97,309→88,723 |
    | `0x634550–0x6345b0`（状态标签） | 11 | 3 | 85 | **2B** | 71→75（空间 96B，8/4B 对齐放不下） |
    | `0x636a08–0x6372d8`（武将名/调试） | 156 | 4 | 2,049 | **4B** | 1,636→1,684（空间 2,256B，8B 对齐放不下） |
    - 123 行超原槽（names 68 / tutorial 15 / menu 15 / event 14 / help 7 / template 3 / system 1）。
  - 8B 对齐为主；**两段紧凑 run 用 2B/4B**（原因：原槽空间不足；RPCS3 渲染正常，不影响功能）。
- 空串映射：`0x603ec8`（33 个 T2 引用）、`0x649768`（2 个 T4）、`0x61a6f8`（40 个 T5）→ `0x5fd140`；对应 75 个引用更新；`0x5fd140` 本身 331 个 T2 引用不变。
- 非主串全部原址不动：kanji 3,236+1 空槽、char 表 336、number 表 303、ASCII 2,883、二进制/间隙、12 个固定小串（`ＶＳ`/`＋%d` 等）。`post-pool`（`0x64a750` 起）与 PH1 tail 未改。
- 未译行（2,059 in-run + 1 boundary = 2,060）原字节保留（仅随 run 平移）；reading 1,746 原字节保留。
- 字体码表归一化：最终 `ui_new_strings.jsonl` 已由 root 用 font_codes（`誾`→`FBA7` 等）编码，`old_encoding_reencoded=[]`、`normalize_rows=0`；脚本内置兜底（非 PUA 字若 canonical cp932 码不在字体码表，则换码表内同字码；PUA 原字节透传）留作保险。
- EUI-00617 修复：`work/r5/ui_dst_pua_fixed.json`（FIX override，实际生效处）+ `work/translation/translations/ui_formal_translated.jsonl` 的 `dst` 改为 `不存在可供选择的新武将。\n请从「武家宅邸」选择「武将编辑」\n来创建新武将`（cp932 编码 70B；旧 86B），重跑 `tools/r5/encode_ui.py` → `ui_new_strings.jsonl` 仅该行变化；编码 0 errors。备份：`work/r5/ui_new_strings.pre_eui617_fix.jsonl`、`ui_formal_translated.pre_eui617_fix.jsonl`、`ui_dst_pua_fixed.pre_eui617_fix.jsonl`。

---

## 4. 离线自测（`selftest_report.json`）

| 测试 | 结果 |
|---|---|
| identity（不替换任何串，走 preserve/映射/引用/校验全路径） | **`EBOOT_ui_full.elf` == 原 `EBOOT.elf` 逐字节相同（changed=0）** |
| subset（20 条，含各 run 溢出串/PUA/reading/person_name/button_guide 等；8 runs pack、19 preserve） | ok=True；refs_updated 7,987；file_refs 461/updated 250；empty_remap_refs 75；tables 0 bad |
| force-pack（27 runs 全 pack，测试最激进的引用重映射路径） | ok=True；refs_updated 8,718；file_refs 461/updated 441；changed=178,853；tables 0 bad |

---

## 5. fake SELF 与 ISO

- `eboot_ui_apply.py fakeself`：用原 `EBOOT.BIN` 容器 + `EBOOT_ui_full.elf` 重建 `se_flags=0x8013` 的 debug SELF（保留原 SCE/ext/ehdr/phdr/shdr/version/supp；仅 PH0/PH1 明文 payload + 两处 gap 替换）；**按 RPCS3 `MakeElf` 逐字节模拟重建 == `EBOOT_ui_full.elf`（`simulated_makeelf_matches_elf=true`）**；BIN SHA `723a2353…8ccd`。
- ISO：以 `work/test_iso/sm3e_bns_v2.iso`（SHA `aca89dec…bfa2`）为基底，仅覆盖 `EBOOT.BIN` 区（ISO offset `0x17FC4800`，长 `0x82EB98`）；`sm3e_bns_v2.iso` 本身未改。
  - 旧 BIN（`5724dda5…`）注入后：`sm3e_ui_full.iso` SHA `4f758556…fc29`，全量 diff vs 基底 8,542,337B 全在 EBOOT 区；该 ISO 用于已完成的 RPCS3 运行（`r5_ui_cold`、`r5_ui_full`、root `r5_root_ui`）。
  - 新 BIN（`723a2353…`）注入状态/最终 ISO SHA：见 §6（root 释放 RPCS3 后写入；或由 root 以新 BIN 注入后更新）。

---

## 6. RPCS3 实机（`rpcs3_sandbox_workaround.exe`，单实例）

### 6.1 已完成运行（旧 BIN `5724dda5…`；无 file-form 修正、EUI-00617 未修）

**A. `r5_ui_cold`（46s，冷启动，无按键；`artifacts/logs/r5_ui_cold_*`）**：新 PPU 哈希首次编译 59 模块（2.38–20.58s）；trophy 对话框 29.66s；AutoSave ~32s；无崩溃/fatal。
- `r5_ui_cold_12_030s.png` / `_13_031s.png`：**`正在讀取獎杯設置信息`**（EUI-07970 `トロフィー設定情報をロード中` → `正在读取奖杯设置信息`）+ 副标题 **`正在設置獎杯數據...`**；R4 复用字形显示为繁体/日形（讀/獎/設/據），**非乱码、无缺字**。
- `r5_ui_cold_15_034s.png`：**AutoSave 提示全中文**：`本遊戲支持自動保存。\n自動保存期間HDD訪問指示燈會\n閃爍。在此期間請勿關閉電源`（EUI-07910；换行/宽度/基线正常；PUA ○ 按钮图标正常）。

**B. `r5_ui_full`（215s，热缓存，nav_recipe 键序；`artifacts/logs/r5_ui_full_*`，106 张截图）**：PPU 0 编译；0.13s Title/Serial；4.08s RSX；无崩溃/fatal；`49:return` 未跳过开场影片（标题 132.7s 才到，时间线同 R4 `r4full` 后移约 +70s）。
- `r5_ui_full_07_018s.png`：Load Save（RPCS3 原生 overlay + 旧存档 SFO；`セーブデータ01`/`戦史演武 : 00`/`プレイ時間 : 0:00:06` 非 EBOOT，按预期保持）。
- `r5_ui_full_13_030s.png`：**`已讀取數據。\n進行自動保存時，將會保存到此數據中`**（EUI-07920）中文。
- `r5_ui_full_65_133s.png`：标题画面（图片）。
- `r5_ui_full_68_141s.png`：主菜单 + 特典弹窗：**弹窗正文中文**「已獲得無双武将「阿市」的密碼。\n［宝物庫］→［遊戲特典］→\n在［１００万人的戦国無双］中可以確認」；弹窗标题 `『100万人の戦国無双』の特典開放!`、主菜单 brush 标签（争覇演武/戦史演武/武将編集/宝物庫/各種設定）为**烘焙图片**（日文）。
- `r5_ui_full_72_148s.png` / `73_150s.png`：主菜单（无弹窗；brush 标签图片日文）。
- `r5_ui_full_76_156s.png` / `78_159s.png`：大名選択（地图/标题图片；带 ruby 的 `織田信長` 为图片/另一资源）；`80_164s.png` / `86_176s.png`：城下町マップ選択（`田園` 图片日文）。
- `r5_ui_full_84_171s.png` / `90_184s.png` / `98_199s.png`：ゲーム設定（`難易度`/选项均为图片/烘焙资源，日文）。
- `r5_ui_full_88_179s.png` / `93_190s.png` / `96_195s.png`：**設定確認**：问句 **`要以此設置開始遊戲，是否確認？`**（EUI-01273）中文；`はい/いいえ`、`開始年 1555年 春季`、`難易度 普通`、`織田信長`（ruby）为图片/烘焙资源。
- 该 run 在 176s 后按键（`c` 默认选中 いいえ）在 設定確認/ゲーム設定间往返，未进入开局；**教程/森蘭丸/政略画面未截到**（时间线原因）。

**C. root `r5_root_ui`（运行时用旧 BIN，作对照；`artifacts/logs/r5_root_ui_*`、`artifacts/screenshots/r5_root_ui_*`）**：按 r4full2 时间线攻教程/顾问/政略；其结果由 root 汇总（若含中文教程/顾问/政略，则为旧 BIN 下 EBOOT 正文证据；offset 表引用的串需以新 BIN 为准）。

**D. root `r5_root_ui`（293.5s；旧 BIN `5724dda5…`；`artifacts/logs/r5_root_ui_*`、`artifacts/screenshots/r5_root_ui_*` 共 142 张）**：`16:c;22:c;28:c;33:c;55:return` 自动 + 手动按键；无崩溃/fatal、`error_hits=[]`、PPU 0 编译（热缓存）。该 run 按 r4full2 时间线成功进入政略教程：
- `r5_root_ui_68_142s.png`：設定確認问句中文「要以此設置開始遊戲，是否確認？」（EUI-01273）。
- `r5_root_ui_72_150s.png`：**政略教程问句中文**「是否查看政略画面的教程？」（EUI-01179；はい/いいえ 为图片日文）。
- `r5_root_ui_117_240s.png` / `_130_266s.png` / `_142_290s.png`：**政略教程对白正文中文**「初次見面！\n很榮幸能協助各位所在國家的發展\n我是沙耶」；说话人名牌 `さや`（= reading 行 0x61f410，不译，见 §7-4）；`沙耶` 为复用字形（沙/耶 原字）；无花屏/串格。
- 该 run 到 293s 仍在对白（每句需推进），未到「森蘭丸」对白与政略画面设施面板；这两项留待 root 0.5 最终 run / R6 复测。`r5_root_ui` 使用旧 BIN：其中由 file-form 表引用的串（如 49 条 help description、部分 menu/system）需以新 BIN 为准。

### 6.2 新 BIN（`723a2353…`）状态与后续

- 新 BIN 离线验证通过（§2.3/§4/§5）；按 lead 协调，**本轮不再注入 `sm3e_ui_full.iso`、不启动 RPCS3**（root 正以新 BIN 构建 0.5 最终 ISO/文件夹并跑最终实机）。
- `EBOOT_ui_full.BIN`/`EBOOT_ui_full.elf` 自 04:05 起未再改动（SHA 见 §1；二次复核一致），root 可稳定引用。
- 待补实机项（0.5/root 最终 run 或 R6）：**政略画面设施面板**（金銭/収入/幸福/人口/兵力/治安/施設数/市/収入増加/施設上限数残り/建てる/移す/壊す 等，多为 file-form 表引用 → 新 BIN 应中文）、**教程 `侵攻戦について`/`关于进攻战`**（合战教程；EUI-07700 + T1/T2 教程文；VA 0x82a2ac + help 表引用已更新）、**森蘭丸对白**（`我らは小国です…` = EUI-01934，T2 VA 引用 → 旧/新 BIN 均应中文；R4 `r4full2` 在 266s 出现，root run 未推进到）、争覇演武 BNS 底栏等。

---

## 7. 已知边界与 R6 待办

1. **烘焙图片/纹理标签（非 EBOOT、非 BNS 文本）**——R5 实机确认以下仍日文，需 R6 图片资源本地化：
   - 主菜单 brush 标签：争覇演武 / 戦史演武 / 武将編集 / 宝物庫 / 各種設定；特典弹窗标题『100万人の戦国無双』の特典開放!；
   - 顶部刷字标题：戦史演武 / 城下町マップ選択 / ゲーム設定 / 設定確認 / 大名選択 / （政略画面标题等）；
   - 難易度选项：天国 / やさしい / 普通 / 難しい / 地獄；`難易度` 红章；`はい`/`いいえ` 按钮；
   - `開始年 1555年 春季`、带 ruby 的 `織田信長`（及武将名/家纹/地图名 `田園` 等）；开场影片/竖排 ruby 旁白；`Load Save`（RPCS3 overlay + SFO）。
   - 依据：`開始年`/`春季`/`特典開放`/`100万人の戦国無双` 等不在 EBOOT；`やさしい`/`難しい`/`武将編集`/`各種設定`/`ゲーム設定`/`城下町マップ選択` 等 EBOOT 原串在 new ELF 已 0 次出现（已译），画面仍日文 → 图片/另一套资源。
2. **Load Save / 读档确认 / 存档标签**：RPCS3 原生 overlay 从旧存档 `PARAM.SFO` 读 `SUB_TITLE`/`DETAIL`/`TITLE`；EBOOT 改不到旧存档；新存档写入用的 EBOOT 标签（`プレイ時間　：` 等，0x64a4c0+）已译，但仅新建存档时生效。真机由系统存档 UI 显示。
3. **长文本换行/排版**：译文按 root 编码保留原 `\n`，未做自动重排；本轮实机抽检的对话框（AutoSave、trophy、loaded、設定確認、弹窗）排版正常；help/教程/系统长文（尤其 49 条 help description、130 条 system dialog、24 条 template）未逐屏核验，需 R6 抽检换行/溢出（部分译文较原文短，风险较低；EUI-00617 已缩为 70B）。
4. **姓名/读音/排序**：`reading` 1,746 条保持日文（不译），T5 姓名/读音配对与顺序保持；若 R6 要中文读音/五十音排序/检索索引，需重排相关表（超出本轮“保序”范围）。实机可见：政略教程对白说话人名牌显示 `さや`（reading 行 0x61f410），正文写「我是沙耶」——**说话人名牌走 reading 表**，故保持日文；若 R6 要中文说话人名牌，需把“作为显示名的 reading 项”映射/替换为中文显示名（T5 配对表），需评估对姓名/读音检索与排序的影响。`item_name`（53，已译）、`item_reading`（48）、`army_name`（33，已译）、9 条 menu label、13 条 debug 在 ELF 中**无任何 VA/file-offset/代码引用**（156 条）；本轮随 run 平移/翻译，未触达道具/军势名界面；若 R6 发现隐藏索引/基址访问，需专项核对（当前未发现）。
5. **真机不可用**：`EBOOT_ui_full.BIN` 为 debug/fake SELF（`0x8013`），仅 RPCS3 可加载；真机零售 SELF 重签仍阻塞（无 PS3 密钥/scetool）。官方 exe/原 ISO 未改。
6. **`0.5` 组合**：`sm3e_ui_full.iso` 以 `sm3e_bns_v2.iso`（R4 BNS + entry12_v2）为基底；最终 0.5 应使用新 BIN `723a2353…`（或注入后的新 ISO），不要再用旧 BIN `5724dda5…`。
7. **翻译质量**：EUI-00617 的 `new` 已修；仍可能有 MT 残留/简繁混排（显示端按 R4 复用字形呈现繁/日形，如 讀/獎/無双/戦国；属预期风格，非乱码）。建议 root 侧做一次 QA 抽查（尤其 `new`/英文残留、半角、术语不一致）。
8. **字体**：UI 使用 `entry12_v2`（26 新载体 + 12 alias 恢复槽）；本轮实机观察到的中文（~百余字）均正常，无花屏/串格/缺字；PUA 图标（AutoSave ○、trophy/弹窗）正常；未逐字核验全部 26 新载体/625 载体在 UI 上下文的每个组合。
9. **未验证界面**：教程（侵攻戦について）、森蘭丸顾问对白、政略画面设施面板、争覇演武 BNS 底栏等——旧 BIN run 未到达；如 root `r5_root_ui`/后续 targeted 也未覆盖，则作为 R6 实机复测项（新 BIN 已把 offset 表引用修好，离线校验通过）。
10. **`0x62d9f0 無効ゲート`（debug）**：嵌在二进制块内、无 NUL 前导、不译、原地址固定；T2 有引用（`0x7e33fc` 等 VA 引用不变）。

---

## 8. 复现命令

```powershell
cd <SM3E_ROOT>
$py = '<HOME>'
$exe = 'work\rpcs3\rpcs3-v0.0.44-20769\rpcs3_sandbox_workaround.exe'

# 0) 引用模型分析
& $py tools\r5\ref_model.py

# 1) 自测（identity 逐字节不变 / subset / force-pack）
& $py tools\r5\eboot_ui_apply.py selftest

# 2) 全量构建（默认读取 work/r5/ui_new_strings.jsonl；写 ELF/report/offsets）
& $py tools\r5\eboot_ui_apply.py build

# 3) fake SELF
& $py tools\r5\eboot_ui_apply.py fakeself

# 4) 注入 ISO（基底 sm3e_bns_v2.iso；out 不存在则复制，已存在则仅覆盖 EBOOT 区）
& $py tools\r5\eboot_ui_apply.py inject --base work\test_iso\sm3e_bns_v2.iso `
  --out work\test_iso\sm3e_ui_full.iso --image work\r5\EBOOT_ui_full.BIN

# 5) 校验（全量 diff）
& $py tools\r5\eboot_ui_apply.py verify-iso --base work\test_iso\sm3e_bns_v2.iso `
  --iso work\test_iso\sm3e_ui_full.iso --image work\r5\EBOOT_ui_full.BIN

# 6) RPCS3（单实例；先确认无旧 rpcs3 进程）
& $py tools\rpcs3\run_rpcs3_test.py work\test_iso\sm3e_ui_full.iso --mode window --duration 215 `
  --screenshot-start 5 --screenshot-interval 2 `
  --key-schedule "16:c;22:c;28:c;33:c;49:return;62:c;68:c;74:x;80:c;97:c;100:c;112:c;121:c;130:c;136:left;138:c;146:c;153:c;160:c;167:c;174:c;181:c;188:c;195:c" `
  --key-interval 0.4 --key-mode both --exe $exe --tag r5_ui_full
```

---

## 9. 截图索引（`artifacts/screenshots/`）

| 截图 | 内容 | 备注 |
|---|---|---|
| `r5_ui_cold_12_030s.png` / `_13_031s.png` | trophy 对话框中文「正在讀取獎杯設置信息 / 正在設置獎杯數據…」 | 冷启动；EUI-07970 等 |
| `r5_ui_cold_15_034s.png` | AutoSave 提示中文（3 行）+ PUA ○ | EUI-07910 |
| `r5_ui_full_07_018s.png` | Load Save（SFO/overlay，预期非 EBOOT） | 对照 |
| `r5_ui_full_13_030s.png` | 读档完成提示中文「已讀取數據。…」 | EUI-07920 |
| `r5_ui_full_65_133s.png` | 标题画面 | 图片 |
| `r5_ui_full_68_141s.png` | 主菜单 + 特典弹窗正文中文；brush 标签/弹窗标题日文（图片） | 对照边界 |
| `r5_ui_full_72_148s.png` / `_73_150s.png` | 主菜单（brush 标签日文图片） | — |
| `r5_ui_full_76_156s.png` / `_78_159s.png` | 大名選択（图片/ruby） | — |
| `r5_ui_full_80_164s.png` / `_86_176s.png` | 城下町マップ選択（`田園` 图片） | — |
| `r5_ui_full_84_171s.png` / `_90_184s.png` / `_98_199s.png` | ゲーム設定（難易度选项图片日文） | — |
| `r5_ui_full_88_179s.png` / `_93_190s.png` / `_96_195s.png` | 設定確認问句中文「要以此設置開始遊戲，是否確認？」；按钮/年/難易度/名 ruby 为图片 | EUI-01273 |
| `r5_root_ui_*` | root 最终运行（旧 BIN；教程/顾问/政略对照） | root 汇总 |
| `r5_root_ui_68_142s.png` | 設定確認问句中文 | EUI-01273 |
| `r5_root_ui_72_150s.png` | 政略教程问句中文「是否查看政略画面的教程？」 | EUI-01179 |
| `r5_root_ui_117_240s.png` / `_130_266s.png` / `_142_290s.png` | 政略教程对白正文中文「初次見面！…我是沙耶」；名牌 `さや` 为 reading（不译） | EUI-01934 等 |
| `r5_ui_targeted_*`（若补跑） | 新 BIN：教程/森蘭丸/政略画面中文（含 file-form 引用串） | 待定 |

---

## 10. 结论与建议

- **EBOOT UI 全量回写（5,914 条）可用**：文本池重排、T1..T6/表外 VA/461 file-form/空串引用全部自洽；离线校验 0 bad；fake SELF 通过；RPCS3 实机 EBOOT 正文中文渲染正常、无崩溃/花屏。
- **旧 BIN → 新 BIN**：旧 BIN（已实机验证渲染）缺 397 处 file-form 引用更新 + EUI-00617；新 BIN（`723a2353…`）离线全项通过，**最终交付/0.5 请用新 BIN**；注入后建议补一次 r4full2 时间线实机（教程/顾问/政略）以目视确认 offset 表引用串。
- **R6 重点**：烘焙图片标签本地化（主菜单/标题/難易度/按钮/开始年/名 ruby/地图名/影片旁白）；长文本换行抽检；姓名读音/排序；`Load Save`/SFO（若需）；真机 SELF 重签（若目标真机）。
- 约束遵守：原 ISO/官方 exe/`<SM3E_FILES>` 未改；单实例 RPCS3；未调用 MT；R4 BNS 未改（`sm3e_bns_v2.iso` 未改，仅新建 `sm3e_ui_full.iso`）。
