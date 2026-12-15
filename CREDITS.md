# 致谢与第三方引用说明

本项目为非官方粉丝汉化；以下为研究/构建过程中参考或使用的公开工具、格式资料与基础设施。**本仓库不包含这些项目的源代码或受版权保护的资源文件**（vendor/第三方代码已移除，仅保留链接与说明）。

## 工具/格式参考
- **RPCS3**（<https://github.com/RPCS3/rpcs3>）— PS3 模拟器与调试/测试环境；本项目通过其运行与验证，未打包模拟器或其源码。
- **Project-G1M**（<https://github.com/Joschuka/Project-G1M>）与 **amicitia G1T**（<https://amicitia.miraheze.org/wiki/G1T>）— G1T 纹理格式参考资料；`tools/font/` 中部分脚本源自相关格式研究，但第三方 vendor 代码未随仓库分发。
- **OpenCC**（<https://github.com/BYVoid/OpenCC>）— 简繁/异体字映射参考；`research/prior_font` 等外部资料未随仓库分发。
- **DW5Tools**（<https://github.com/synch12/DW5Tools>）、**samurai_warriors_2_empires_recomp**（<https://github.com/rbxrootx/samurai_warriors_2_empires_recomp>）— 同系列/同引擎公开资料参考；未复制其代码/资源。
- 其他项目链接见 `docs/reports/`（历史报告中的公开参考链接）；相关名称/商标归各自权利人。

## 数据与测试
- 游戏文本、字体、图像、音乐、角色等版权归 Koei Tecmo Games 及其关联方所有；本仓库仅包含翻译文本/工具/文档，不含游戏文件。
- 机器翻译辅助：TokenHub 兼容 API（`hy-mt2-pro` / `hy-mt3-plus` 等模型，见 `work/translation/translations/*` 的 `model` 字段）；密钥仅通过环境变量提供，仓库不含密钥/账号/请求 ID。
- RPCS3 版本：v0.0.44-20769（本机验证环境；下载/构建信息见 `docs/reports/rpcs3_baseline.md`，仓库不分发模拟器二进制）。

## 版权与下架
- 若上述项目的权利人或游戏权利人认为本仓库的引用/内容存在问题，请通过 GitHub Issues 联系，我们会调整/移除。
- 详细条款见 [COPYRIGHT_AND_PRIVACY.md](COPYRIGHT_AND_PRIVACY.md)、[LICENSE](LICENSE)、[LICENSE-TRANSLATIONS.md](LICENSE-TRANSLATIONS.md)。
