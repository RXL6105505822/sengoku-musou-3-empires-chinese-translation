# FAQ / 常见问题

## Q1. 为什么仓库没有 ROM/ISO/可玩构建/截图？
版权与大文件考虑：ROM/ISO/BNS/EBOOT/ELF/字体图集/纹理/截图/存档不随仓库分发；本仓库仅文本/工具/文档。构建需自备正版游戏副本（[BUILD.md](BUILD.md)）。原工作区保留 0.5-fix 构建/ISO/证据，不进入 Git。

## Q2. 0.5 战斗左摇杆失效/镜头乱，0.5-fix 怎么修的？
0.5 的 EBOOT UI 使用“新布局 + 397 处 file-form 引用更新”，破坏战斗初始化状态；0.5-fix 改为**原版布局/引用完全不动、只原位替换译文**，战斗恢复原版行为。详见 [R6_ROOT_CAUSE.md](R6_ROOT_CAUSE.md)、[reports/0.5-fix_report.md](reports/0.5-fix_report.md)。

## Q3. 为什么 0.5-fix 还有日文？
1. 非翻译清单 2,060 条：读音（person 1,572 等）、调试/占位；常规 UI 基本不显示。
2. 固定/贴图类：暂停“情報画面”及 `武将/拠点/内政効果/撃破報酬/各種情報/中断/勝敗条件/制限時間`、`はい/いいえ`、`再開/戦史演武/争覇演武/武将編集/宝物庫/合戦準備/模擬戦/戦闘開始`、ruby 旁白、说话人名牌（`ねね/さや`）、`Load Save`/旧存档界面。
3. 同形专名 75 条含假名（`出陣・参`、`備前近景・陰` 等）。
4. 0.5/T 原本的 349 条“超长保留日文”已在 0.5-fix 全部压缩入槽。

## Q4. 349 条压缩译文准吗？
为入槽做了压缩（325 人工 + 24 标题原宽），语义可能较 0.5 原译略简；欢迎按 CONTRIBUTING 提交修正（保持 token/PUA/字节预算），改 `work/r6/overrides.py` 后重跑 `build_u.py`。

## Q5. 为什么 EBOOT 是 fake SELF，真机不能用？
修改后的 ELF 需重签 SELF；当前无 PS3 零售密钥/工具，只能使用 RPCS3 支持的 Debug/Fake SELF（`se_flags |= 0x8000`）；因此仅 RPCS3。E3（RPCS3 补丁）只适合极小补丁，全量 UI 不适用。

## Q6. 存档兼容吗？
0.5-fix 的 BNS/存档结构与 0.4/0.5 相同；可读旧存档（测试使用旧存档副本）。**先备份存档**；旧存档 Load Save 界面来自 PARAM.SFO/overlay，仍日文/英文属正常。出现存档问题请立即停止并保留备份。

## Q7. 键盘右摇杆为什么没测出？
R6 测试用键盘 `Delete/End/PageDown/Home` 未测出镜头旋转；0.5 中手柄右摇杆正常。请以手柄实测，问题请反馈。

## Q8. AutoSave 提示按键无响应怎么办？
R6 首次冷启动曾遇 1 次（FPS≈60 但任何键无效），重启 RPCS3 后正常；未复现/未定位。建议等 5–10 秒再按；仍无响应则重启；反复出现请保留日志/输入设置反馈。

## Q9. ISO 单独测过吗？
folder（variantU）已实机验证；ISO 做了区域哈希与全量 diff（差异仅 EBOOT 区），未从 ISO 单独 GUI 复跑；建议以 folder 或 ISO 人工复测。

## Q10. 可以商用/转载吗？
不可以商用。工具 MIT；译文/数据 CC BY-NC-SA 4.0；游戏原作权利不归本项目。转载/再分发保留署名、非商业、相同方式共享与版权声明；详见 [COPYRIGHT_AND_PRIVACY.md](../COPYRIGHT_AND_PRIVACY.md)。

## Q11. 发现密钥/个人路径/侵权内容？
通过 GitHub Issues 联系维护者；密钥请先在服务商处吊销/轮换。见 COPYRIGHT_AND_PRIVACY.md。

## Q12. 如何贡献/反馈？
见 [CONTRIBUTING.md](../CONTRIBUTING.md)：附 `id`、原文、现译、建议译、界面描述（不要上传游戏截图）；先查 [STATUS.md](STATUS.md) 与 [MEMO.md](MEMO.md)。
