# 贡献指南

欢迎提交译文修正、术语统一、QA 记录、工具改进与测试报告。请先阅读 [COPYRIGHT_AND_PRIVACY.md](COPYRIGHT_AND_PRIVACY.md)。

## 绝对不能提交（硬性红线）

- ❌ 任何 API Key / Token / 密码 / 订阅链接 / Cookie / `.env` / 密钥文件 / 含密钥日志或截图
- ❌ 游戏 ROM / ISO / BNS / EBOOT / ELF / SELF / 字体图集 / 纹理 / 音频 / 视频 / 存档
- ❌ 游戏截图/录屏（版权素材）
- ❌ 个人路径、真实姓名/邮箱/账号、RPCS3 配置、存档、聊天记录、含个人信息的日志
- ❌ 第三方未授权译文/资料、破解密钥、绕过 DRM 内容

提交前自检（仓库根目录）：

```bash
git grep -nEi 'api[_-]?key|access[_-]?token|secret|password|bearer|TOKENHUB'
git grep -nE '[A-Za-z0-9_-]{32,}'   # 高熵长串人工复核
# 再人工检查：本机绝对路径、旧工作区目录名、存档路径、邮箱等（不要提交真实值）
git ls-files | grep -Ei '\.(iso|bns|elf|bin|exe|pup|png|jpg|zip|log)$'
```

若不慎提交密钥：立即在服务商处**吊销/轮换**并联系维护者重写历史；仅删除最新提交不够。

## 提交译文

- 数据位置：`work/translation/`（BNS）、`work/r5/ui_new_strings.jsonl`（UI 编码）、`work/r6/overrides.py`（0.5-fix 压缩条目）。
- 保持 `id`/结构/token 不变：`%s/%d`、`[se]/[ss]/[sa]/[/]`、PUA（`\ue000`–`\uF8FF`）、换行/控制符需与源文匹配（[docs/TRANSLATION_PIPELINE.md](docs/TRANSLATION_PIPELINE.md)）。
- 术语先查 `work/translation/glossary_r3.json`、`glossary_pilot.json`；新增术语请在 PR 说明。
- UI 原位回写要求**编码后字节数 ≤ `old_bytes_len`**；不要盲目扩写单字/短标签（`敵→敌`、`森→森`、`%d分`）。
- MT 初译可提交但请说明；专有名词/重要对白建议人工润色。
- 避免提交整个 MT 中间分片；只提交有意义的最终文本/修正/QA 证据。

## 提交工具/脚本

- 代码 MIT；路径/密钥/存档必须通过环境变量或参数获取，**禁止硬编码个人目录/密钥文件/存档路径**。
- 引入第三方代码/字体/数据前确认许可兼容并保留版权声明；本仓库**不包含** RPCS3/G1T 等第三方 vendor 代码。
- 不提交二进制构建产物（EBOOT/ELF/ISO/BNS/字体图集）。

## 提交测试/问题反馈

- 反馈：游戏/模拟器版本、是否 0.5-fix、步骤、期望/实际、复现性、存档影响；**不要上传含游戏画面的截图到仓库**（可文字描述或外链并自行承担版权风险）。
- 战斗问题请按 [docs/MEMO.md](docs/MEMO.md) 的“初始 → 空等 20s → W 3s → D 3s → 暂停”描述；镜头问题说明是否跟随、人物是否出画面、比例是否异常。
- 先查 [docs/STATUS.md](docs/STATUS.md)、[docs/FAQ.md](docs/FAQ.md) 的已知问题。

## 许可与署名

提交即表示同意：代码/工具按 MIT 发布；译文/数据按 CC BY-NC-SA 4.0 发布；确认贡献内容为原创或有权按上述许可贡献，不侵犯第三方权利。
