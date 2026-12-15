# 构建指南（BUILD）

> 仓库不含游戏 ROM/ISO/BNS/EBOOT/ELF/字体图集；需自备合法游戏副本（BLJM60990）。先读 [TRANSLATION_PIPELINE.md](TRANSLATION_PIPELINE.md) 与 [STATUS.md](STATUS.md)。

## 1. 环境

- Windows 10/11（部分脚本用 Windows 路径/ctypes；核心 Python 可移植）
- Python 3.12（工具主要用标准库；可选 Pillow 用于字体预览）
- RPCS3 v0.0.44-20769（仅测试；仓库不含模拟器）
- Git、7-Zip（可选）

环境变量（示例）：

```powershell
$env:SM3E_ROOT = (Get-Location).Path
$env:SM3E_FILES = "D:\gamefiles"
$env:SM3E_ORIG_ISO = "D:\gamefiles\Sengoku Musou 3 - Empires (Japan, Asia).iso"
$env:SM3E_ORIG_ELF = "$env:SM3E_ROOT\work\extracted\PS3_GAME\USRDIR\EBOOT.elf"
$env:SM3E_RPCS3_DIR = "$env:SM3E_ROOT\work\rpcs3\rpcs3-v0.0.44-20769"
# 可选 MT（绝不写进仓库）
$env:TOKENHUB_API_KEY = "..."   # 或 $env:TOKENHUB_KEY_FILE = "D:\keys\mt_key.txt"
```

> 个人路径已脱敏为占位符；核心脚本读 `SM3E_ROOT`/`SM3E_ORIG_ELF`/`SM3E_ORIG_ISO`/`SM3E_FILES`。少数历史分析脚本（`tools/root_*.py`、`dbg_*.py`）仍为 `<SM3E_ROOT>` 占位，不参与 0.5-fix 构建。

## 2. 自备游戏文件

从正版游戏解包，放到 `work/extracted/`（或环境变量指定），至少：
- `work/extracted/PS3_GAME/USRDIR/LINKDATA_PS3.BNS`（原版 BNS）
- `work/extracted/PS3_GAME/USRDIR/EBOOT.elf`（解密原版 ELF；仓库不含解密工具/密钥）
- 原版 EBOOT.BIN（如需自行构建 SELF/ISO）

原版哈希（SHA-256）：
- EBOOT.BIN `85771649ad8bfb0119198adc9fc127c169738bfed189a7e6192bbdd4079335d1`
- EBOOT.elf `20df4af49aee89e06a7ca1568857beff9182eed201d8168f00a960c80a64a637`
- LINKDATA_PS3.BNS `ea5255667234399b4f403a39b5f2f8c166f30a1c7e616cb4e58584566aec4730`
- ISO 大小 `7,892,107,264`；BNS 偏移 `0x187F3800`；EBOOT 偏移 `0x17FC4800`（大小 `8,579,992`）。

## 3. 构建 0.5-fix EBOOT（U 方案；核心）

```powershell
Set-Location $env:SM3E_ROOT
python work/r6/build_u.py
python tools/r5/eboot_ui_apply.py fakeself --elf work/r6/variantU.elf --out work/r6/variantU.BIN --report work/r6/variantU_fakeself.json
```

期望：
- `build_u.py`：`fit_override 325, fit_auto 24, r5_applied 2866, same 2699, unfit_unresolved 0, orig_mismatch 0`；
  输出 `work/r6/variantU.elf`，SHA `0344af04e3bb9f8495e3cd0c1bdb49d3e82a9370deb402b60539dca35b2b9add`；
- `variantU.BIN`：SHA `32eb0c2f8454606dac183985838128ed73ce59e5db92411d447241a6615e8969`，大小 8,579,992。

说明：
- `build_u.py` 读取 `work/r5/ui_new_strings.jsonl`、`work/r6/unfit349.jsonl`、`overrides.py`、`fitlib.py`、`shorten_lib.py`；`SM3E_ORIG_ELF` 可覆盖原版 ELF 路径。
- **不要**用 0.5 的 `eboot_ui_apply.py build`（新布局重排）重建可玩 EBOOT——会重新引入 R6 战斗故障。
- 若改 `overrides.py`，必须重跑并确认 `unfit_unresolved=0`、无重叠、原字节匹配。

## 4. BNS v2 与 0.5-fix 组装

> 0.5-fix 的 BNS 与 0.5 相同（BNS v2）。仓库不含 2.6GB BNS、字体图集 `entry12_v2.bin`、0.5/0.5-fix 成品；需按 R4/R5 流水线重建，或复用已构建的 0.5 BNS v2。

概览：
1. R4：`tools/r4/build_full.py` / `build_full_atlas.py`（原版 BNS、`work/r4/strings.jsonl`、字库图集构建）→ BNS full + 625 载体图集。
2. R5：`tools/r5/build_font_v2.py`（`entry12_v2.bin`、`char_mapping_v2.json` 等；`entry12_v2.bin` 不随仓库分发）→ BNS v2（SHA `7bd87b6e…`）。
3. 组装（`work/r6/build_0.5fix.py` 期望已有 0.5 base）：
   - 文件夹：复制 0.5 构建（`work/build/0.5_SM3E_CN/`），把 `EBOOT.BIN` 换成 `variantU.BIN`，BNS 用 BNS v2；
   - ISO：复制 0.5 ISO（`work/test_iso/sm3e_full_0.5.iso`），在偏移 `0x17FC4800` 写入 `variantU.BIN`；
   - 校验：ISO 内 EBOOT 区域哈希 = `32eb0c2f…`；与 0.5 ISO 差异仅 EBOOT 区；0.5-fix ISO SHA `f0f82079…`。
4. 从零构建 0.5 的 R5 流程见 `docs/reports/0.5_bns_ui_report.md`、`r5_eboot_ui_report.md`（0.5 EBOOT 方案仅历史/对照，**不要**用于可玩版）。

## 5. 测试

- 离线：`build_u.py` 统计；`fakeself` PASS；ISO 区域/diff；可选 `eboot_ui_apply.py verify-elf`。
- 实机：按 [MEMO.md](MEMO.md) 的“初始 → 空等 20s → W 3s → D 3s → 暂停”协议；使用 `tools/rpcs3/run_rpcs3_test.py`、`work/r4/send_keys.py`、`work/r6/hold_keys.py`。
- 先备份存档；截图/日志只留工作区（不提交仓库）；建议手柄/ISO 复测。

## 6. 哈希速查

| 文件 | SHA-256 |
|---|---|
| 原版 EBOOT.BIN / ELF / BNS | 见 §2 |
| 0.5-fix EBOOT（U） | `32eb0c2f8454606dac183985838128ed73ce59e5db92411d447241a6615e8969` |
| U ELF | `0344af04e3bb9f8495e3cd0c1bdb49d3e82a9370deb402b60539dca35b2b9add` |
| BNS v2 | `7bd87b6eb0eaf50c60b4eeb3c364243eee05278e6a6ac14e59e549245439e5a7` |
| 0.5-fix ISO | `f0f820794e07eb289a80f4ff119ec9229e29bf106f83bfdf215198142356d3bc` |
| 0.5（问题版）EBOOT | `723a23536be5f74948585570d0ba30e31ef8eeeba42a369cd0011b8a45ef8ccd` |
| T ELF/BIN（对照） | `c995aec8…ed2e4` / `c5af57fc…4047` |

## 7. 常见问题

- 349 条 fit 失败：检查 `overrides.py`、`fitlib.py`（ASCII 保留）、映射文件；`unfit_unresolved>0` 停止交付。
- 战斗异常：确认未使用 0.5 的布局重排构建；`variantU.elf` 与 `variantT.elf` 差异应仅在字符串区。
- ISO 偏移：EBOOT `0x17FC4800`、BNS `0x187F3800`；不要改原版文件。
- 缺字/乱码：检查 BNS v2/entry12_v2/字体码表（`誾`→FBA7 特例、PUA）。
- MT：用环境变量提供 key；不写进脚本/仓库。
- RPCS3 按键无响应：先重启（见 MEMO）。
