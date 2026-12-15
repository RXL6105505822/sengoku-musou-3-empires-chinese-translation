# 第 4 轮报告：BNS 全量文本回写 + 625 字载体内嵌字库 + 可玩构建 `0.4`

> 项目：PS3《戦国無双３ Empires》（BLJM60990）日译中汉化
> 日期：2026-12-15（Asia/Hong_Kong）
> 版本：`0.4`（R4 轮次交付；可玩构建 `work/build/0.4_SM3E_CN/`）
> 工作区：`<SM3E_ROOT>`
> 关联：`analysis/r3_translation_report.md`（译文）、`analysis/r2_eboot_ui_poc.md`（EBOOT/字体 PoC）、`analysis/r4_bns_layout_report.md`（BNS 结构独立复核）、`work/r4/`

---

## 0. 结论摘要

| 项 | 结果 |
|---|---|
| **BNS 回写** | 全量译文写入 **600 个条目**：文本包叶子 **12,331** 条替换 + 内联串 **1,070** 条等长替换；BNS 结构/内容校验 **0 errors**；归档大小仍为 2,611,531,776B（余 106,496B 空闲），可直接原位替换 ISO。 |
| **载体字库** | 按实际译文用字完成全量映射 **3,244 字**（direct 1,932 / borrow 685 / carrier 625 / punct 2）+ ASCII 全角 48；625 个载体字重绘进 **entry 12**；受保护 2,760 槽 alpha **0 差异**；载体 DXT5 回读 MAE **1.82/255**。 |
| **可玩构建** | `work/build/0.4_SM3E_CN/`（7.35GB 解压文件夹，BNS 已替换、EBOOT 原版）与 ISO 副本 `work/test_iso/sm3e_bns_full.iso`（SHA-256 `06de4716…dd61`）。**UI/菜单/教程/系统提示仍为日文（E4）**。 |
| **实机验证** | 完整汉化 ISO 在 RPCS3 v0.0.44-20769 多次运行（320s/260s）：启动、读旧存档、主菜单、戦史演武开局、过场、政略画面、争覇演武シナリオ選択均正常，**无崩溃/无 fatal/无 error hits**；**争覇演武 シナリオ選択 底部 BNS 章节说明显示中文**：`時値乱世。為達成天下統一，今川義`（= `chapter_intro` 译文“时值乱世。为达成天下统一，今川义…”，借字 glyph 正常渲染）。 |
| **与 R3 的关系** | R3 全量译文（BNS 11,863 条、0 blocking）在本轮真正写入游戏；R3 的 12 字载体 PoC 扩展为 625 字全量图集；EBOOT 仍按 R3 结论保持日文（E4），E3/E1 路线保留。 |
| **尚未完成** | EBOOT UI 全量汉化（变长文本回写）；ruby 注音 291 条（竖排旁白等仍日文）；33 条隐藏控制叶；控制字节/换行格式精修；0.0.x 纯借字回退版；战斗/存盘全流程验证。 |

---

## 1. 本轮范围与决策

按 R4 计划，本轮优先打通 **BNS 文本 + 载体内嵌字库**，UI 暂留日文（用户已接受的 E4 方案）；E1/E3 作为后续 UI 回写路线保留（R3 已验证）。

- **文本范围**：R3 的 11,863 条 BNS 译文（含 complex 511、ruby 基文 253）；`voice_cue_table` 不译；ruby 标记结构本轮未改；33 条隐藏控制叶（1045:16、1047:17）保持日文。
- **长度策略**：文本包容器重建（变长），内联串等长替换，ruby 整条保留；BNS 归档按原 0x800 对齐重排，总大小不超原文件。
- **字库策略**：载体槽重绘为主 + 借字/直用 + 标点/ASCII 全角映射；EBOOT UI（仍日文）用到的字符全部保护；625 个 carrier 从 974 个 spare 槽分配，余 349。
- **未做 0.0.x 借字回退版**：实际译文有 625 个字符在现有字库中无对应 glyph（也无 R1 借字映射）；纯借字版需大规模同义改写/替代，本轮不做；以载体版 `0.4` 为主。

---

## 2. 字库映射与全量图集

### 2.1 映射（`work/r4/char_mapping.json`）

| 类别 | 数量 | 说明 |
|---|---:|---|
| 新 BNS 全部非 ASCII 字符 | 3,244 | 覆盖 changed 3,007 + fixed-only 237；无未映射 |
| direct（原字可用） | 1,932 | changed 1,695 + fixed-only 237 |
| borrow（借字：繁体/日文形） | 685 | R1 `common_3500.borrow_map/st/jp` 中目标在字库者 |
| carrier（载体重绘） | 625 | 从 spare 974 分配；优先非 hanzi 133，再 L2/L1 罕用 |
| punct | 2 | `·`→`・`、`—`→`―` |
| ASCII 全角映射 | 48 | 文本内 ASCII（数字/字母/括号等）→ 全角；`[tags]`、`＠voice` 保留 ASCII |

- 受保护槽：**2,760**（新 BNS 全部用字 2,483 + EBOOT UI 用字 1,841（额外 265）+ `・`/`―` + 11 个 ASCII 全角目标 `＃Ｔ＿ａｃｆｋｎｔｕｙ`）；spare **974**；已用 625，余 349。
- 载体分布：page0/1/2/3 = 197/102/127/199；每字独立槽，slot 互异。

### 2.2 图集（`work/r4/entry12_full.bin`）

- 大小 **4,259,948B**（与原 entry12 等长）；由**原始 entry12**（BNS `0x217800`）重建，SHA-256 **`429230abc04c88190a482f0401c83cb33272f24563c175a033059341ac27293a`**；G1T `0050` 重新解析通过（4×1024² + 1×256² DXT5）。
- 625 个载体用 **Noto Sans SC Medium 30px** 渲染到 32×32 格（1px margin），DXT5 alpha 编码并 patch 4 页；逐字回读 **MAE 均值 1.82 / 中位 1.835 / P95 2.48 / 最大 2.98（/255）**，单像素最大 |Δ|=18；625/625 字形有效。
- **保护校验**：2,760 个受保护槽 alpha 差异 **0**（2,826,240 px；RGB 亦 0）；全部 3,109 个非载体槽 RGBA 差异 0；page4/header 逐字节不变；差异仅在 40,000 个 carrier DXT5 块内。
- 预览：`work/r4/font_full_preview.png`（实际样文 + 高频 40 字 before→after + 625 字网格）；证据副本 `deliverables/0.4_evidence/r4_ep04_font_full_preview.png`。
- 已知取舍：`name_kanji` 等未盘点表若包含被覆盖的罕用 L2/L1 字，会显示重绘字；EBOOT UI 仍日文已保护。

---

## 3. 译文→BNS 回写

### 3.1 文本重建与编码

- 由 `work/bns/text_inventory.jsonl` + `bns_translated.jsonl` 重建 **13,401** 个 changed 出现（文本 13,558 行中的变更部分）：
  - **文本包**：12,331 条替换（包含 `stage_script`/`weapon_script`/`reward_script` 等文本包，以及 `event_script`/`battlefield_lore`/`character_bio` 等）。
  - **内联串**：1,070 条（`weapon_names_inline` 654、`stage_rules_inline` 401、`reward_items_inline` 15）全部落在文本包叶子/内联位置；**等长替换，0 跳过**。其中 670 条精确等长，400 条译文较短用全角空格/ASCII 空格补齐（尾部填充）。
  - **ruby**：291 条保留原样（基文译文已存但未写入；避免破坏未定位的头部表）。
  - 未变化的 3,350 行（voice_cue、无日文、控制叶等）保持原样。
- **格式控制**：为规避 MT 对 `\x0c/\x10` 的位置不一致（67 处 mismatch），译文中的控制字节统一去除；未译文本保留原控制。代价：复杂文本中的人名高亮/颜色效果丢失；文本本身可读。
- **标签/语音/换行**：`[...]` tags、`＠voice`、`\r`、换行原样保留；换行差异按实际 LF 重算逻辑长度。
- **ASCII**：译文正文 ASCII → 全角（`A`→`Ａ`、数字→全角等）；tags/voice 保持 ASCII。
- **验证**：`tools/r4/verify_build.py`：textpack 12,331 叶子全部与预期字节一致；2,044 个未变叶子一致；1,343 个 binary 子块一致（其中 462 含 inline 替换）；1,401 个未改条目逐字节一致；entry12 一致；**0 errors**。

### 3.2 BNS 容器结构（独立复核见 `analysis/r4_bns_layout_report.md`）

- 全部 601 个含文本 container 条目 + 29 个 ruby 条目；**802 个容器 roundtrip 逐字节 0 差异**（本实现）/ 630/630 文本条目 0 差异（独立实现）。
- 事件/entry 8：叶子 `size = len(cp932)+1+#LF`（逻辑长度会越过 NUL 覆盖后续字节，不额外保存）；窗口/嵌套逻辑已按实际 LF 重算。
- gap/trailing 全部为 0x00（801 gap 1,610B + 362 trailing 804B），容器重建保留 gap 字节；尾部 spare 全 0。
- 1050–1435 脚本条目：文本包为顶层 container 直接子块，binary 叶子保留 raw；inline 等长原位安全；未发现指向文本包的引用。
- 最终 BNS：2,611,531,776B；SHA-256 **`6d9433ddc5a6b05c5aad4015277e3561bb484074e4e7ece4344d4ef75e992f84`**；600 个条目重建 + entry12 替换，其余 1,401 条逐字节相同；used **2,611,425,280B**（余 106,496B）。
- 独立复核（r4-bns-layout）：与最终 BNS 对比，text/binary 内容 **0 不一致**；仅 376 个条目因保留原 gap 长度有 +1–3B 对齐差异（合计 +132B，不影响布局/大小）；无功能影响。

---

## 4. ISO / 解压文件夹 / 运行验证

### 4.1 构建产物

| 产物 | 路径 | 说明 |
|---|---|---|
| 解压文件夹（优先交付） | `work/build/0.4_SM3E_CN/` | 7.35GB 完整游戏目录（原 ISO 解包）；`PS3_GAME/USRDIR/LINKDATA_PS3.BNS` 已替换；EBOOT 原版；附 `README_CN_0.4.txt` |
| 补丁 ISO 副本 | `work/test_iso/sm3e_bns_full.iso` | 7,892,107,264B；SHA-256 `06de47166166cb4a62e835d179be63b2671572663b32853b9b3b6eb6c6d5dd61`；与原始 ISO 仅 BNS 区域不同；原始 ISO SHA 未变 |
| BNS 文件 | `work/r4/LINKDATA_PS3.BNS.full` | SHA-256 `6d9433dd…f84`；可单独用于替换/回滚 |
| 字库 | `work/r4/entry12_full.bin` | SHA-256 `429230ab…93a`；BNS entry 12 已内嵌 |
| 字体预览/报告 | `work/r4/font_full_preview.png`、`font_full_report.md`、`font_full_verify.json` | 625 字完整表、MAE、保护校验 |

### 4.2 RPCS3 运行记录（`rpcs3_sandbox_workaround.exe`，Vulkan + Async Recompiler，窗口 1280×720）

- **`r4full2`（320s）**：完整汉化 ISO 启动成功（Title `戦国無双３ Empires` / Serial `BLJM60990`）；读旧存档 → 标题 → 安装提示选“いいえ” → 主菜单 → 戦史演武 → 大名選択 → 城下町 → ゲーム設定 → 設定確認（← + ○）→ 开局过场（竖排旁白为 ruby，仍日文）→ 政略画面（施設建設、森蘭丸教程对白——EBOOT 日文，符合 E4）；全程 60FPS 左右，**无崩溃/无 fatal/无 error hits**；截图 `artifacts/screenshots/r4full2_*`（157 张）。
- **`r4chaos`（260s）**：完整汉化 ISO → 主菜单 → **争覇演武 → シナリオ選択**；地图底部说明显示中文：**`時値乱世。為達成天下統一，今川義`**，对应 `chapter_intro` 译文首行“时值乱世。为达成天下统一，今川义…”（后续行在源码中换行，底栏仅显示首行）；`時/値/為/達/統/義` 为借字 glyph，渲染正常、无花屏/串格；截图 `artifacts/screenshots/r4chaos_104_214s.png`；裁切 `deliverables/0.4_evidence/r4_ep01b_bns_chapter_intro_bar_crop.png`。
- **`r4full`（203.5s，emulator 探针）**：全汉化 ISO 启动/读档/菜单/教程/城下町正常；无 fatal、0 error hits；确认 EBOOT 教程（`侵攻戦について`）仍日文（预期）。
- **导航配方**：`work/r4/nav_recipe.md`（从启动到主菜单/戦史演武/政略画面、按键时间表、`--key-schedule`、截图索引）；截图 `artifacts/screenshots/r4_nav_*`。
- 结论：**BNS 文本回写/字库在实机路径可用**；至少 `chapter_intro` 已目视中文；其他类别经结构/字节校验与离线抽取验证，实机逐类画面（列传/合战解说/战斗消息等）仍待 R5 补验。

### 4.3 与预期/未达项

- 开场竖排旁白（`尾張にて その葬儀が 執り行われた`）为 **ruby/事件演出文本**，本轮保留原样 → 显示日文；记录为限制。
- 争覇演武底栏仅显示 `chapter_intro` 首行；后续行/其他类别未逐屏确认。
- 顾问对白（森蘭丸）、教程（侵攻戦について）、菜单等为 **EBOOT UI**，仍日文，符合 E4；UI 译文数据（`ui_formal_translated.jsonl`）已备，待 R5 回写。
- 载体字（625 个）未在 R4 实机画面中单独确认；R3 已实机验证 3 个载体字（你/们/吗）+ 2 原字，R4 全量图集经保护/MAE/预览离线验证；同一渲染路径，但建议 R5 在列传/战斗等画面补看 carrier 混排。

---

## 5. 质量与限制

1. **翻译**：沿用 R3 全量 MT（0 blocking、23 条人工兜底），未逐条精校；本轮未改译文（除控制字节去除）。
2. **格式**：控制字节去除（高亮丢失）；换行 164 条差异未重排；内联 400 条尾部补空格；`·→・`、`—→―`、ASCII 全角化；混排借字（繁/日形）与载体简体。
3. **ruby**：291 条未写入；竖排旁白仍日文。
4. **隐藏控制叶**：33 条未入 inventory（1045/1047 的 16/17 条）保持日文。
5. **UI**：EBOOT 未改；全量 UI 变长回写未做；E1 fake SELF/E3 路线保留（R3 已 PASS）。
6. **纯借字回退 0.0.x**：未构建；625 个字符无既有字形，需要替代/改写方案。
7. **验证范围**：未做完整战斗、存盘/读盘循环、长时稳定性；`name_kanji` 罕用字重绘副作用未检查；真机未验证；不宣称 Playable。
8. **回滚**：将原 `LINKDATA_PS3.BNS`（SHA `ea525566…4730`）放回即可；EBOOT 未动；原 ISO/BNS 哈希复核未变。

---

## 6. 复现

```powershell
# 1) 译文重建/字符集分析（已生成）
python tools\r4\analyze.py
python tools\r4\charset.py
python tools\r4\build_strings.py

# 2) 全量映射+图集（r4-font）
python tools\r4\build_full_atlas.py

# 3) 编码/构建 BNS（0 errors；写入 work/r4/LINKDATA_PS3.BNS.full）
python tools\r4\build_full.py --build --atlas work\r4\entry12_full.bin --bns-out work\r4\LINKDATA_PS3.BNS.full
python tools\r4\verify_build.py work\r4\LINKDATA_PS3.BNS.full

# 4) ISO 副本（仅 BNS 区替换）
python tools\r4\inject_iso.py work\r4\LINKDATA_PS3.BNS.full work\test_iso\sm3e_bns_full.iso

# 5) 解压文件夹：Bandizip 解包原 ISO 后替换 PS3_GAME\USRDIR\LINKDATA_PS3.BNS（work/build/0.4_SM3E_CN/）
# 6) RPCS3 运行/导航：见 work/r4/nav_recipe.md、tools/rpcs3/run_rpcs3_test.py、work/r4/send_keys.py
```

> 原始 ISO SHA-256 `a2098634…c455b7` 未变；原 BNS `ea525566…4730`、EBOOT.BIN/ELF 未变；所有写入在 workspace。

---

## 7. 下一轮（R5）建议

1. **UI 回写（P0）**：基于已完成的 `ui_formal_translated.jsonl`，评估 E1 fake SELF 下 EBOOT `.rodata` 变长重排 + 6 张指针表更新（或 E3 补丁分层）；先做菜单/系统/教程，再姓名/事件；`Load Save` 旧存档 SFO 文案不在 EBOOT，需另行考虑（保持/改写 SFO）。
2. **ruby 与旁白**：解析 1466–1494 头部 2*count u32（指向条目外表，未定位）；或对竖排旁白做基文写入/保留双语策略。
3. **格式精修**：恢复控制字节/人名高亮；换行/行宽重排（164 条）；内联补空格改为模板/重排；`name_kanji` 重绘影响检查。
4. **实机逐类验证**：武将列传/合战场解说/战斗消息/战况/事件对话；战斗/存盘流程；carrier 混排画面；收集问题清单并修正。
5. **回退版/交付**：如需要，构建 0.0.x 纯借字回退（替代/改写 625 字）或 0.0.x 简化字库版；完善 0.4 发布说明、哈希、回滚、脚本；最终版本说明。
6. **质量收口**：剩余 ~167 万 MT 额度用于抽检/返工（优先 plus/lite）。
