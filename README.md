# 戦国無双３ Empires 简体中文汉化（文本 / 工具 / 文档）

> PS3《戦国無双３ Empires》（BLJM60990）非官方粉丝汉化项目：**BNS 文本 + EBOOT UI 文本** 的翻译数据、构建/校验工具与工程文档。
>
> **本仓库不包含游戏本体、ROM、ISO、BNS、EBOOT、ELF、字体图集、截图或存档**。构建可玩版本需自备正版游戏副本，见 [docs/BUILD.md](docs/BUILD.md)。
>
> **非官方项目**：与 Koei Tecmo / ω-Force / Sony 无关联，未获授权或认可。游戏原作版权归其权利人；本项目仅用于学习、研究与个人非商业用途。若权利人要求，将立即移除相关内容（见 [COPYRIGHT_AND_PRIVACY.md](COPYRIGHT_AND_PRIVACY.md)）。

## 当前状态（2026-12-15）

| 项 | 状态 |
|---|---|
| 版本 | **0.5-fix**（R6 修复版，替代 0.5） |
| BNS 文本 | 11,863 条译文回写；625+26 载体字图集 + 12 alias |
| EBOOT UI | 5,914 条可译文本全部处理（原版布局原位回写；**0 条超长遗留**） |
| 战斗问题 | **已修复** 0.5 的左摇杆失效、镜头初始/跟随异常、人物比例异常 |
| 运行环境 | RPCS3 v0.0.44-20769（fake/debug SELF，**仅 RPCS3**；真机不可用） |
| 已知遗留 | 固定标签/贴图/ruby/读音/调试文本仍日文；349 条压缩译文略简；一次冷启动 AutoSave 无响应（重启后正常，未复现）；右摇杆待手柄复测 |
| 可玩构建/证据 | 不在本仓库；原工作区保留 `0.5-fix_SM3E_CN`、`sm3e_full_0.5-fix.iso`、截图/日志 |

关键哈希（完整见 [docs/STATUS.md](docs/STATUS.md)）：

| 文件 | SHA-256 |
|---|---|
| 原版 EBOOT.BIN | `85771649ad8bfb0119198adc9fc127c169738bfed189a7e6192bbdd4079335d1` |
| 原版 LINKDATA_PS3.BNS | `ea5255667234399b4f403a39b5f2f8c166f30a1c7e616cb4e58584566aec4730` |
| 0.5-fix EBOOT.BIN | `32eb0c2f8454606dac183985838128ed73ce59e5db92411d447241a6615e8969` |
| BNS v2 | `7bd87b6eb0eaf50c60b4eeb3c364243eee05278e6a6ac14e59e549245439e5a7` |
| 0.5-fix ISO | `f0f820794e07eb289a80f4ff119ec9229e29bf106f83bfdf215198142356d3bc` |

## 目录

| 路径 | 内容 |
|---|---|
| `docs/` | 状态、备忘、构建、翻译流水线、R6 根因、FAQ、历史报告 |
| `work/translation/` | 全部翻译文本与工作数据（BNS/UI 译文、术语表、人工修正、QA、MT 分片） |
| `work/r4/` | BNS 文本盘点/重建数据与脚本 |
| `work/r5/` | UI 最终编码、偏移/引用模型、字库映射、校验记录 |
| `work/r6/` | 0.5-fix 构建脚本、349 条压缩译文（`overrides.py`）、fit 记录、测试脚本 |
| `tools/` | BNS/字库/UI/MT/RPCS3 测试/构建/校验工具（已脱敏） |
| `docs/reports/` | 0.5-fix 主报告、各轮技术报告、试玩清单 |

## 文档导航

- [docs/STATUS.md](docs/STATUS.md) — 当前进度、指标、遗留、待办
- [docs/MEMO.md](docs/MEMO.md) — 工程备忘：R6 调试经验、测试协议、踩坑与禁区
- [docs/BUILD.md](docs/BUILD.md) — 用自备正版游戏复现构建与校验
- [docs/TRANSLATION_PIPELINE.md](docs/TRANSLATION_PIPELINE.md) — 翻译/编码/字体/BNS/UI 流水线
- [docs/R6_ROOT_CAUSE.md](docs/R6_ROOT_CAUSE.md) — 0.5 战斗故障定位与 0.5-fix 方案
- [docs/FAQ.md](docs/FAQ.md) — 日文残留、仅 RPCS3、存档、反馈
- [docs/reports/0.5-fix_report.md](docs/reports/0.5-fix_report.md) — 0.5-fix 完整报告
- [COPYRIGHT_AND_PRIVACY.md](COPYRIGHT_AND_PRIVACY.md) · [CREDITS.md](CREDITS.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [CHANGELOG.md](CHANGELOG.md)

## 快速说明

- **0.5-fix 方案**：原版 EBOOT 布局/全部指针/引用不动，只原位替换译文；2,866 条 R5 编码 + 349 条压缩入槽（325 人工 + 24 标题原宽 ASCII）+ 2,699 条同形；2,060 条非翻译清单保持原样。
- **仍为日文**：读音/调试文本、固定标签（战斗暂停“情報画面”等）、贴图大标签、ruby 旁白、说话人名牌、`Load Save`/旧存档界面、75 条含假名专名；详见 STATUS/FAQ。
- **安全**：仓库不含 API Key/Token/订阅链接/个人路径/存档/日志；MT 工具通过 `TOKENHUB_API_KEY`/`TOKENHUB_KEY_FILE` 读取密钥；BNS 译文中的 `request_id` 已移除。
- **许可**：工具 MIT（[LICENSE](LICENSE)）；原创译文/数据 CC BY-NC-SA 4.0（[LICENSE-TRANSLATIONS.md](LICENSE-TRANSLATIONS.md)）；游戏原作权利不归本项目。

## 声明

- 《戦国無双３ Empires》及相关名称、角色、剧本、字体、图像、音乐等知识产权归 Koei Tecmo Games 及其关联方所有。
- 本项目为非官方、非商业粉丝汉化；不提供、不鼓励盗版；使用需自备合法游戏副本。
- 转载/再分发请保留本声明与非商业许可并注明来源；权利人可联系移除。
