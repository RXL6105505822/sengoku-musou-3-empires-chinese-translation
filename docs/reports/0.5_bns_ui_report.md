# 第 5 轮报告：EBOOT UI 全量回写 + BNS/字库 v2 + 可玩构建 `0.5`（暂停待人工试玩）

> 项目：PS3《戦国無双３ Empires》（BLJM60990）日译中汉化
> 日期：2026-12-15（Asia/Hong_Kong）
> 版本：`0.5`（R5 轮次交付；可玩构建 `work/build/0.5_SM3E_CN/`）
> 关联：`analysis/r4_bns_carrier_report.md`（R4 BNS 0.4）、`analysis/r5_eboot_ui_report.md`（EBOOT UI 详情）、`work/r5/font_v2_report.md`（字库 v2）、`deliverables/0.5_playtest_checklist.md`
> 本报告与 `deliverables/0.5_bns_ui_report.md` 同源。

---

## 0. 结论摘要

| 项 | 结果 |
|---|---|
| **EBOOT UI 回写** | 5,914/5,914 条正式 UI 写入 EBOOT：27 个主串 run 中 19 段原地保留（不改指针）+ 8 段重排；更新 **8,356** 个 VA 引用 + **397** 个 file-offset 引用 + 75 个空串引用；`eboot_ui_apply_report.json` **verify ok=True**（表/内容/reading/T5/ref/file-ref/边界 0 bad）；selftest identity/subset/force-pack PASS。 |
| **字库 v2** | R4 625 载体 + **26 个 UI 新载体** + **12 个 alias 槽**（恢复 `. N v w 惠鞘 廟噸溌藍軸頁` 被 R4 载体占用的原字形）；`entry12_v2.bin` SHA `1a5abdd0…e870`；R4 625/R4 protected 2,760/311 未触及槽 0 差异；26 新载体 MAE 1.769；保护 3,407，余 301 spare。 |
| **BNS v2** | R4 文本 + entry12_v2；修正 7 处 `誾` 编码（EBOOT 字体码表 FBA7，非 canonical EE8B）；`LINKDATA_PS3.BNS.v2` SHA `7bd87b6e…e5a7`；verify 0 errors。 |
| **可玩构建 0.5** | `work/build/0.5_SM3E_CN/`（7.35GB；EBOOT=UI fake SELF、BNS=v2）+ ISO `work/test_iso/sm3e_full_0.5.iso`（SHA `261cc071…a7bf`）。**仅 RPCS3**（debug/fake SELF；真机不可用）。 |
| **实机（EBOOT 文本）** | 旧/新 EBOOT 实机均正常启动、无崩溃/fatal/error_hits；已见中文：AutoSave 提示、奖杯提示、读档完成提示、特典弹窗正文、設定確認问句、政略教程问句、政略教程对白（沙耶）、`1555年 春季` 等；PUA 按钮图标正常。 |
| **实机（BNS）** | 争覇演武 シナリオ選択 底栏 `時値乱世。為達成天下統一，今川義`（`chapter_intro` 译文；R4 已验证，BNS v2 仅 `誾`/图集变化）。 |
| **重要边界** | 主菜单 brush 标签、顶部刷字标题、難易度选项、はい/いいえ、開始年/難易度、带 ruby 武将名、地图名、章节大字、影片旁白、弹窗标题、章节/说话人名牌等仍日文——它们是**烘焙图片/另一套资源（非 EBOOT 文本）**；EBOOT 原串在 new ELF 已 0 出现。`Load Save`/旧存档标签来自 RPCS3 overlay + PARAM.SFO。 |
| **未做/暂停** | 图片资源本地化、ruby 291 条、reading 名牌、长文本换行抽检、战斗/存盘全流程（战斗需人工）、0.0.x 纯借字回退；按用户要求，0.5 交付后**暂停自动迭代，等待人工试玩反馈**再定 R6。 |

---

## 1. 本轮范围与用户边界

- 用户补充：① root 可做模拟器 GUI 与不依赖即时操作的游戏内测试；**战斗等即时操作必须交人工**并等截图反馈；② 用户不懂日语，只判断“翻译了/未翻译/明显错误”；③ 用户进度仅限现有旧存档；到特定阶段暂停迭代，人工试玩后再定下一轮。
- 本轮目标：EBOOT UI 全量回写（P0）+ 合并映射/图集 v2（P0）+ BNS 格式/编码修正 + 可玩 0.5 + 自动化/人工测试边界内的验证；**0.5 后暂停**，交付试玩清单。
- 不做的：图片/纹理标签本地化（R6）、ruby 写入（R6）、0.0.x 纯借字回退（R6 视需要）、真机 SELF 重签（阻塞）、战斗自动测试（人工）。

---

## 2. EBOOT UI 全量回写（详情见 `analysis/r5_eboot_ui_report.md`）

### 2.1 输入/输出

- 输入：`work/ui/eboot_ui_inventory.jsonl`（7,974 行；5,914 translatable）、`ui_formal_translated.jsonl`、PUA 修复（32 行；93/93 匹配源 PUA）、`work/r5/ui_new_strings.jsonl`（最终 5,914 行；`9ce4f81a…`；new 98,480B）。
- 输出：`work/r5/EBOOT_ui_full.elf`（8,577,560B；`7c383128…`）、`EBOOT_ui_full.BIN`（fake SELF；8,579,992B；`723a2353…`）、`eboot_ui_apply_report.json`、`ui_new_offsets.jsonl`。
- `EUI-00617` 修正：`new 武将` → `新武将`（70B；去除英文残留）。

### 2.2 引用模型（关键发现）

- EBOOT 字符串池 `file 0x5fa430–0x64a74b`；主串与 kanji/char/number/ASCII/二进制交错为 27 run。
- **VA 引用 8,843**：T1 209（+303 数字表）、T2 4,205（+4,011 其他池）、T3 452、T4 69（+2）、T5 3,627（+326）、T6 162（+114）+ 表外 45（PH1 data 小表）。非对齐 2,318/interior 2,767/code 89 条 `addis` 均证伪（巧合/哈希/浮点表）。
- **file-offset-form 引用 461**（本轮新发现）：PH1 `0x7de000–0x7e2fff` + `0x7efxxx`，值为旧字符串文件偏移（非 VA）；397 个目标被移动 → 全部更新（64 个 preserve 不变）。目标类：menu label 153、system dialog 130、help desc 49、name title 33、facility reading 29、template 24、help profile 14、system msg 10、button guide 7、help_template 6、tutorial 4、dummy 2。
- 空串目标 75 refs → 固定空槽 `0x5fd140`；固定小串 12 处不动；156 未引用串无任何 VA/代码引用。

### 2.3 布局与校验

- 19 run preserve（395 行原地写，不改指针）；8 run pack（7,578 行；6 段 8B、状态标签 2B、武将名 4B）；123 行超原槽。
- new main raw 129,231 vs 150,972（−21,741B）；changed 176,352 = runs 158,560 + refs 17,792；`changed_outside_allowed=0`；post-pool/PH1 tail/code 0 改动；reading 1,746 全 intact；T5 配对 0 bad；空串 0 bad。
- selftest：identity 逐字节不变；subset 20 行（file refs 250）ok；force-pack 27 段（file refs 441）ok。
- fake SELF：模拟 RPCS3 MakeElf 重建 == patched ELF；BIN 8,579,992B。

### 2.4 实机（EBOOT 文本）

- 运行：`r5_ui_cold`（46s，trophy+AutoSave）、`r5_ui_full`（215s）、`r5_root_ui`（293s）、`r5_final`（213s，0.5 新 BIN）；均无崩溃/fatal/error_hits（`error_hits=[]`，约 60FPS）。
- 中文实机证据（`deliverables/0.5_evidence/`）：
  * `r5_ep10_ui_trophy_cn.png`：正在读取奖杯设置信息/正在设置奖杯数据
  * `r5_ep01_ui_autosave_cn.png`：`本遊戲支持自動保存。自動保存期間HDD訪問指示燈會閃爍。在此期間請勿關閉電源`（PUA ○ 正常）
  * `r5_ep11_ui_loaded_notice_cn.png`：`已讀取數據。進行自動保存時，將會保存到此數據中`
  * `r5_ep02_ui_popup_body_cn.png`：特典弹窗正文 `已獲得無双武将「阿市」的密碼。…`
  * `r5_ep07_ui_tutorial_prompt_cn.png`：`是否查看政略画面的教程？`
  * `r5_ep09_ui_advisor_body_cn.png`：`初次見面！很榮幸能協助各位所在國家的發展 我是沙耶`（名牌 `さや` 仍日文=reading）
  * `r5_ep08_ui_phase_1555_spring_cn.png`：`1555年 春季`
  * `r5_ep13/14/15_*`：0.5 新 BIN 实机：大名選択/城下町/ゲーム設定（图片标签日文对照）
- **烘焙图片/资源边界**（并非 EBOOT 替换失败；`analysis/r5_eboot_ui_report.md` §实机）：
  * 仍日文：主菜单 brush 标签（争覇演武/戦史演武/武将編集/宝物庫/各種設定）、顶部刷字标题（戦史演武/城下町マップ選択/ゲーム設定/設定確認/大名選択）、難易度选项（天国/やさしい/普通/難しい/地獄）、はい/いいえ、開始年/難易度、带 ruby 武将名、田園、章节大字、影片旁白、弹窗标题、特典/指导小标题等。
  * 依据：`やさしい/難しい/武将編集/各種設定/ゲーム設定/城下町マップ選択` 等 EBOOT 原串在 new ELF 已 0 次出现；`開始年/春季` 不在 EBOOT；画面为烘焙字形/图片或另一套资源 → 需 R6 图片/纹理本地化。
  * `Load Save`/`セーブデータ01`/`戦史演武 : 00`/`プレイ時間` 来自 RPCS3 overlay + 旧存档 PARAM.SFO（非 EBOOT）；新存档标签模板已译。
- 新 BIN（file-form 修正后）实机：`r5_final` 213s 到 大名選択/城下町/ゲーム設定，无崩溃；file-form 修复的离线校验 0 bad；由于导航落在 戦史演武，未在最终 run 中逐屏确认 file-form 串（如部分 help/设施面板），列入 R6 人工试玩/补测。

---

## 3. 字库 v2 与 BNS v2

### 3.1 12 个 UI 字形冲突（r4-font 发现并修复）

R4 把 `．Ｎｖｗ惠鞘噸廟溌藍軸頁` 12 个槽重绘为 BNS 载体；R5 UI 需要这些原字形（否则 `.`→啊、`v`→绑、`惠`→揍、`页`→讥 等）。修复：
- 从原始 entry12 复制 12 个原字形到 12 个 alias 槽（`勺匂匙匡匪卒卵厘叙吻哩唆`，槽 1567/2535/1412/953/2695/2092/3187/3250/1688/2837/2991/1342）；R4 625 载体/R4 2,760 保护槽不动。
- `char_mapping_v2.json`：`. N v w`→`匂 匡 勺 匙`；`惠→匪、鞘→卒`；`庙→厘、吨→吻、泼→哩、蓝→叙、轴→唆、页→卵`；26 个新载体 `售→丁、兑→丙、瞩→乍、钥→乞、屐→乾、碌→亙、浏→亜、嘀→亥、屿→伶、兹→侮、鹭→俄、堇→倖、钧→倣、骷→倹、髅→偵、钏→傍、绯→億、鸢→儲、鸱→冴、筱→凸、诘→凹、莳→刊、绀→剖、翩→剤、跌→劉、袜→勅`（slots 2256/2850/2515/1212/761/3336/381/451/3266/2808/636/1218/2903/1118/2329/2939/583/3069/1387/2492/564/765/2940/1382/3213/2288）。
- `entry12_v2.bin`：4,259,948B；SHA `1a5abdd04526c2f922675fe6d2e73cde107f5b58f16e3125e5f20152cc19e870`；相对 R4 变化 38 槽（26 新 + 12 alias）；R4 625/R4 2,760/311 槽 0 差异；alias 原字形差异 0；26 新载体 MAE 1.769（max 2.741）；UI 端到端 2,072 项字形校验 0 errors。
- 保护/余量：protect_v2 3,407；R4 spare 349 → alias 12 + 新载体 26 → 余 301。

### 3.2 字体码表（誾/ⅰ）

- EBOOT 字体码表 `0x7F7770` 起 3,734 BE u16（与 `slot_of` 完全一致；唯一，无多码）。canonical Python cp932 与码表不同者仅 `誾`（canon EE8B → 表 FBA7）、`ⅰ`（EEEF → FA40）。
- 修复：`encode_ui.py`/BNS 编码统一走字体码表；UI 6 行 `誾` 全部 FBA7（old bytes 也与 ELF 一致）；BNS 7 处 `誾` 用 FBA7 重建（原 R4 为 EE8B）。`work/r5/font_codes.json`。

### 3.3 BNS v2

- R4 文本 + entry12_v2；`build_full.py` 用 v2 mapping + 字体码表重建：12,331 textpack + 1,070 inline，0 errors；`verify_build_v2`: 0 errors（unchanged_exact 1401、bin_ok 1343、leaf_changed_ok 12331、leaf_same_ok 2044、entry12_changed 1）。
- BNS v2：2,611,531,776B；SHA `7bd87b6eb0eaf50c60b4eeb3c364243eee05278e6a6ac14e59e549245439e5a7`；entry12 逐字节 = entry12_v2。

---

## 4. 0.5 构建

| 产物 | 路径 | SHA-256 |
|---|---|---|
| 解压文件夹（优先） | `work/build/0.5_SM3E_CN/` | EBOOT `723a2353…8ccd`；BNS `7bd87b6e…e5a7`；含 `README_CN_0.5.txt`、`PLAYTEST_CHECKLIST_CN.md` |
| ISO 副本 | `work/test_iso/sm3e_full_0.5.iso` | `261cc071fd5ab4303612fa50d85fb8a75cca422b8a236a4f665be255590ea7bf`（7,892,107,264B） |
| BNS v2 | `work/r5/LINKDATA_PS3.BNS.v2` | `7bd87b6e…e5a7` |
| EBOOT UI fake SELF | `work/r5/EBOOT_ui_full.BIN` | `723a2353…8ccd` |
| entry12_v2 | `work/r5/entry12_v2.bin` | `1a5abdd0…e870` |

- ISO 构建：R4 ISO（`sm3e_bns_full.iso`）为底 + BNS v2 @`0x187F3800` + EBOOT @`0x17FC4800`；构建脚本 `tools/r5/build_0.5.py`；diff 校验：除 EBOOT+BNS 区外与 R4 ISO 逐字节一致（`diff outside EBOOT+BNS True`）；之前 build 脚本误用旧 BNS，已重新用字体码表 BNS 打补丁并更新 `build_0.5.json`。
- 保留 0.4（`work/build/0.4_SM3E_CN/`）作为仅 BNS 回退版。
- **仅 RPCS3**：EBOOT 为 debug/fake SELF；真机零售 SELF 重签仍阻塞。

---

## 5. 实机运行记录

| tag | ISO / BIN | 时长 | 结果 |
|---|---|---|---|
| `r5_ui_cold` | sm3e_ui_full.iso（旧 BIN） | 46s | 冷编译；trophy 中文、AutoSave 中文；无崩溃 |
| `r5_ui_full` | 旧 BIN | 215s | 读档完成提示、特典弹窗正文、設定確認问句中文；到 城下町/ゲーム設定；无 fatal |
| `r5_root_ui` | 旧 BIN | 293s | 到政略教程：教程问句、顾问对白（沙耶）中文；`1555年 春季`；无 error_hits；142 张截图 |
| `r5_final` | **0.5 (`sm3e_full_0.5.iso`，新 BIN + BNS v2)** | 213s | 启动/读档/主菜单/戦史演武/大名選択/城下町/ゲーム設定正常；`error_hits=[]`；无崩溃/花屏；新 BIN 实机确认启动与核心 UI 路径 |

- 说明：`r5_final` 因按键时序列进入 戦史演武，未在最终 run 中再次截 争覇 BNS 底栏；该 BNS 证据来自 R4（`r5_ep12*`，BNS v2 的 `chapter_intro` 未变，仅 `誾`/图集差异）。
- 战斗等即时操作**未自动测试**；按用户要求交人工试玩（见清单）。

---

## 6. 已知限制（0.5）

1. **烘焙图片/纹理标签**仍日文（主菜单/标题/難易度/按钮/开始年/名称 ruby/地图名/章节大字/影片旁白/说话人名牌等）；EBOOT 文本已译，不等于全部画面中文 → **R6 图片资源本地化**。
2. **ruby** 291 条/298 串（竖排旁白）未写入，仍日文。
3. **reading/说话人名牌**（1,746 条）保留日文；中文名映射/排序/检索待设计。
4. `Load Save`/旧存档标签来自 RPCS3 overlay + 旧 PARAM.SFO；新存档标签模板已译。
5. 0x0C/0x10 高亮控制去除；164 条换行、400 条内联填充；借字/载体混排；`name_kanji` 重绘副作用；UI 长文本换行/溢出未逐条实机抽检；156 无引用串（道具/军势名等）未触达界面。
6. 翻译为 MT 全量 + 少量人工兜底；简繁/复用字形（讀/獎/戦/無双 等）属预期；未逐条精校。
7. 未构建 0.0.x 纯借字回退；真机不可用；未做完整战斗/存盘循环/长时稳定性验证；不宣称 Playable。
8. 新 BIN 的 file-form 引用修复经离线 verify 0 bad；其可见效果（部分 help/设施面板等）未在最终 run 逐屏确认，请人工试玩留意。

---

## 7. 交付物

- `deliverables/0.5_bns_ui_report.md`（本报告）
- `deliverables/0.5_playtest_checklist.md`（人工试玩清单；同 0.5 文件夹内）
- `deliverables/0.5_evidence/`（截图 16 张 + 校验/报告/映射/静态证据；见下）
- `deliverables/0.5_bns_ui_pack.zip`（报告+清单+证据+脚本；不含 7.35GB 游戏/ISO）
- `analysis/r5_eboot_ui_report.md`（EBOOT UI 详情）、`work/r5/font_v2_report.md`、`analysis/r4_bns_carrier_report.md`、`work/r4/bns_layout_report.md`
- 可玩：`work/build/0.5_SM3E_CN/`（7.35GB）与 `work/test_iso/sm3e_full_0.5.iso`（7.9GB）
- 脚本：`tools/r5/{ui_charset,fix_pua,encode_ui,font_codes,build_font_v2,build_0.5}.py`、`tools/r5/eboot_ui_apply.py`、`tools/r5/ref_model.py`、`tools/r4/{build_full,verify_build,encoding}.py`（已支持 v2 mapping/字体码表）

### 证据索引（`deliverables/0.5_evidence/`）

| 文件 | 内容 |
|---|---|
| `r5_ep01_ui_autosave_cn.png` | AutoSave 提示中文（PUA ○ 正常） |
| `r5_ep02_ui_popup_body_cn.png` | 特典弹窗正文中文 + 图片小标题日文 |
| `r5_ep03/04/05_*_image_labels_jp.png` | 主菜单/難易度/城下町：图片标签日文边界 |
| `r5_ep06_font_v2_preview.png` | 26 新载体 + 12 恢复 + UI 样文预览 |
| `r5_ep07_ui_tutorial_prompt_cn.png` | 政略教程问句中文 |
| `r5_ep08_ui_phase_1555_spring_cn.png` | `1555年 春季` 中文 |
| `r5_ep09_ui_advisor_body_cn.png` | 顾问对白正文中文（名牌 `さや` 日文） |
| `r5_ep10_ui_trophy_cn.png` / `r5_ep11_ui_loaded_notice_cn.png` | 奖杯/读档完成提示中文 |
| `r5_ep12_bns_chapter_intro_scenario.png` / `r5_ep12b_*_crop.png` | 争覇演武底栏 BNS 中文章节说明 |
| `r5_ep13/14/15_final05_*.png` | 0.5 新 BIN 实机：大名選択/城下町/ゲーム設定 |
| `r5_ep16_final05_load_save_sfo_jp.png` | Load Save：overlay/SFO 日文（非 EBOOT） |
| `r5_eboot_ui_report.md`、`font_v2_report.md`、`eboot_ui_apply_report.json`、`fakeself_report.json`、`selftest_report.json`、`ref_model.json`、`font_v2_verify.json`、`verify_build_v2.json`、`build_0.5.json`、`carrier_v2_table.tsv`、`glyph_restore_table.tsv`、`ui_new_strings_final.jsonl`、`r4_char_mapping_reference.json`、metadata | 构建/校验/映射/实机证据 |

---

## 8. 下一轮（R6）建议——待人工试玩反馈后决定

1. **烘焙图片/纹理标签本地化（P0，若要求全中文界面）**：定位主菜单/标题/難易度/按钮/开始年/地图名/章节大字/弹窗标题/说话人名牌等 UI 纹理（G1T/其他条目），重绘中文；工作量大，需先盘点。
2. **人工试玩反馈修复（P0）**：按清单收集“未翻译/明显错误/截断/花屏/崩溃”，修 UI 长文本换行/溢出、BNS 换行/控制/QA；确认新 BIN file-form 串（设施面板/help/教程 `侵攻戦について`、森蘭丸）显示。
3. **ruby/旁白与名牌**：ruby 正文写入试验（保持 header count；或保留日文+中文对照策略）；reading/说话人名牌中文映射与排序/检索评估。
4. **未触达界面实机**：武将鑑賞/戦国事典/合战场解说/战斗消息/战况/道具/军势名；战斗与存盘/读盘由人工试玩。
5. **回退/发布**：按需 0.0.x 纯借字回退；翻译 QA 抽检（余约 167 万 MT 额度，优先 plus/lite）；真机 SELF 重签仍阻塞（需钥匙/工具，另行评估）。
6. **暂停**：0.5 交付即暂停自动迭代；等待用户试玩与反馈后确定 R6 目标与优先级。
