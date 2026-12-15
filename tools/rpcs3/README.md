# tools/rpcs3 — RPCS3 v0.0.44-20769 基线复测与修改版 ISO 验证工具

配套报告：`analysis/rpcs3_baseline.md`（原始 ISO 基线）、`analysis/r2_bns_boot_poc.md`（BNS eqlen PoC ISO 副本启动验证）；便携环境：`work/rpcs3/rpcs3-v0.0.44-20769/`。

## 文件

| 文件 | 用途 |
|---|---|
| `run_rpcs3_test.py` | 主复测脚本。支持 ISO、完整解包 disc 根（含 `PS3_GAME` 与 `PS3_DISC.SFB`）、`--mode headless / window / decrypt`；自动轮转日志、解析里程碑（RPCS3 emu 时钟）、窗口标题、定时截图、输出 metadata JSON。`window` 模式可选键盘注入：`--key-schedule "16.5:space,z,x,c,v,a,s,d,w,return,backspace"`（秒:键序列，分号分批；RPCS3 默认键盘 pad 映射：C=○、X=×、Z=□、V=△、Space=Select、Return=Start、Backspace=PS）、`--key-interval`、`--key-mode sendinput|post|both`。 |
| `bns_iso_poc.py` | BNS eqlen PoC 的 ISO 副本工具：`locate` 扫描/校验 ISO 内嵌 BNS 偏移（头 + 2002 条 TOC + 区域 SHA-256）；`prepare` 复制 ISO 到 `work/test_iso/sm3e_bns_eqlen.iso`、在 BNS 0x2109B0 窗口写入 6 字节 eqlen 补丁（实际只改 1 字节 0x2109B3 E2→E3）、全量流式 diff + 哈希校验；`verify` 复核已有副本。 |
| `make_sandbox_patch.py` | 由官方 `rpcs3.exe` 生成 `rpcs3_sandbox_workaround.exe`（仅跳过启动时 `SetProcessWorkingSetSize` 检查；校验官方 sha256；不改官方 exe）。**仅用于低完整性沙盒（如 DSH 工具 shell）**。 |
| `fetch_rpcs3_release.py` | 从官方 GitHub 获取/校验 `v0.0.44-20769-33afa21f`（或 `--version 20769` 搜索）并解压到 `work/rpcs3/`。 |

## 快速使用

正常交互桌面（推荐，官方 exe）：

```powershell
$exe = "work\rpcs3\rpcs3-v0.0.44-20769\rpcs3.exe"
$iso = "<SM3E_FILES>/Sengoku Musou 3 - Empires (Japan, Asia).iso"

# headless 逻辑回归
python tools\rpcs3\run_rpcs3_test.py $iso --mode headless --duration 180 --exe $exe --tag my_headless

# 窗口截图（到标题/菜单；默认 config.yml 已是 Async Recompiler (multi-threaded)）
python tools\rpcs3\run_rpcs3_test.py $iso --mode window --duration 120 --screenshot-start 10 --screenshot-interval 5 --exe $exe --tag my_window

# 解密 EBOOT.BIN → 同目录 EBOOT.elf
python tools\rpcs3\run_rpcs3_test.py work\extracted\PS3_GAME\USRDIR\EBOOT.BIN --mode decrypt --exe $exe

# 修改版 ISO / 完整解包目录复测
python tools\rpcs3\run_rpcs3_test.py work\patched\game.iso --mode headless --duration 180 --exe $exe --tag patched_headless

# 窗口模式 + 键盘推进（AutoSave 提示 → Load Save；C=○ 确认）
python tools\rpcs3\run_rpcs3_test.py work\test_iso\sm3e_bns_eqlen.iso --mode window --duration 90 ^
  --screenshot-start 8 --screenshot-interval 4 ^
  --key-schedule "16.5:space,z,x,c,v,a,s,d,w,return,backspace;42:space,z,x,c,v,a,s,d,w,return,backspace" ^
  --key-interval 0.35 --key-mode both --exe $exe --tag bns_eqlen_window

# BNS eqlen PoC：定位 → 复制+打补丁+全量校验（只读原始 ISO；写的都在 workspace）
python tools\rpcs3\bns_iso_poc.py locate --tag bns_iso_locate
python tools\rpcs3\bns_iso_poc.py prepare --tag bns_iso_poc

# 复核已有补丁副本（会重读 ~5.2 GB BNS 对 + 15.8 GB ISO 对）
python tools\rpcs3\bns_iso_poc.py verify --tag bns_iso_poc_verify
```

## BNS eqlen PoC 的 ISO 偏移（重要）

- ISO 内嵌 `LINKDATA_PS3.BNS` 起始偏移：**`0x187F3800`**（410,990,592；2,611,531,776 字节 = `0x9BA8D000`）。
- 任务描述/旧 `analysis/archive_structure.md` 写的 `0x210950` 是笔误：该处字节为 `90 ED 82 A2 82 CD`（“戦いは”），并不是 `91 E5 8D E2 8F E9`。
- 实际 eqlen PoC（`work/bns/repack_poc.json` 的 `patch_abs_offset=2165168`，且原始 BNS vs `LINKDATA_PS3.BNS.eqlen_poc` 逐字节 diff 只有 1 字节）在 **BNS `0x2109B0`** 打补丁：6 字节窗口 `91 E5 8D E2 8F E9` → `91 E5 8D E3 8F E9`（大坂城→大阪城）；**实际仅 BNS `0x2109B3` 的 `E2→E3` 变化**（ISO 偏移 **`0x18A041B3`**，窗口起点 ISO `0x18A041B0`）。
- 工具默认按 `0x2109B0` 打；`--patch-rel-offset` 可覆盖。`prepare`/`locate` 会同时记录任务描述偏移处的实际字节作为证据。

## 修改版 ISO 副本

- 保留在 `work/test_iso/sm3e_bns_eqlen.iso`（7,892,107,264 字节；SHA-256 `8a72117839890b8b418d7f1caf0ca2ca953e8e3b8c914615b75fd4030566e050`），与原 ISO 全量逐字节 diff 仅 1 字节（ISO `0x18A041B3` `E2→E3`）。说明见 `work/test_iso/README.md`。
- 不需要时可直接删除该副本（原始 ISO 未改）：`Remove-Item work\test_iso\sm3e_bns_eqlen.iso`。

低完整性沙盒（本机 DSH 工具 shell）：把 `$exe` 换成 `work\rpcs3\rpcs3-v0.0.44-20769\rpcs3_sandbox_workaround.exe`（官方 exe 会报 `Not enough memory for RPCS3 process.`，实为 `SetProcessWorkingSetSize` 返回 1314，并非内存不足）。

## 注意

- **不要**在 `config.yml` 写 `Shader Mode: Async Recompiler`（非法枚举，会回退到 `Async Recompiler with Shader Interpreter`）。0.0.44 合法值：`Shader Interpreter only`、`Async Recompiler with Shader Interpreter`、`Async Recompiler (multi-threaded)`、`Legacy Recompiler (single-threaded)`。
- 默认 `Async Recompiler with Shader Interpreter` 在本次新环境首次 Vulkan 启动会预编译 6650 个 interpreter 变体（本机约 7–8 分钟，画面 `Precompiling shader interpreter variants`）。快速回归用 `Async Recompiler (multi-threaded)`（当前 `config.yml` / `config.visual_capture_asyncmt.yml`）；要与旧日志严格一致用 `config.baseline_active.yml`。
- `--headless` 自动将 Renderer 降为 `Null`（无画面），只能做逻辑/日志回归；画面验证用 `--mode window`（`--no-gui`，Vulkan）。
- `--no-gui` 模式日志没有 `GUI: Boot successful.`；以窗口标题（`FPS: … | Vulkan | 0.0.44-20769 | 戦国無双３ Empires [BLJM60990]`）+ 截图 + 日志里程碑为准。
- 目录启动必须有合法 `PS3_DISC.SFB` 位于 disc 根；`work/extracted` 是不完整解包（缺该文件），直接目录启动会报 `Reason: Invalid file or folder`。修改版测试建议直接改 workspace 内 ISO 副本（按 UDF extent 原位改 BNS），或完整解包 ISO 根。
- 默认空输入配置下，RPCS3 会自动挂默认键盘 pad handler（`C=○`、`X=×`、`Z=□`、`V=△`、`Space=Select`、`Return=Start`、`Backspace=PS`）；窗口模式用 `--key-schedule` 注入即可推进 ○ 提示（首批应在 AutoSave 提示出现后发送，例如 16.5 s；本机实测 AutoSave 提示约 12 s 出现、按 ○ 后约 20 s 进入 Load Save）。同一批键若在 Load Save 界面再发一次，会触发原生 UI 返回（`selection -2`）并重新打开 Load Save（无崩溃）。
- 日志 `log/RPCS3.log` 运行期间被独占；脚本在进程结束（`TerminateProcess`）后解析并复制。不要同时运行两个 RPCS3 实例（`RPCS3.buf` 单实例锁）。
- 旧环境 `<SM3E_FILES>` 只读；所有写入仅 workspace。

## R3 新增（EBOOT UI 修改/显示 PoC，2026-12-15）

报告：`analysis/r2_eboot_ui_poc.md`。

| 文件 | 用途 |
|---|---|
| `eboot_ui_patch.py` | E3：生成/启停 RPCS3 `patches/BLJM60990_patch.yml` + `config/patch_config.yml`，把 EBOOT 字符串按 `be16` 改写入 PPU VA（`VA = 文件偏移 + 0x10000`）；变体 `autosave_kana`（`オートセーブ`→`テストパッチ`，VA `0x6597ac`/`0x6597cb`，12 项）、`autosave_carrier`（`このゲームは`→`你们好吗？　`，VA `0x6597a0..0x6597aa`，6 项）；`check/enable/disable/status/log`。补丁仅 `patch_config.yml` Enabled 时生效；测完 `disable`。 |
| `eboot_self_poc.py` | E1：用 RPCS3 Debug/Fake SELF（`se_flags|=0x8000`，仅 PH0/PH1 段 + 明文 payload/gap）从原始 `EBOOT.BIN` 容器重建 `work/ui/EBOOT_fakeself_patched.BIN`，并逐字节模拟 RPCS3 `MakeElf` 校验；`inject` 写 ISO `0x17FC4800`；`verify-iso` 全量 diff。E2：`build-e2` 生成 ELF+零填充镜像（实测 RPCS3 报 `Missing decryption key for the disc` 并 0xC0000409）。 |
| `font_iso_poc.py` | entry12 PoC 回写 `work/test_iso/sm3e_font_poc.iso`（BNS entry 12 @ ISO `0x18A0B000` = `0x187F3800+0x217800`，4,259,948 B；与原始 ISO diff 仅 5,814 B，全在 page3）。 |

R3 关键事实 / 注意：

- **E3 补丁生效条件**：`patches/BLJM60990_patch.yml`（或 `patch.yml`）+ `config/patch_config.yml`（`PPU-e618…: {描述: {All: {All: {All: {Enabled: true}}}}}`）；运行前确认 `patches/`/`config/patch_config.yml` 状态，测完清理避免污染基线。主程序 hash = 日志 `PPU executable hash`（原始 EBOOT 为 `PPU-e618fd4c336378dec30f67d4c9441ef23475de2e`；fake SELF/改 ELF 后为 `PPU-64fff0255def369666e178946ce57b92e5650d26`）。
- **E1 fake SELF 仅 RPCS3 可用**（debug SELF，真机零售重签仍需 PS3 密钥/工具，本机无）；它保留 `SCE\0` 头，所以不会触发 E2 的 ISO 加密判定。ISO 内 `EBOOT.BIN` 偏移 `0x17FC4800`。
- **E2 不可用**：`EBOOT.BIN` 换成明文 ELF 后 RPCS3 将 ISO 判为加密盘，报 `Missing decryption key for the disc`（`rpcs3/Loader/ISO.cpp` 的 `read_magic_blocks`/`is_any_block_encrypted`）并 0xC0000409 退出。
- **Load Save 屏**（`セーブデータ01`、`戦史演武 : 00`、`プレイ時間 : 0:00:06`）来自旧存档 `dev_hdd0/home/00000001/savedata/<SAVE_BACKUP>/PARAM.SFO` 的 `SUB_TITLE`/`DETAIL`，**不是 EBOOT 字符串**；EBOOT 补丁改不到该屏。E3 显示验证用 AutoSave 提示（`0x6497a0`，真 EBOOT 串）；`プレイ時間　：` 等标签（0x64a4c0+）只在新建/写入存档时使用。
- 冷启动（EBOOT 改动后首次）会重编译 PPU 模块（约 20–30 s）；热缓存后 ~0.1 s 到 Title、~12 s AutoSave。按键批次避免 `backspace`（PS 键会打开 RPCS3 PS 菜单）；推进 AutoSave 用 `C`（○）即可（如 `--key-schedule "18:c"`）。
