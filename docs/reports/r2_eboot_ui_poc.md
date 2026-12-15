# R3 P0-1：EBOOT UI 文案正式盘点 + EBOOT 修改/显示 PoC（E3 / E1 / E2）

> 任务：`task-6`（R3 P0-1 执行者 `r2-eboot-ui`）
> 日期：2026-12-15（Asia/Hong_Kong）
> 环境：RPCS3 `v0.0.44-20769-33afa21f`（Windows；低完整性沙箱用 `rpcs3_sandbox_workaround.exe`；官方 `rpcs3.exe` 未改）；EBOOT `work/extracted/PS3_GAME/USRDIR/EBOOT.elf`（8,577,560 B，SHA-256 `20df4af4…a637`）
> 结论：**① 正式 UI inventory 完成并落盘（7,974 条 / 74,640 字符；其中 translatable 5,914 条 / 62,868 字符）；② E3 运行时补丁 PASS（AutoSave 提示 `オートセーブ`→`テストパッチ`，截图）；③ E1 以 RPCS3 的 Debug/Fake SELF 路线 PASS（`EBOOT.BIN` 重建为假 SELF，直接显示修改后文本；真机零售 SELF 重签仍因无密钥/工具阻塞）；④ E2（解密 ELF 直接当 EBOOT.BIN）FAIL（RPCS3 报 `Missing decryption key for the disc` 并 0xC0000409 退出）；⑤ 附加：12 字载体字体图集 `entry12_poc.bin` 实机回写 BNS entry 12 并在 AutoSave 提示显示 `你们好吗？`（3 个载体字 + 2 个原字，无花屏/串格）。**

---

## 0. 结论摘要

| 项 | 结果 | 关键证据 |
|---|---|---|
| 正式 UI inventory | **完成**：`work/ui/eboot_ui_inventory.jsonl` 7,974 行 / 74,640 字符（唯一文本 7,910 / 74,431）；translatable 5,914 行 / 62,868 字符（唯一 5,860 / 62,697）；另 9 类、token/引用/去重/差异 | `work/ui/eboot_ui_summary.json`、`work/ui/eboot_ui_coarse_diff.json`、`work/ui/eboot_ui_diff_samples.md` |
| 与粗扫（7,852 / 73,180）差异 | 逐条对账：精确匹配 7,756（文本全同）；74 条粗扫起点错位（PUA 前缀）；22 条误报；63 条重复出现（粗扫按文本去重，正式保留每次出现）；81 条粗扫漏项（441 字符）。粗扫 7,852 = 7,756+74+22；正式 7,974 = 7,830+63+81；正式行数 +122、字符 +1,460 | 同上 §2 |
| E3 运行时补丁（RPCS3 patch.yml） | **PASS**：AutoSave 提示两条 `オートセーブ` 均改为 `テストパッチ`，截图可见；patch engine 日志 `Applied patch … (<- 12)` | `artifacts/screenshots/eboot_e3_patch_window_07_030s.png`、`artifacts/logs/eboot_e3_patch_window_RPCS3.log`、`work/ui/patches/` |
| E1 SELF 重建/重加密 | **部分 PASS（仅 RPCS3）**：无 PS3 密钥/scetool，零售 SELF 重签阻塞；改用 RPCS3 原生支持的 **Debug/Fake SELF**（`se_flags |= 0x8000`）重建 `EBOOT.BIN`，RPCS3 成功加载并显示改写后的 `テストパッチ`；ISO 副本与原始 ISO 差异全部落在 EBOOT.BIN 区域（8,542,388 B） | `work/ui/EBOOT_fakeself_patched.BIN`（SHA-256 `5e99c05e…8322`）、`artifacts/screenshots/eboot_e1_fakeself_window2_04_013s.png`、`artifacts/logs/eboot_fakeself_build.json` |
| E2 解密 ELF 直接替换 EBOOT.BIN | **FAIL**：RPCS3 把 EBOOT.BIN 非 `SCE\0` 的 ISO 判定为加密 ISO，报 `Missing decryption key for the disc`，4.01 s 后 `0xC0000409` 退出；未到 Title/PPU | `artifacts/logs/eboot_e2_elf_headless_RPCS3.log`、`_stderr.txt`、`_metadata.json` |
| 载体字体 R2 P0-3（扩展） | **PASS**：`entry12_poc.bin`（=原 entry 12，仅 page3 5,814 B 变化）写回 ISO 的 BNS entry 12；E3 carrier 补丁把 AutoSave 首句改为 `你们好吗？　`（你=髻 `E99F`、们=鵄 `E9F5`、吗=麒 `EA69`、好/？为原字），截图显示 `你们好吗？　オートセーブに対応しています。`，无花屏/串格；并进入 Load Save | `artifacts/screenshots/eboot_font_carrier_window_04_013s.png`、`_05_015s.png`、`_08_027s.png`、`work/test_iso/sm3e_font_poc.iso`、`artifacts/logs/font_iso_poc.json` |
| E4（UI 暂留日文） | 仅在“必须真机零售 SELF”且拿不到密钥时作为退路；本机 RPCS3 交付可用 E1-fakeSELF 或 E3，不需要 E4 | §6 |

**重要澄清（Load Save 屏文案来源）**：`Load Save` 界面（RPCS3 原生 overlay，`overlay_save_dialog.cpp`）显示的 `セーブデータ01`、`戦史演武 : 00　争覇演武 : 00`、`プレイ時間 : 0:00:06` **不是 EBOOT 字符串**，而是旧存档 `<SAVE_BACKUP>/PARAM.SFO` 的 `SUB_TITLE` / `DETAIL` / `TITLE` 字段（已核对 SFO 字节）。因此：
- 改 EBOOT 里的 `セーブデータ`/`プレイ時間` 相关串**不会**改变已存在存档在 Load Save 屏上的显示；
- EBOOT 中确有一组**新存档写入时使用的标签/模板**（`プレイ時間　：` 0x64a4c0、`無双演武クリア：` 0x64a4d0、`人` 0x64a4e8、`所持金　　：` 0x64a4f0、`支配国　　：` 0x64a500、`武将数　　：` 0x64a510、`難易度　　：` 0x64a520、`シナリオ　　：` 0x64a530、`戦史演武　　：` 0x64a540、`争覇演武　　：` 0x64a550、`中断データ　　：あり/なし` 等，位于 T4 表，已收入 inventory（class=menu），可在新建存档/游戏内状态屏生效；
- 故 E3 显示验证改用 **AutoSave 提示**（EBOOT 真字符串，T4 `0x82ad4c` → `0x6497a0`），同样清晰可见、可复现。

---

## 1. 正式 UI inventory

### 1.1 数据结构（从 ELF 头 + `work/rpcs3_src` 交叉确认）

- EBOOT.elf：ELF64 BE PPU；`PH0` 文件偏移 `0x0` → 虚拟地址 `0x10000`（**VA = 文件偏移 + 0x10000**），`filesz 0x7b75e8`。UI 字符串池位于 .rodata 段（section header 12）：文件 **`0x5bedc0–0x64fc98`**（593,624 B）。
- 字符串为 **cp932、NUL 结尾**；真实 UI 文本从 **`0x5fa430`**（`開発チュートリアル１`）开始，最后一条为 **`0x64a6a8`** 的 `オートセーブの対象となるセーブデータが…`（163 B，止于 `0x64a74b`）。之后 `0x64a750+` 是 ASCII 键名/指针表（`~膠` 等二进制误报由此排除）。
- **指针表（BE u32 VA）** 是权威索引；6 张主表全部目标均为合法字符串起点（`bad=0`）：

| 表 | 数据偏移 | 条目 | 唯一目标 | 目标范围（文件偏移） | 内容 |
|---|---|---:|---:|---|---|
| T1 `tutorial` | `0x820edc` | 512 | 504 | `0x5fa430–0x5fceb8` | 209 条教程/提示 + 303 条数字串 `"209".."511"` |
| T2 `main_ui` | `0x8216f4` | 8,216 | 6,756 | `0x5fcf10–0x6285a8` | 总表：单字汉字表 + 帮助/效果 + 系统 + 菜单 + 姓名读音等 |
| T3 `scenario` | `0x829a54` | 452 | 452 | `0x624630–0x62bef0` | 战役/事件标题 + 战斗教程 |
| T4 `system` | `0x82ad4c` | 71 | 70 | `0x649648–0x64a6a8` | 系统/存档/安装/奖杯/下载/状态标签 |
| T5 `names` | `0x7c0738` | 3,953 | 3,699 | `0x61a600–0x6339d8` | 人名/地名 + 读音 + 假名表 |
| T6 `misc` | `0x7c4574` | 276 | 270 | `0x6340b8–0x637330` | 平假名表 + 资源名 + 武将名/大名名 |

- 非文本池（同区域，见 `eboot_ui_pool_other.jsonl`）：
  - **JIS 汉字表** `0x5fcf10–0x603438`：3,237 个 8B 槽（3,236 个单字汉字 + `0x5fd140` 一个空槽），供姓名输入；`name_kanji`；
  - **假名/数字/标点字符表**：`0x632760` 标点 6、`0x633818–0x634048` 假名/全角数字 261、`0x6340b8–0x634210` 平假名 43、`0x634220–0x6343c0` 全角/ASCII 字母 26；
  - **数字表** `0x5fc548–0x5fcec0`：`209..511` 共 303 条（T1 尾部）；
  - **ASCII 资源/引擎串** 2,883 条（`/movie/*.MO`、`/event/*.bin`、`ui_*.brlyt`、`effe_*`、`W_Root`、`Skeleton`、`SysCache`、`%s/%04d_%08x`、禁词表 `SNCE/BITCH/FUCK...` 等），`non_ui`；
  - 被排除的二进制碎片：池前 254 条（`0x5e405f–0x5f2810`，`身_fStarScale`、`瀏_vOffsets[2]` 等符号名/浮点）；池后 55 条（指针表 `~膠` 等）；二进制区 `0x62daa0–0x633818` 内 2 条（`C園`×2，`0x62f540/48`）；rodata 其它非文本块 27,896 条未逐条列出。

### 1.2 解析规则（可复现：`tools/ui/eboot_ui_inventory.py`）

1. 取 .rodata（`0x5bedc0–0x64fc98`）按 NUL 切分；另接受**指针精确指向、但前面紧邻二进制数据**的少数串（如 `0x62d9f0 無効ゲート`，前面是 16B 表无 NUL；由 `0x7e33fc` 指针确认；`boundary=pointer_after_binary`）。
2. 严格 cp932 解码；字符类白名单：ASCII、`\n`/`\t`、平/片假名+`ー`、汉字、日文标点（`、。「」『』（）` 等）、全角 ASCII、PUA（`U+E000–E0FF` = 按钮图标/控制符，如 `\ue000`…`\ue00f`）、符号（`× ± ÷ ○ ● □ ■ △ ▲ ①`、`㌔` 等 CJK 兼容/数学/箭头字符）；拒绝 C0 控制符（除 `\n\t`）、`0x7F`、未映射字节；半角假名占比过高判为二进制碎片。
3. 池内文本要求含 ≥1 个真实日文字符（假名/汉字）；`textlike` 之外按 ASCII/字符表归入 other。
4. 引用：对齐 BE u32 全文件扫描（目标 VA = 起点 + 0x10000）；记录 `ref_count`、`ref_data_offsets`、`in_tables`/`table_positions`；6 张主表命中 **7,818 / 7,974** 条（98.0%），**156 条**未被主表直接引用（多为菜单短标签/军势名/调试文本，部分由其它数据表或代码引用）。
5. 去重：保留每次出现（`offset` 主键），另给 `dup_group`（首次 offset）、`dup_count`、`dup_index`；唯一文本 7,910。
6. 分类：基于 **区域（region）+ 指针表 + 内容规则**（见 §1.3）；`translatable`、`likely_internal`、`subclass`、`region`、`notes` 一并输出，root 可按需再筛。

> 分类是**规则启发式**（区域+关键词+长度/标点/占位符），不是人工逐条语义标注；`class` 供工作清单分组，`region`/`subclass`/`in_tables`/`likely_internal` 保留原始线索，可复核与重分。`likely_internal=true` 共 501 条（`イベント進行メッセージN` 223、`地名N` 52、教程消息键/标题 159、`ダミーN` 13、`名乗りN` 等对话键 31、调试 23…）。

### 1.3 分类统计（`eboot_ui_inventory.jsonl`，按 offset 排序，id `EUI-00001…`）

| class | 行数 | 字符 | 唯一文本 | translatable 行 | subclass 构成 |
|---|---:|---:|---:|---:|---|
| `menu` 菜单/按钮/标签/物品/设施名 | 554 | 2,891 | 550 | 554 | label 437、button_guide 66、item_name 53 |
| `tutorial` 教程/引导 | 556 | 19,162 | 556 | 556 | tutorial_message 336、message_key_or_title 159、battle_tutorial 57、tutorial_title 4 |
| `help` 帮助/效果说明/人物介绍/术语 | 179 | 3,120 | 179 | 179 | description 118、profile 41、help_topic_title 20 |
| `system` 系统消息/对话框/错误/存档 | 585 | 12,681 | 584 | 585 | dialog_or_message 493、message 75、mission_objective 17 |
| `template` 含 `%` 占位符模板 | 171 | 4,200 | 170 | 171 | message_template 136、event_template 19、help_template 13、tutorial_template 3 |
| `name` 人名/军势名/战场名/地名/战役名/标题 | 3,412 | 12,784 | 3,384 | 3,409 | person_name 1,876、battle_name 939、scenario_title 394、place_name 98、title 69、army_name 33、product_title 3（不译） |
| `event` 事件/剧情/商店对白 | 460 | 8,069 | 460 | 460 | event_progress 259、shop_dialogue 170、dialogue_key 31 |
| `reading` 读音（不译） | 1,746 | 8,080 | 1,744 | 0 | person_reading 1,572、facility_reading 65、place_reading 58、item_reading 48、reading 3 |
| `debug` 调试/占位（不译） | 311 | 3,653 | 310 | 0 | placeholder_event_message 223、placeholder_place_name 52、debug_message 23、placeholder_dummy 13 |
| **合计** | **7,974** | **74,640** | **7,910** | **5,914** | — |

- **待译主体（translatable）**：**5,914 行 / 62,868 字符**（唯一 5,860 / 62,697）：
  - 非姓名 UI/系统/教程/帮助/模板/事件：**2,505 行 / 50,123 字符**（唯一 2,496 / 50,092）；
  - 姓名/地名/战役名/标题：**3,409 行 / 12,745 字符**（唯一 3,382 / 12,674；含人名 1,876、战场名 939、战役名 394、地名 98、标题 69、军势名 33）。
- **不译**：2,060 行 / 11,772 字符（读音 1,746 + 调试 311 + 游戏标题 `product_title` 3）。
- 区域分布（region）见 `eboot_ui_summary.json` 的 `region_stats`；关键区块：`person_names` 3,293（name 1,721 + reading 1,572）、`battle_names` 939、`tutorial_1` 201、`tutorial_2` 389、`scenario_titles` 397、`event_progress` 397、`ui_messages_2/3` 317/318、`officer_names` 155、`officer_settings_help` 129、`mode_menu_desc` 124。

### 1.4 token 统计（`eboot_ui_summary.json` → `token_stats`）

| token | 行数 | 出现次数 / 说明 |
|---|---:|---|
| 含 `%` 占位符 | **181** 行 / 4,356 字符 | 其中 `template` 171 行；`debug` 10 行（`%d年`、`箱庭下地番号%02d`、`名前ID : %03d`、`座標(%02d, %02d)`、`種類 : %d`、`エリア区分 : %03d`、`高さ : %03d`、`3D座標 : x:%.2f…`、`%sが既に滅亡…`、`しかも%sは…`） |
| `%s` / `%d` | **171** 行（去掉 debug 的 10 行） | `%s` 177、`%d` 121、`%2d` 5、`%6d` 1、`%02d` 3、`%03d` 3、`%.2f` 3（次数） |
| `[ss]` / `[/]` | **260** 行（`[ss]` 204 行、`[/]` 260 行） | `[ss]` 308、`[/]` 490、`[se]` 149（100 行）、`[sa]` 31（27 行）、`[g]` 2 |
| 换行 `\n` | **870** 行 | 多行排版文本 |
| PUA 按钮图标（`\ue000–\ue00f` 等） | **93** 行 | 如 `\ue00e選択　\ue003空白　\ue002詳細`（已归 menu/button_guide） |
| 纯假名（`kana_only`） | **1,779** 行 | 其中 `reading` 1,746；其余 33 行为纯假名标签/消息（`ダミー`/`セーブ`/`ロード`/`いらっしゃいませ` 等） |
| 半角假名 | 0 行 | 真实文本不使用半角假名 |

> 与粗扫对比：粗扫 `%s/%d` 170 条 → 正式 171 条（补上 `%sを２×２に配置することで進化する`，粗扫因 `×` 不识别漏掉）；粗扫 `[ss]/[/]` 253 条 → 正式 260 条；粗扫 `\n` 866 → 正式 870；粗扫 `kana_only` 1,771 是“纯假名=读音”的粗略口径，正式拆为读音 1,746 + 纯假名标签/消息 33。

### 1.5 与粗扫（R1 `eboot_ui_candidates.jsonl`）的差异

粗扫口径（`tools/mt/ui_calibration.py`）：区域 `0x5e0000–0x650000`、`len≥4 字节`、允许字符集不含 `× ± ㌔ ①` 与 `0xF0–0xF9`（PUA 前缀）、**按文本去重保留首次出现**、`printable/len≥0.8`。结果 **7,852 行 / 73,180 字符**（kana_only 1,771）。

正式：**7,974 行 / 74,640 字符**（唯一 7,910 / 74,431）。逐条对账（`eboot_ui_coarse_diff.json`）：

| 粗扫行去向 | 数量 | 说明 |
|---|---:|---|
| 精确命中（offset 与文本均一致） | **7,756** | 文本差异 0 |
| 起点错位（粗扫从串中间开始） | **74** | 粗扫跳过 PUA/控制符前缀（如 `\ue00eまたは\ue00cで…` 从 `@で…` 开始）；正式给出完整串，并在 `interior` 记录 delta |
| 误报 | **22** | 21 条为池前二进制/符号名（`身_fStarScale`、`瀏_vOffsets[2]`、`扈#ﾗ\n?` 等 `0x5e405f–0x5f2810`）+ 1 条 SH13 指针数据碎片 `0x64fffc ｲ$鉛` |
| 合计 | **7,852** | — |

正式行的来源（对账）：7,756 精确 + 74 起点错位覆盖 = 7,830；**63 条重复出现**（粗扫按文本去重只留首次；如 `川中島の戦い` 0x605c28/0x6245f8、`忠勝` 0x605e08/0x61a868、`鍛冶屋` 0x6092b0/0x61ace8 等）；**81 条粗扫真正漏项**（441 字符）= 7,830 + 63 + 81 = **7,974** ✓。

81 条漏项原因（`eboot_ui_diff_samples.md`）：
- 单字/2 字短标签 25 条（`刀`、`槍`、`軍`、`家`、`春`、`夏`、`秋`、`冬`、`国`、`城`、`市`、`畑`、`寺`、`砦`、`猫`、`志`、`絆` 等）；
- 短人名/地名 22 条（`実乃`、`水原`、`高春`、`景恒`、`くのいち`、`ガラシャ`、`立花誾千代` 等）；
- PUA 前缀/控制符 23 条（`\ue002１文字削除する`、`\ue003試聴`、`\ue00cモデル移動…`、`\ue00e選択…` 等操作提示）；
- 短串（cp932 <4 B）6 条（`不覚…`、`未使用`、`クク…以後、頼む…` 等）；
- 其它 5 条（`クク…失敗か…。`、`魁美容師と誾千代` 等边界/规则差异）。
- 粗扫独有文本 96 条 = 22 误报 + 74 起点错位碎片（`@で施設を設置します`、`Bボタンを…` 等）；正式无此文本。

> 结论：粗扫的 7,852/73,180 与已知 6,081 非假名/1,771 纯假名基本可作为“唯一文本、散文式 UI 串”的近似，但含 22 条误报、漏 81 条短/PUA 串、并把 74 条串截掉前缀。**翻译工作请以 `eboot_ui_inventory.jsonl` 为准**；`work/ui/eboot_ui_candidates.jsonl` 原地未改（MT 流水线仍在读取），另存 `eboot_ui_candidates_coarse.jsonl`（同内容）与 `eboot_ui_candidates_formal.jsonl`（兼容字段 offset/text/chars/kana_only + class/translatable/id，可直接替换）。

---

## 2. E3：RPCS3 运行时补丁（PASS）

### 2.1 机制（`work/rpcs3_src` 确认）

- `Utilities/bin_patch.cpp`：`patch_engine` 启动时加载 `patches/patch.yml`、`patches/<TITLE_ID>_patch.yml`（`patches/` = `fs::get_config_dir()`，即 `work/rpcs3/rpcs3-v0.0.44-20769/patches/`）；**只有** `config/patch_config.yml`（= `get_config_dir(true)`）里 `Enabled: true` 的补丁才会应用。
- 主程序 key = `PPU-<sha1>`（`ppu_load_exec` 按 LOAD 段的 `p_vaddr/p_memsz/内容` 计算；日志可见 `ppu_loader: PPU executable hash: PPU-e618fd4c336378dec30f67d4c9441ef23475de2e`）。
- 主程序补丁偏移 = **PPU VA**（`_main.get_ptr(addr)`）；本 EBOOT `VA = 文件偏移 + 0x10000`。
- `be16` 写大端 u16（适合 cp932 双字节）；`utf8` 类型只 memcpy UTF-8 字节，不能承载任意 cp932 字节，故未用。
- 补丁文件格式：`Version: 1.2` → `<hash>:` → 描述 → `Games: {All: {All: [All]}}` → `Patch: [[be16, 0xVA, 值], …]`；`patch_config.yml` 为 `<hash>: {描述: {All: {All: {All: {Enabled: true}}}}}`。

### 2.2 目标与补丁内容

- 目标：AutoSave 提示串（T4 `0x82ad4c` 第 6 项 → 文件 `0x6497a0`，VA `0x6597a0`，126 B / 64 字符）：
  ```
  このゲームはオートセーブに対応しています。\nオートセーブ中はＨＤＤアクセスランプが\n点滅します。その間は電源を切らないでください
  ```
- 变体 A（kana 证明）：`オートセーブ` → `テストパッチ`（6 字符/12 B，等长；两处）。
  - 两处起点：文件 `0x6497ac`（VA `0x6597ac`）与 `0x6497cb`（VA `0x6597cb`）；各 6 个 `be16` = 12 项：
    `テ 8365=33637`、`ス 8358=33624`、`ト 8367=33639`、`パ 8370=33648`、`ッ 8362=33634`、`チ 8360=33632`（偏移依次 +0,+2,+4,+6,+8,+10）。
  - 结果文本：`このゲームはテストパッチに対応しています。\nテストパッチ中はＨＤＤアクセスランプが\n点滅します。その間は電源を切らないでください`（全部字形在 EBOOT 字体表 `0x7F7770` 中，已核对）。
- 变体 B（字体 carrier，见 §5）：`このゲームは` → `你们好吗？　`（同为 6 字符/12 B；写入码 `E99F E9F5 8D44 EA69 8148 8140`；VA `0x6597a0..0x6597aa` 6 项）。
- 可交付补丁文件（两份均保存，任一 `enable` 可切换）：`work/ui/patches/eboot_e3_autosave_kana.BLJM60990_patch.yml` + `.patch_config.yml`、`work/ui/patches/eboot_e3_autosave_carrier.BLJM60990_patch.yml` + `.patch_config.yml`。脚本 `tools/rpcs3/eboot_ui_patch.py`（`check/enable/disable/status/log`，`--variant autosave_kana|autosave_carrier`）。
- 运行后已**关闭**（`patches/` 与 `config/patch_config.yml` 清空），避免污染后续基线。

### 2.3 运行与结果（kana 变体）

- 命令：`python tools\rpcs3\run_rpcs3_test.py "<原始ISO>" --mode window --duration 42 --screenshot-start 7 --screenshot-interval 2 --key-schedule "17:space,z,x,c,v,a,s,d,w,return,backspace" --key-interval 0.35 --key-mode both --exe work\rpcs3\rpcs3-v0.0.44-20769\rpcs3_sandbox_workaround.exe --tag eboot_e3_patch_window`（原 ISO 只读；测试副本 `work/test_iso/sm3e_bns_eqlen.iso` 未被本项使用/修改）。
- 日志（`artifacts/logs/eboot_e3_patch_window_RPCS3.log`）：
  - `PAT: Loading patch config file …/config/patch_config.yml`
  - `PAT: Applied patch (hash='PPU-e618fd4c336378dec30f67d4c9441ef23475de2e', description='R3 E3 PoC AutoSave prompt kana patch', …, file_version='1.2') (<- 12)`
  - `ppu_loader: PPU executable hash: PPU-e618… (<- 12)`
  - 无 `Failed to apply`/`Skipping`/`Fatal Error`；`error_hits=[]`。
- 画面：**`artifacts/screenshots/eboot_e3_patch_window_07_030s.png`**（t=30.5 s）与 `_11_035s.png`（t=35.5 s）：
  > このゲームは**テストパッチ**に対応しています。
  > **テストパッチ**中はＨＤＤアクセスランプが
  > 点滅します。その間は電源を切らないでください　○
- 说明：本次为冷 PPU 缓存（`ppu_compile=46`，RSX context 24.7 s），AutoSave 提示 25.38 s 才出现；按键批次 27.5–35 s 中 `C` 偏早，未推进到 Load Save（该次未到 Load Save；不影响 E3 显示结论）。Load Save 画面在 §3 E1 与 §5 字体运行中均有到达。
- 无崩溃、无 fatal（`exit_code=1` 为脚本 `TerminateProcess`，`stop_reason=duration`，46.03 s）。
- 复现：`python tools\rpcs3\eboot_ui_patch.py enable --variant autosave_kana` → 运行 → `python tools\rpcs3\eboot_ui_patch.py disable`。

---

## 3. E1：SELF 重建/重加密评估与尝试（RPCS3 路线 PASS；真机零售重签阻塞）

### 3.1 工具/密钥评估

- 全盘只读检索（`<SM3E_FILES>`、workspace）：**没有** `scetool`/`unself`/`make_self`/`ps3keys`/KEK/EID/RIV/APP 密钥或零售 SELF 签名工具；`<SM3E_FILES>` 下仅 RPCS3 模拟器与游戏镜像，无 PS3 固件密钥/KLIC。
- RPCS3 源码（`rpcs3/Crypto/unself.cpp`）只有**解密**（`SCEDecrypter`/`SELFDecrypter`，`--decrypt` 输出 `EBOOT.elf`），无加密/重签路径；社区“重签”需泄漏的 PS3 SELF 密钥与签名工具，本机不具备，任务约束也不联网取密钥 → **零售 SELF 重加密/重签：阻塞**。
- 但 RPCS3 源码显式支持 **Debug/Fake SELF**：`SELFDecrypter::LoadMetadata` 在 `sce_hdr.se_flags & 0x8000` 时跳过全部 metadata/密钥，按 8 个 `segment_ext_header` 直接读取明文段；`MakeElf` 用内嵌 ELF 头/程序头/段数据/间隙/节头重建 ELF。因此可**不依赖任何 PS3 密钥**重建一个 RPCS3 可加载的 `EBOOT.BIN`（对真机无效，见 §3.4）。

### 3.2 Fake SELF 构建（`tools/rpcs3/eboot_self_poc.py build-fakeself`）

原始 `EBOOT.BIN`（8,579,992 B，SHA-256 `85771649…35d1`）结构（实测）：
- `SceHeader`：`se_flags=0x0013`、`se_hsize=0x980`、`se_esize=0x82e218`；`ext_hdr`：appinfo `0x70`、ehdr `0x90`、phdr `0xd0`、shdr `0x82e418`、seg_ext `0x290`、ver `0x390`、supp `0x3c0`(0x70)；8 个 `segment_ext_header`（0x20 B/个）：`offset=0x980+phdr.p_offset`、`size=phdr.p_filesz`；内嵌 ehdr/phdr/shdrs 与解密 ELF **逐字节相同**；ELF 两处间隙以密文存于 SELF：ELF `0x7b75e8`(0x8a18 B) ↔ SELF `0x7b7f68`；ELF `0x82b0bc`(0x29dc B) ↔ SELF `0x82ba3c`。
- 构建步骤（输入：`work/ui/eboot_elf_autosave_patched.elf`，= 解密 ELF 应用 kana 变体，SHA-256 `f082aa5d…ffd9`）：
  1. `se_flags 0x0013 → 0x8013`（DEBUG 位）；
  2. `segment_ext`：保留 PH0（`offset=0x980,size=0x7b75e8`）与 PH1（`0x7c0980,0x6b0bc`），PH2–PH7 置 `offset=0,size=0`；
  3. 把明文 ELF 段与两处间隙写入原 SELF 的 payload/gap 槽；
  4. 其余头（Sce/ext/appinfo/ehdr/phdr/shdr/version/supp）原样保留。
- 产物：`work/ui/EBOOT_fakeself_patched.BIN`（8,579,992 B，SHA-256 **`5e99c05eac9e9d1a097fd18c065aa92941b51b246e6b3b80c3f0106395208322`**）；`changed_bytes=8,542,388`，`changed_outside_allowed_slots=0`。
- **用 Python 按 RPCS3 `MakeElf` 的 debug 路径逐字节模拟重建**：`simulated_makeelf_matches_patched_elf = true`（重建 ELF 与输入 patched ELF 完全一致）。元数据：`artifacts/logs/eboot_fakeself_build.json`。

### 3.3 ISO 注入与运行（`work/test_iso/sm3e_eboot_poc.iso`）

- ISO 内 `EBOOT.BIN` 起始偏移 **`0x17FC4800`**（扫描 SELF 头确认；`0x17FC4800+0x82EB98=0x187F3398`，后接 BNS `0x187F3800`）。原位覆盖 8,579,992 B，不改变 ISO 大小/UDF 元数据。
- 副本：`work/test_iso/sm3e_eboot_poc.iso`（7,892,107,264 B，SHA-256 `15b475ff8155c819d64e19ba4d39c7680064d1b2b931e394b7defd82f718a84c`）；与原始 ISO 全量流式 diff = **8,542,388 字节，全部落在 EBOOT.BIN 区域**（`0x17FC4800..0x187F3398`，长 0x82EB98）；区域 SHA-256 = fake SELF SHA-256（`region_matches_image=true`）；原 ISO 未改。元数据：`artifacts/logs/eboot_e1_fakeself_inject.json`、`eboot_e1_iso_verify.json`（全量 diff 33.9 s）。
- 运行时**无任何 RPCS3 补丁**（`patches/` 为空、`config/patch_config.yml` 不存在；日志无 `PAT:` 行）。
- 冷启动（`eboot_e1_fakeself_window`）：PPU 哈希变化触发 59 模块重编译（21 s），AutoSave ~30 s；按键批次含 `backspace`(PS) 弹出 RPCS3 PS 菜单，故仅作冷启动记录（`_05_030s.png` 为 PS 菜单，不作显示证据）。
- **热启动（`eboot_e1_fakeself_window2`，主证据）**：`ppu_compile=0`，42.91 s，无崩溃/fatal：
  - 0.112 s BootGame → 0.123 s Title/Serial → 0.208 s `Elf path: /dev_bdvd/PS3_GAME/USRDIR/EBOOT.BIN` → **PPU 哈希 `PPU-64fff0255def369666e178946ce57b92e5650d26`（= patched ELF 的哈希，证明加载的是重建后的 EBOOT.BIN）** → 4.99 s trophy 对话框 → 7.29 s Ktsl 线程；
  - 截图 `eboot_e1_fakeself_window2_04_013s.png`（t=13.43 s）：**`このゲームはテストパッチに対応しています。` / `テストパッチ中はＨＤＤアクセスランプが` / `点滅します。その間は電源を切らないでください`**；
  - 按键 `c`（○）t=20.24 s → 19.89 s `cellSaveDataListAutoLoad` → 19.91 s `show_save_data_list: Showing native UI dialog` → 截图 `_08_021s.png`（t=22.00 s）**Load Save**，读取旧存档 `セーブデータ01`（与基线一致）；
  - `error_hits=[]`，`log_errors=418`（与基线同量级噪声）。
- 日志：`artifacts/logs/eboot_e1_fakeself_window2_RPCS3.log`（27,436 行）；元数据 `_metadata.json`。

### 3.4 E1 边界与可交付性

- **PASS 范围**：RPCS3 `v0.0.44-20769` 可加载 Debug/Fake SELF 形式的 `EBOOT.BIN`，并完整运行到 AutoSave/Load Save；修改后的文本可见；无需任何 PS3 密钥。
- **不适用于真机**：`se_flags=0x8013`（DEBUG 位）不是零售 SELF；真机 appldr 会拒绝/行为未知。**零售 SELF 重加密/重签仍阻塞**（无密钥/无工具）。因此若交付目标是“真机可用的 EBOOT.BIN”，E1 只能记为**阻塞**；若交付目标是 RPCS3/模拟器可运行版本（本项目基线即 RPCS3），该 fake SELF 是**可直接替换 EBOOT.BIN 的静态交付**，无需每次跑补丁。
- 生成脚本可复用：`tools/rpcs3/eboot_self_poc.py`（`build-fakeself` / `build-e2` / `inject` / `verify-iso`）；对任意等长/变长（不改变 ELF 大小或同步更新）修改后的 `EBOOT.elf` 均可重新打包；若变长导致 `EBOOT.BIN` 大小变化，需要重建 ISO/UDF（本 PoC 为等长短改，未涉及）。
- 风险：fake SELF 的 `EBOOT.BIN` 与原始 BIN 差异 8.54 M 字节（几乎整个 BIN 被明文替换）；若未来 RPCS3 收紧 debug SELF 校验，需回到 E3 补丁或真机重签路线。

---

## 4. E2：解密 ELF 直接替换 `EBOOT.BIN`（FAIL）

- 镜像：`work/ui/EBOOT_elf_padded.BIN`（8,579,992 B = patched ELF 8,577,560 + 2,432 B 零填充；SHA-256 `6c298afe4f9c1b21ca59bdbd4faf784c7c4cae4ad89e5d66f63d51eb5d0b077f`），原位写入 ISO `0x17FC4800`（`artifacts/logs/eboot_e2_elf_inject.json`，区域哈希一致），未重建 UDF。
- 运行：`--mode headless --duration 30`，`tag=eboot_e2_elf_headless`（`--exe rpcs3_sandbox_workaround.exe`）。
- 结果：**4.01 s 后 `exit_code=3221226505`（`0xC0000409`）**；日志只到 0.084 s（VFS 挂载后即中断），无 Title/Serial/PPU/RSX；`milestones` 仅 `bootgame_call`。
- 标准错误（`artifacts/logs/eboot_e2_elf_headless_stderr.txt`）：
  ```
  RPCS3: Booting '<SM3E_ROOT>/work/test_iso/sm3e_eboot_poc.iso' failed!
  Reason: Missing decryption key for the disc
  Emulation is stopped
  ```
- 原因（源码 `rpcs3/Loader/ISO.cpp`）：RPCS3 用 `read_magic_blocks` 读取 ISO 内 `PS3_GAME/LICDIR/LIC.DAT`（`PS3LICDA`）与 `PS3_GAME/USRDIR/EBOOT.BIN`（`SCE`）首块判断 ISO 是否加密；把 EBOOT.BIN 换成 ELF（`7fELF`）后 `is_any_block_encrypted=true`，被误判为“加密 ISO”，进而查找 redump 密钥失败 → 报 `Missing decryption key for the disc` 并异常退出（0xC0000409）。即使绕过 ISO 检测，之前旧项目“ELF 直替失败”也说明该路线不可取。
- 结论：**E2 FAIL**，与旧项目经验一致。E1-fakeSELF 之所以成功，正是因为它保留了 `SCE\0` 头（SELF 容器），绕过了 ISO 的加密判定。
- 证据：`artifacts/logs/eboot_e2_elf_headless_RPCS3.log`（79 行）、`_stderr.txt`、`_metadata.json`；E2 注入后已把 ISO 副本恢复为 E1 fake SELF 状态（`eboot_e1_fakeself_restore.json`，最终 `eboot_e1_iso_verify.json` 为恢复后的校验）。

---

## 5. 附加：R2 P0-3 载体字体实机验证（PASS）

### 5.1 entry 12 回写

- `work/font/poc/entry12_poc.bin`（4,259,948 B = BNS entry 12 全量；SHA-256 `6203f949…4d0c`）与原 entry 12 仅差 **5,814 字节**，全部在 entry 内 `0x300000–0x400000`（page3）范围；pages 0/1/2/4 逐字节不变。
- BNS entry 12：`offset=0x217800`、`size=0x41006c`（TOC 第 13 项，0x800 对齐）；ISO 中 BNS 起点 `0x187F3800` → **ISO 偏移 `0x18A0B000`**，原位覆盖（不改 BNS/ISO 大小与 TOC）。
- 新 ISO 副本：`work/test_iso/sm3e_font_poc.iso`（7,892,107,264 B；SHA-256 `09c4c80dddc6540052aba019b09402bad9a4d4dd12d8eb1042dcdd8833aad4e7`）；与原始 ISO 全量 diff = **5,814 字节，全部在 entry12 区域**；区域 SHA-256 = PoC 文件（`copy_entry12_equals_poc=true`）；`pass=true`。元数据：`artifacts/logs/font_iso_poc.json`；工具：`tools/rpcs3/font_iso_poc.py`（`prepare`/`verify`）。
- 说明：本副本基于**原始 ISO**重建（未沿用 `sm3e_bns_eqlen.iso` 的 1 字节 BNS 改动，保持单一目的、diff 可审计）；`sm3e_bns_eqlen.iso` 未被修改。

### 5.2 E3 carrier 补丁与显示

- 变体 B（`--variant autosave_carrier`）：`このゲームは`（6 字/12 B）→ `你们好吗？　`（6 字/12 B）：
  - 你 = 髻 `0xE99F`（字体表 slot 3719，PoC 重绘）
  - 们 = 鵄 `0xE9F5`（slot 3721，PoC 重绘）
  - 好 = 原字 `0x8D44`（slot 1231，未改动）
  - 吗 = 麒 `0xEA69`（slot 3724，PoC 重绘）
  - ？= 原字 `0x8148`（slot 8）；　= 全角空格 `0x8140`（slot 0）
  - 写入码 `E99F E9F5 8D44 EA69 8148 8140`；6 个 `be16`，VA `0x6597a0..0x6597aa`；两处 `オートセーブ` 保持原样（第二句仍为 `オートセーブ中は…`）。
  - 补丁文件：`work/ui/patches/eboot_e3_autosave_carrier.BLJM60990_patch.yml` + `.patch_config.yml`。
- 运行（`work/test_iso/sm3e_font_poc.iso`，E3 carrier 补丁启用；`tag=eboot_font_carrier_window`）：
  - 58.26 s；`ppu_compile=0`；`error_hits=[]`；无崩溃；
  - 0.27 s Title/Serial；5.26 s RSX；5.86 s trophy；8.16 s Ktsl；
  - **截图 `artifacts/screenshots/eboot_font_carrier_window_04_013s.png`（t=13.11 s）与 `_05_015s.png`（t=15.35 s）**：
    > **你们好吗？**　オートセーブに対応しています。
    > オートセーブ中はＨＤＤアクセスランプが
    > 点滅します。その間は電源を切らないでください　○
  - 你/们/吗 三个重绘载体字与 好/？ 两个原字均正常显示、字号/基线/间距与同行其他字一致，**无花屏、无串格、无缺字**；其余文本（含未重绘的 128 个原字）不受影响（page3 其余 5,814 B 修改仅落在 12 个槽位）。
  - 按键批次（19 s 调度、实际约 20 s 起）→ `cellSaveDataListAutoLoad`/`show_save_data_list` → **Load Save 截图 `_08_027s.png`（t=27.90 s）**，旧存档正常显示（`セーブデータ01` 等来自 SFO，见 §0 澄清）。
  - 日志：`artifacts/logs/eboot_font_carrier_window_RPCS3.log`；元数据 `_metadata.json`。
- 限制：本次只验证 12 个载体字中的 3 个（你/们/吗）+ 2 个原字（好/？）；其余 9 个载体字（很/吧/啊/呢/哪/她/它/这/说）未在画面逐字验证，但同槽位同图集机制、同一 page3、同一字体表，风险低；标点/全角空格/数字/换行/`[ss]` 富文本在本次画面中均正常。`プレイ時間` 等 Load Save 标签来自 SFO，无法用 EBOOT 补丁改（见 §0）。

---

## 6. 可交付性评估与建议

| 路线 | 本机结果 | 适用 | 交付形态 |
|---|---|---|---|
| **E3 RPCS3 patch.yml** | PASS | RPCS3 玩家；可逐条/批量替换 UI 串；不改 ISO/EBOOT | `patches/BLJM60990_patch.yml` + `config/patch_config.yml`（需随包分发；仅覆盖补丁列出的串；每条 `be16` 写 cp932；长文本需等长或改写空白；不适用于真机） |
| **E1-fakeSELF** | PASS（RPCS3） | RPCS3/模拟器可运行版本；静态替换 `EBOOT.BIN`，任意等长/重排 UI 文本都可直接写入 ELF，无需运行时补丁 | `EBOOT.BIN`（SHA-256 `5e99c05e…8322`）+ 修改后的 ISO 副本（`sm3e_eboot_poc.iso`）或完整解包目录；**真机不可用**（debug SELF） |
| **E1-retail（真机 SELF 重签）** | **阻塞** | 真机/Retail 交付所需 | 需 PS3 SELF 密钥（KEK/EID/RIV/APP key 或对应 KLIC）+ scetool/make_self 类工具；本机均无，不联网取密钥；若后续提供密钥/工具，可复用本报告 §3.2 的布局把 patched ELF 重打包为零售 SELF |
| **E2 ELF 直替** | FAIL | — | 不可用（RPCS3 将非 SCE EBOOT.BIN 的 ISO 判为加密盘，报缺密钥并 0xC0000409） |
| **E4 UI 暂留日文** | 退路 | 仅在“必须真机零售 SELF 且无密钥”时 | 交付 BNS 汉化 + 字体（不含 EBOOT UI）；UI 保留日文；若交付目标为 RPCS3，则无需 E4，可用 E1-fakeSELF 或 E3 |

建议：
1. **后续正式交付**（若目标 RPCS3）：采用 **E1-fakeSELF** 静态替换 `EBOOT.BIN`（或 E3 补丁按需覆盖），把 `eboot_ui_inventory.jsonl` 中 5,914 条待译串（其中非姓名 2,505 条）交 MT/LLM；注意保持各串长度/占位符/富文本 token；变长改写需重排 ELF .rodata 或改为等长/压缩方案（本 PoC 仅验证等长改写）。
2. 若 root 需要 **等长以外的中文文本**（多数中文译文字符数不等于日文）：E1 fake SELF 不能直接容纳变长字符串（会移动 .rodata 后续内容）；可选：① 在 EBOOT .rodata 末尾/空隙追加新字符串并改指针表（工作量大）；② 保持等长/近似长度（受限）；③ 继续用 E3 patch 做实验性覆盖；④ 对真机则必须解决 SELF 重签。该问题不在本任务范围，需 root 决策。
3. `eboot_ui_candidates.jsonl` 保持粗扫原样（MT 流水线在用）；若切换正式版，用 `eboot_ui_candidates_formal.jsonl`（字段兼容）。`eboot_ui_inventory.jsonl` 为最终版（7974 行；较 lead 早先看到的 7,975 少 1 行，是最终清理二进制区 `C園`×2 并合并边界后的结果；translatable 5,914 / 62,868）。
4. 真机路线：向用户/上游确认是否具备 PS3 重签工具与密钥；否则 UI 只能暂留日文（E4）或限定 RPCS3。

---

## 7. 复现命令

```powershell
cd <SM3E_ROOT>
$py = '<HOME>'
$exe = 'work\rpcs3\rpcs3-v0.0.44-20769\rpcs3_sandbox_workaround.exe'

# 1) 正式 inventory + 差异报告（只读 EBOOT；写 work/ui）
& $py tools\ui\eboot_ui_inventory.py

# 2) E3 运行时补丁（kana 变体）
& $py tools\rpcs3\eboot_ui_patch.py enable --variant autosave_kana
& $py tools\rpcs3\run_rpcs3_test.py "<SM3E_FILES>/<path> Musou 3 - Empires (Japan Asia)\Sengoku Musou 3 - Empires (Japan, Asia).iso" `
  --mode window --duration 42 --screenshot-start 7 --screenshot-interval 2 `
  --key-schedule "17:c" --key-interval 0.35 --key-mode both --exe $exe --tag eboot_e3_patch_window
& $py tools\rpcs3\eboot_ui_patch.py log artifacts\logs\eboot_e3_patch_window_RPCS3.log
& $py tools\rpcs3\eboot_ui_patch.py disable

# 3) E1 fake SELF（等长改动样例先由 eboot_ui_patch.py check --dump-patched 生成 patched ELF）
& $py tools\rpcs3\eboot_ui_patch.py check --variant autosave_kana --dump-patched work\ui\eboot_elf_autosave_patched.elf
& $py tools\rpcs3\eboot_self_poc.py build-fakeself          # -> work/ui/EBOOT_fakeself_patched.BIN（模拟 RPCS3 MakeElf 校验）
& $py tools\rpcs3\eboot_self_poc.py inject work\ui\EBOOT_fakeself_patched.BIN --tag eboot_e1_fakeself_inject
& $py tools\rpcs3\run_rpcs3_test.py work\test_iso\sm3e_eboot_poc.iso --mode window --duration 40 --screenshot-start 7 --screenshot-interval 2 `
  --key-schedule "18:c" --key-interval 0.35 --key-mode both --exe $exe --tag eboot_e1_fakeself_window2
& $py tools\rpcs3\eboot_self_poc.py verify-iso --image work\ui\EBOOT_fakeself_patched.BIN --tag eboot_e1_iso_verify

# 4) E2 对照（在副本上换入 ELF 镜像；测完恢复 fake SELF）
& $py tools\rpcs3\eboot_self_poc.py build-e2
& $py tools\rpcs3\eboot_self_poc.py inject work\ui\EBOOT_elf_padded.BIN --tag eboot_e2_elf_inject
& $py tools\rpcs3\run_rpcs3_test.py work\test_iso\sm3e_eboot_poc.iso --mode headless --duration 30 --exe $exe --tag eboot_e2_elf_headless
& $py tools\rpcs3\eboot_self_poc.py inject work\ui\EBOOT_fakeself_patched.BIN --tag eboot_e1_fakeself_restore

# 5) 载体字体（entry12 回写 + E3 carrier 补丁）
& $py tools\rpcs3\font_iso_poc.py prepare --tag font_iso_poc
& $py tools\rpcs3\eboot_ui_patch.py enable --variant autosave_carrier
& $py tools\rpcs3\run_rpcs3_test.py work\test_iso\sm3e_font_poc.iso --mode window --duration 54 --screenshot-start 7 --screenshot-interval 2 `
  --key-schedule "19:space,z,x,c,v,a,s,d,w,return,backspace;32:space,z,x,c,v,a,s,d,w,return,backspace" `
  --key-interval 0.35 --key-mode both --exe $exe --tag eboot_font_carrier_window
& $py tools\rpcs3\eboot_ui_patch.py disable
```

> 运行前确认无 `rpcs3*` 进程；不要并发两个 RPCS3；本任务全部使用 `rpcs3_sandbox_workaround.exe`（官方 exe 未改）；原始 ISO、`<SM3E_FILES>`、`work/extracted`、`work/test_iso/sm3e_bns_eqlen.iso` 均未修改。

---

## 8. 产出清单

### 8.1 正式 inventory（`work/ui/`）
- `eboot_ui_inventory.jsonl` — **最终版**（7,974 行；字段：id/offset/va/bytes/chars/text/class/subclass/translatable/likely_internal/region/ref_count/in_tables/table_positions/ref_data_offsets/align8/pad_nuls/boundary/newline/newline_count/has_pct/pct_tokens/has_ss/has_se/has_sa/brackets/has_pua/pua_codes/kana_only/has_kanji/has_ascii/has_fw_ascii/has_hw_kana/dup_group/dup_count/dup_index/notes）
- `eboot_ui_summary.json` — 全量统计（class/token/region/table/other/junk/translatable/coarse_diff）
- `eboot_ui_coarse_diff.json` — 逐条对账（matched/interior/false_positives/duplicate_occurrences/missed/coarse_only）
- `eboot_ui_diff_samples.md` — 人读版差异样例
- `eboot_ui_pool_other.jsonl` — 非 UI 池（name_kanji 3,236、字符表、数字表、ASCII 资源/引擎串）
- `eboot_ui_candidates_coarse.jsonl` — 粗扫原样备份；`eboot_ui_candidates.jsonl` 原地未改
- `eboot_ui_candidates_formal.jsonl` — 正式版兼容视图（offset/text/chars/kana_only/class/translatable/id）
- `eboot_elf_autosave_patched.elf` — 等长改 ELF（`オートセーブ`→`テストパッチ`×2；SHA-256 `f082aa5d…ffd9`）
- `EBOOT_fakeself_patched.BIN` — E1 fake SELF（SHA-256 `5e99c05e…8322`）
- `EBOOT_elf_padded.BIN` — E2 对照镜像（SHA-256 `6c298afe…077f`）
- `patches/eboot_e3_autosave_kana.*`、`patches/eboot_e3_autosave_carrier.*` — E3 补丁文件（yml + patch_config）
- `_probe.py` — 统计探针（非交付，可删）

### 8.2 脚本
- `tools/ui/eboot_ui_inventory.py` — 正式解析 + 差异 + 输出
- `tools/rpcs3/eboot_ui_patch.py` — E3 patch.yml/patch_config 生成/启停/日志解析（kana/carrier 变体）
- `tools/rpcs3/eboot_self_poc.py` — E1 fake SELF 构建/模拟校验、E2 镜像、ISO 注入与全量 diff 校验
- `tools/rpcs3/font_iso_poc.py` — entry12 PoC 回写 ISO + 校验

### 8.3 ISO 副本（均保留；原始 ISO 未改）
- `work/test_iso/sm3e_eboot_poc.iso` — E1 fake SELF 版（最终状态；SHA-256 `15b475ff…a84c`；与原始 ISO 差异 8,542,388 B 全在 EBOOT.BIN 区）
- `work/test_iso/sm3e_font_poc.iso` — entry12 PoC 版（SHA-256 `09c4c80d…a4e7`；与原始 ISO 差异 5,814 B 全在 BNS entry12 区）
- `work/test_iso/sm3e_bns_eqlen.iso` — R2 遗留，未动
- `work/extracted/PS3_GAME/USRDIR/EBOOT.BIN`、`EBOOT.elf`、`LINKDATA_PS3.BNS` — 未修改（BIN SHA-256 `85771649…35d1`、ELF `20df4af4…a637`、BNS `ea525566…4730`）

### 8.4 日志/元数据（`artifacts/logs/`）
- inventory：`eboot_ui_*` 由脚本直接写 `work/ui/`
- E3：`eboot_e3_patch_window_RPCS3.log`、`_metadata.json`、`_stdout.txt`、`_stderr.txt`、`_runner.txt`
- E1：`eboot_fakeself_build.json`、`eboot_e1_fakeself_inject.json`、`eboot_e1_fakeself_restore.json`、`eboot_e1_fakeself_window_metadata.json` + `_RPCS3.log`（冷启动）、`eboot_e1_fakeself_window2_metadata.json` + `_RPCS3.log`（主证据）、`eboot_e1_iso_verify.json`
- E2：`eboot_e2_elf_image.json`、`eboot_e2_elf_inject.json`、`eboot_e2_elf_headless_metadata.json` + `_RPCS3.log` + `_stderr.txt`
- 字体：`font_iso_poc.json`、`eboot_font_carrier_window_metadata.json` + `_RPCS3.log`

### 8.5 截图（`artifacts/screenshots/`，最佳）
- **E3（kana）**：`eboot_e3_patch_window_07_030s.png`（`テストパッチ` AutoSave）、`_11_035s.png`
- **E1（fake SELF，无运行时补丁）**：`eboot_e1_fakeself_window2_04_013s.png`（`テストパッチ` AutoSave）、`_08_021s.png`（Load Save）
- **载体字体**：`eboot_font_carrier_window_04_013s.png` / `_05_015s.png`（`你们好吗？　オートセーブ…`）、`_08_027s.png`（Load Save）
- 基线对照：`bns_eqlen_window_20261215_04_024s.png`（R2 Load Save）

---

## 9. 限制与未决

1. **E1 仅 RPCS3 有效**：fake/debug SELF 依赖 RPCS3 的 debug SELF 分支；真机零售 SELF 重签因无 PS3 密钥/工具阻塞。若用户要求真机可运行，需另提供密钥与 scetool/make_self，或退回 E4（UI 暂留日文）/仅 BNS。
2. **变长文本未解决**：本 PoC 仅验证等长改写；EBOOT UI 汉化若译文变长，需重排 .rodata/指针表或压缩方案；E3 patch 也只适合等长或可利用空白的改写。
3. **分类为启发式**：`class`/`subclass` 基于区域+规则；`likely_internal`、`region`、`in_tables` 供复核。`tutorial` 区含 159 条疑似内部消息键/标题（如 `移築終わりメッセージ１`），`event` 含 31 条对话键（`名乗り１` 等），`debug` 含 223 条 `イベント進行メッセージN` 占位；均已标注，root 可决定是否排除。
4. **Load Save 屏文案来自旧存档 SFO**：`セーブデータ01`、`戦史演武 : 00`、`争覇演武 : 00`、`プレイ時間 : 0:00:06` 改 EBOOT 不会变；若需该屏中文，需同时修改/重建存档 SFO（或新建存档用 EBOOT 模板）。本次未改任何存档 SFO。
5. **载体字体只验证 3/12 载体字**（你/们/吗）+ 好/？；其余 9 字同机制未逐一目视；page3 以外页面、不同字号/颜色/阴影路径未全面验证；`プレイ時間` 等 SFO 文本不在游戏字库渲染路径内。
6. **分类覆盖范围**：单字汉字表（3,237 槽）未逐条人工核对（仅校验 8B 步长/单字）；`place_names` 含 52 条 `地名N` 占位（归 debug）；`reading` 中 `facility_reading`/`item_reading` 由位置/纯假名判定。
7. **运行次数**：E3 1 次（冷启动，未到 Load Save）；E1 2 次（冷启动被 PS 菜单干扰 + 热启动成功到 Load Save）；E2 1 次（headless 失败）；字体 1 次（到 Load Save）；未做长时稳定性/战斗/存档写入测试。
8. **版本/环境**：全部使用 `rpcs3_sandbox_workaround.exe`（低完整性沙箱）；官方 `rpcs3.exe` 未改；正常桌面环境应使用官方 exe。测试用 ISO 副本共占用约 15.8 GB（`work/test_iso/`），可按需删除重建。
9. **`work/ui/_probe.py`** 为临时统计脚本，非交付；`eboot_ui_candidates.jsonl` 保持粗扫原样以免影响正在运行的 MT 流水线。
