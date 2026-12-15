# 工程备忘（MEMO）

> R6 调试经验、测试方法、踩坑与禁区。

## 1. 路径与环境

- 本仓库为文本/工具/文档快照；复现时设 `SM3E_ROOT` 为仓库根，自备正版游戏解包到：
  - `work/extracted/PS3_GAME/USRDIR/EBOOT.elf`（解密原版 ELF；或 `SM3E_ORIG_ELF`）；
  - `work/extracted/PS3_GAME/USRDIR/LINKDATA_PS3.BNS`；
  - `SM3E_ORIG_ISO` 指向自备原版 ISO。
- 个人路径已脱敏为 `<SM3E_ROOT>`/`<SM3E_FILES>`/`<HOME>`/`<SAVE_BACKUP>`；核心脚本读取环境变量；**不要**把真实路径/密钥写回。
- `work/r6` 脚本默认 `ROOT = os.environ.get("SM3E_ROOT", os.getcwd())`；在仓库根运行。
- RPCS3 测试：`tools/rpcs3/run_rpcs3_test.py`（默认 `work/rpcs3/rpcs3-v0.0.44-20769`，不随仓库分发；`--exe` 可指定）。

## 2. R6 的教训（最重要）

1. **“初始在城门/桥前”不等于正常**：变体 R 初始正常，但 W 后人物出画面、镜头不跟随。必须验证“移动 + 镜头跟随 + 人物在画面内 + 比例正常”。
2. **“能移动”必须有基线对照**：初始 → 空等 20 秒（应静止）→ W 3 秒 → D 3 秒，并留存每阶段截图；否则会把过场/提前按键当成生效/失效。
3. **不要只看单页/单点**：0.5 故障是布局重排 + 多页引用/文本综合结果；C 只修左摇杆，F 只修初始镜头，O 只修左摇杆，均不完整。
4. **原版布局是金标准**：保留原版 EBOOT 布局、全部指针、file-form/VA 引用，只原位改字符串 → 战斗/镜头恢复原版行为。**改字符串可以；改布局/引用要极其谨慎。**
5. **R5 的 397 处 file-form 更新是危险操作**：许多槽位位于混合表/数值字段（如 `0x7e0420` 邻居是浮点/混合结构）；不要假设“4 字节 = 字符串指针”全部为真。
6. **编码宽度陷阱**：R5 把 ASCII 空格/连字符/数字/字母映射为全角（每字符 2B），`电光石火 - 桶狭间 - ` 从 20B 膨胀到 26B；0.5-fix 的 349 条改用 `enc_fit` 保留 ASCII 1B（24 条标题原宽可入槽）。
7. **自动压缩不可盲信**：初版截尾产生“乱世的道”“东北之”“防战”等坏译文；最终 349 条 = 325 人工 + 24 标题原宽，自动仅作候选/校验。
8. **短词不要扩写**：`敵→敌`、`森→森`、`%d分`、`特殊技１→特技１`；单字/短标签优先短译。
9. **校验全做**：PUA 顺序、`[se]/[ss]/[sa]/[/]`、`%s/%d`、`＠voice`、`\n`、cp932 可编码、`new_len ≤ old_len`、区间不重叠、原字节匹配（`orig_mismatch=0`）。
10. **fake SELF 非故障源**：旧 UI（同 fake SELF）正常；故障随 ELF 数据变化出现；E1 仅 RPCS3，真机重签无密钥/工具。
11. **RPCS3 偶发**：U1 冷启动 AutoSave 提示按键完全无响应（任何键；FPS≈60），重启后 U2 正常。遇到先重启；反复出现再收集日志。
12. **不覆盖关键产物**：T、0.5、旧 UI 保留；U 用独立名 `variantU.*`、`0.5-fix`；交付记录哈希与 ISO diff。
13. **截图/日志含游戏画面**：留在原工作区，**不要提交公开仓库**。

## 3. 战斗回归测试协议

1. 恢复存档副本（先备份唯一存档；`work/r6/save_PLAY1_backup` 或自备）。
2. 启动：`run_rpcs3_test.py <folder|iso> --mode window --duration 480 --screenshot-start 8 --screenshot-interval 2 --key-schedule "16:c;22:c;28:c;33:c" --key-mode both ...`
3. 启动阶段：AutoSave 提示（○ 关闭）→ Load Save（选存档/确认）→ 读档提示 → 开场电影（Return 跳过）→ 标题 → 再開/政略/合戦準備 → 战斗。
4. 教程/提示按 ○；进入战斗后：
   - 初始：城门/桥前、比例正常；
   - **空等 20s**：完全静止；
   - **W 3s**：上桥/前进，镜头跟随、人在画面内；
   - **D 3s**：转向，镜头跟随；
   - START 暂停开/关（不卡死）；
   - 可选：多次进战斗、右摇杆、攻击键。
5. 判定：不要只说“能动/不能动”；对照基线/操作截图与镜头/人物状态；folder 通过后再测 ISO。

## 4. 定位顺序

- 战斗异常：先分 BNS / EBOOT / fake SELF / 输入存档：原版 EBOOT + BNS v2 正常 → 排除 BNS；旧 UI BIN 正常 → 排除 fake SELF/输入/存档；再查 EBOOT 数据/布局（R6 A–U）。
- UI 文本：是否在 `ui_new_strings`（5,914）→ 字节预算/token/PUA → 字体映射 → BNS v2 字库。
- 掉字：BNS entry12 v2 / 字体码表（`誾` 特例 FBA7）。
- 日文残留：对照 STATUS 的遗留清单。

## 5. 关键常量/偏移

- BNS ISO 偏移 `0x187F3800`，大小 `2,611,531,776`；EBOOT ISO 偏移 `0x17FC4800`，大小 `8,579,992`。
- EBOOT main 串池 ELF 偏移约 `0x5FA430` 起；`ui_new_strings.offset` 为 ELF 文件偏移（fake SELF 头 +0x980）。
- EBOOT 字体码表 `0x7F7770`（3,734 个 BE u16 cp932 码）；BNS entry 12；entry12_v2 4,259,948B。
- fake SELF：`tools/r5/eboot_ui_apply.py fakeself`（`se_flags |= 0x8000`）。
- 0.5-fix：不改布局；`work/r6/build_u.py` + `fakeself`。

## 6. 发版检查清单

- [ ] 哈希（原版/新 EBOOT/BNS/ISO/ELF；`build_*.json`）
- [ ] 349 条校验（`unfit_unresolved=0`；tokens/PUA/字节；无重叠；原字节匹配）
- [ ] 文件夹实机：战斗协议 + 暂停 + 中文显示
- [ ] ISO：区域哈希=EBOOT；全量 diff 仅 EBOOT 区；最好 GUI 复跑
- [ ] 保留旧版/T/0.5/旧 UI/0.4；不覆盖
- [ ] 文档/README/CHANGELOG/STATUS、隐私扫描
- [ ] 截图/日志留工作区（不提交）

## 7. 不要做的事

- 不要以 0.5 EBOOT 为基础继续改引用/重新引入 file-form 更新。
- 不要覆盖 T/0.5/证据。
- 不要提交游戏文件/截图/存档/日志/密钥。
- 不要未测试就宣称修好；至少初始+基线+W/D+暂停，并确认镜头跟随。
