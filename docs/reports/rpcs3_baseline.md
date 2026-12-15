# RPCS3 v0.0.44-20769 基线环境与无 GUI 启动测试

- 任务：task-2「RPCS3 v0.0.44-20769 基线环境与无 GUI 启动测试」
- 执行：emulator（模拟器测试员），2026-12-15 00:10–00:45（Asia/Hong_Kong）
- 游戏：`Sengoku Musou 3 - Empires (Japan, Asia).iso`（7,892,107,264 bytes，已解密）
- 游戏标题 / ID：**戦国無双３ Empires / BLJM60990**（PARAM.SFO 与 RPCS3 日志一致；Category DG，APP_VER=01.00，VERSION=01.01）
- 结论：**官方 v0.0.44-20769 可正常启动原始 ISO；本机实测进入游戏内菜单（Load Save 画面），无崩溃。** 官方兼容性数据库未收录 BLJM60990，最近邻条目为 Ingame。详见第 0、5、6 节。

---

## 0. 结论摘要

1. **版本**：从官方 GitHub 仓库 `RPCS3/rpcs3-binaries-win` 精确下载 `v0.0.44-20769-33afa21f`（commit `33afa21f…`，2026-12-10），sha256 校验通过；解压后的 `rpcs3.exe` 与用户旧目录 `<SM3E_FILES>/<path> 的 sha256 **完全一致**（旧目录只是名字没改，实际已被自动更新到 0.0.44-20769，`update_history.log` 有记录）。未修改 `<SM3E_FILES>` 任何文件。
2. **环境**：独立便携环境 `work/rpcs3/rpcs3-v0.0.44-20769/`；从旧目录**复制** `dev_flash`（186 MB）、`dev_hdd0`（含 `savedata/<SAVE_BACKUP>`，10.8 MB）、`dev_hdd1`（含 84.8 MB 缓存）、`config` 等；`Automatically start games after boot` 改为 `false`、`Start games in fullscreen mode` 改为 `false`。
3. **本机阻塞与绕过**：DSH 工具进程运行在 **Low Mandatory Level** 受限令牌（仅 `SeChangeNotifyPrivilege`）。RPCS3 启动时调用 `SetProcessWorkingSetSize(2 GiB, 3 GiB)`，在该令牌下返回 **Win32 1314 (ERROR_PRIVILEGE_NOT_HELD)**，弹出 `Not enough memory for RPCS3 process.` 错误框——**不是物理内存不足**（实测当时 6 GB free）。为完成本机测试，制作了**仅用于本机低完整性沙盒的补丁副本** `rpcs3_sandbox_workaround.exe`（只跳过这 1 个内存提示调用；官方 `rpcs3.exe` 原样保留，sha256 04c88a4a…）。在正常交互式桌面用官方 exe 无需该补丁（用户 2026-12-14 的 21 分钟运行日志即为官方 exe）。
4. **无 GUI headless 基线**（`--headless <ISO>`，195.4 s，冷 PPU/SPU 缓存）：成功加载 ISO 并识别 Title/Serial；冷启动 PPU LLVM 编译 156 个模块（1.30 s–64.40 s）、SPU 生成 1705 个函数；约 70.7 s 进入游戏主线程，完成 trophy 对话框、`cellSysCacheMount` 与 hdd1 缓存重建（118 文件 / 26.3 MB）；运行期间无崩溃/无 fatal，3 分 10 秒时被强制停止。`--headless` 会把 Vulkan 自动降为 `Null`，所以**不能证明画面**，只证明启动与游戏逻辑稳定。
5. **窗口化 Vulkan 画面验证**（`--no-gui <ISO>`）：
   - 用旧配置默认 `Shader Mode: Async Recompiler with Shader Interpreter` 时，RPCS3 在首次进入 Vulkan 时执行 **"Precompiling shader interpreter variants… Building base variant N of 6650"**；在 150 s 内只到 1760/6650（约 13–17 个/s，预计需 7–8 分钟），未进入菜单。画面为游戏启动/Logo 图（「戦国無双」）叠加 RPCS3 预编译进度条，FPS ~100。
   - 换成合法枚举值 **`Shader Mode: Async Recompiler (multi-threaded)`** 后，预编译不再出现：约 0.5 s 创建 swapchain、4.4 s 创建 RSX context、8.2 s 编译首个 shader；约 15 s 显示游戏内「オートセーブ」提示（日文原文见 5.4），约 65 s 进入 **Load Save** 界面并正确读取复制自旧环境的存档（`セーブデータ01`，2026-12-14 23:45:44，2 MB，戦史演武 00 / 争覇演武 00 / プレイ時間 0:00:06），FPS 60–78，无崩溃。**这证明 v0.0.44-20769 下游戏可进入交互式游戏内菜单，且日文文本、存档读取、Vulkan 渲染均正常。**
6. **兼容性数据库**：截至 2026-12-15 官方 API 导出（6811 条），**BLJM60990 未收录**（`?api=v1&g=BLJM60990` 返回 `return_code:1`）；标题搜索只有模糊匹配 `Sengoku Musou 4 Empires`；同系列 `Sengoku Musou 3 Z`（BLJM60313）、`Sengoku Musou 2 … Empires HD`（BLJM61092）、`Sengoku Musou 4 Empires`（BLJM61307）均为 **Ingame**。实测表现至少达到"可进菜单"，高于"未收录"的空白状态；但没有进行战斗/存档写入等完整 Playable 验证，不据此宣称 Playable。
7. **解密**：`--decrypt` 0.18 s 成功（无需 KLIC，自动 appldr 密钥），产出 `EBOOT.elf`（8,577,560 B，ELF64 BE，EM_PPC64=21，entry 0x7e0bd8，sha256 20df4af4…），已交 font-analyst。
8. **未完成/下一轮首项**：修改版 BNS 的 RPCS3 实跑尚未做；`work/extracted` 为**不完整**解包，直接作为文件夹启动会失败（缺 `PS3_DISC.SFB` 等，见 5.5），需完整解包根目录或改 ISO 副本后再跑。复测脚本已支持 ISO / 完整解包目录 / 解密三种模式。

---

## 1. 版本获取与校验

| 项 | 值 |
|---|---|
| 官方 release | https://github.com/RPCS3/rpcs3-binaries-win/releases/tag/build-33afa21ffc9df88724b54fe610661dff569353ef |
| 资产 | `rpcs3-v0.0.44-20769-33afa21f_win64_msvc.7z`（36,639,983 B）+ `.sha256` |
| 下载 URL | `https://github.com/RPCS3/rpcs3-binaries-win/releases/download/build-33afa21ffc9df88724b54fe610661dff569353ef/rpcs3-v0.0.44-20769-33afa21f_win64_msvc.7z` |
| commit / 日期 | `33afa21ffc9df88724b54fe610661dff569353ef`，2026-12-10T12:49:23Z；release 发布 2026-12-10T13:38:40Z |
| 7z sha256 | `5d92183594e983c454c296b87ee41fdadfc7c714a9a7d9f5b7da87d9295a497c`（与官方 `.sha256` 一致） |
| 解压后 `rpcs3.exe` sha256 | `04c88a4ace157e2e800b79467a678b39b6e70ab79024ec83701fba5d01438693`（71,436,288 B） |
| 旧目录 root `rpcs3.exe` sha256 | `04c88a4ace157e2e800b79467a678b39b6e70ab79024ec83701fba5d01438693`（同一文件；`rpcs3_old/rpcs3.exe` 才是旧 0.0.40） |
| 运行时版本行 | `RPCS3 v0.0.44-20769-33afa21f Alpha | master`（日志首行；Qt 6.12.1，LLVM 23.1.6，Vulkan driver 2.0.395，AMD Radeon 780M） |

说明：下载/解压走 workspace 内 `work/rpcs3/downloads/`，解压用 `tar.exe -xf`（Bandizip 对 7z 未实际落盘）。`work/rpcs3/_scratch/release.json`、`commit.json` 保存了 GitHub API 返回；`tools/rpcs3/fetch_rpcs3_release.py` 为对应获取脚本（见 tools 目录）。

---

## 2. 独立便携环境

目录：`work/rpcs3/rpcs3-v0.0.44-20769/`（与 `work/rpcs3/downloads/`、`work/rpcs3/decrypted/`、`work/rpcs3/_scratch/` 并列，互不干扰）。

| 项 | 状态 |
|---|---|
| 可执行 | `rpcs3.exe`（官方原版，未改）；`rpcs3_sandbox_workaround.exe`（仅本机测试用，见第 3 节，sha256 `01e671d0fd1d67741bff6402474399023bbeda5d915992b9b988c13a8ee36e4c`） |
| 固件/系统 | 从旧目录**复制**：`dev_flash/`（1075 文件，186 MB）、`dev_flash2/`、`dev_flash3/`、`dev_hdd0/`（10.8 MB，含 `home/00000001/savedata/<SAVE_BACKUP>`）、`dev_hdd1/`（初始 227 文件 / 84.8 MB，游戏启动时 `cellSysCacheClear` 后重建）、`dev_bdvd/`、`dev_usb000/`、`games/`、`patches/`、`sounds/`、`fonts/`、`GuiConfigs/`、`Icons/`、`qt6/` |
| 配置 | `config/config.yml`（源自旧目录）+ `input_configs/`、`games.yml`；无 `custom_configs`、无 per-game 覆盖 |
| 配置快照 | `config.baseline_original.yml`（旧目录原样，含 `Shader Mode: Async Recompiler with Shader Interpreter`）；`config.baseline_active.yml`（仅改自动启动/全屏，默认 shader mode）；`config.visual_capture_asyncmt.yml`（再改 `Shader Mode: Async Recompiler (multi-threaded)`，当前 `config.yml` 即此状态） |
| 缓存 | `cache/` 由本次测试从零生成：`cache/BLJM60990/` 60 文件 / 12.8 MB（PPU）+ ~50 个 `ppu-*-*.sprx` 模块缓存（合计约 100+ MB）；未复制旧 `cache` |
| 原始文件 | `<SM3E_FILES>` 只读访问，未写入；ISO 仅读取 |

### 2.1 关键配置（稳定基线）

| 配置 | 值 | 说明 |
|---|---|---|
| Video → Renderer | `Vulkan` | headless 时 RPCS3 自动改 `Null`（日志警告） |
| Vulkan → Adapter | `AMD Radeon 780M Graphics` | 驱动 2.0.395 |
| Resolution / VSync | `1280x720` / `Disabled` | 窗口模式 1280x720；标题栏 FPS 可读 |
| Shader Mode | **`Async Recompiler (multi-threaded)`**（当前） | 旧默认 `Async Recompiler with Shader Interpreter` 会触发 6650 变体预编译，见 5.3；如需与旧日志完全一致，从 `config.baseline_active.yml` 恢复 |
| PPU / SPU Decoder | `Recompiler (LLVM)` / `Recompiler (LLVM)`，SPU Block Size `Safe`，SPU Cache `true`，SPU Verification `true` | 旧配置原样 |
| Audio | Provider `CellAudio`，Backend `Cubeb`，Music Handler `Qt`（headless 自动 Null） | 未做听感/录音验证；仅日志确认 `cellAudioPortStart` 正常 |
| Language / License Area | `English (US)` / `SCEA` | 旧配置原样；游戏内仍显示日文（BLJM60990 日版） |
| Net | `Disconnected` | 旧配置；无 PSN 依赖用于本次测试 |
| Misc | `Automatically start games after boot: false`、`Start games in fullscreen mode: false`、`Exit RPCS3 when process finishes: false`、`Window Title Format: "FPS: %F | %R | %V | %T [%t]"` | 前两项为避免自动启动旧游戏及便于窗口截图 |
| Log | `Log: {}`（默认详细级别） | 日志约 2–4 MB/分钟；无 `Silence All Logs`；`log/RPCS3.log` 运行期间被独占打开，结束后可读 |
| Input | `input_configs/global/Default.yml` 为空（默认键盘 pad handler） | 默认键位不直观；本次用 SendKeys 序列（空格/z/x/c/v/a/s/d/w/Enter/Backspace）才推进 ○ 提示；建议后续给汉化测试配置固定 `--input-config` |

---

## 3. 低完整性令牌问题与测试专用补丁

**现象**：官方 `rpcs3.exe` 在本机直接启动/`--decrypt` 时弹出 `RPCS3: Fatal Error` 对话框，内容为：
`Not enough memory for RPCS3 process.`（Build 0.0.44-20769-33afa21f，RAM Usage 8109MB/13118MB，5009MB free）。官方 exe 在用户正常交互桌面可运行（见 5.1 旧日志），因此不是版本问题。

**根因**：
- 本会话 `whoami /groups`：`Mandatory Label\Low Mandatory Level`；`whoami /priv` 仅 `SeChangeNotifyPrivilege`（无管理员组、无 `SeIncreaseQuotaPrivilege`）。
- 直接在该 shell 调 `SetProcessWorkingSetSize(GetCurrentProcess(), 0x80000000, 0xC0000000)`：`ok=False err=1314`（`ERROR_PRIVILEGE_NOT_HELD`）。与当时 6 GB 可用内存无关。
- RPCS3 `rpcs3.cpp` 启动早期：`if (!SetProcessWorkingSetSize(GetCurrentProcess(), 2 GiB, 3 GiB)) report_fatal_error("Not enough memory for RPCS3 process.")`；失败即挂出模态框（即使带 `--headless`/`--decrypt` 也会在解析参数前挂起）。

**绕过（仅本机测试）**：
- 定位：`rpcs3.exe` RVA `0x80a767`（文件偏移 `0x809b67`）`call qword ptr [rip+0x2a6117b]`（IAT `SetProcessWorkingSetSize`）；随后 `test eax,eax; je fatal`。
- 补丁：6 字节 `ff157b11a602` → `b80100000090`（`mov eax,1; nop`），使后续判断走成功分支；**不修改任何模拟逻辑**。
- 脚本：`tools/rpcs3/make_sandbox_patch.py`（校验官方 sha256 后生成副本；默认输出 `work/rpcs3/rpcs3-v0.0.44-20769/rpcs3_sandbox_workaround.exe`）。
- 官方 `rpcs3.exe` 保持不变；该副本仅用于本机低完整性沙盒测试，**不应分发给最终用户**。正常桌面请使用官方 exe（用户旧日志即为官方 exe）。
- 说明：`--version`/`--help` 在 Windows GUI 子系统下会弹出版本对话框并阻塞（已验证 `--headless --version` 弹出 `RPCS3 0.0.44-20769-33afa21f Alpha` 消息框），自动化脚本不要依赖它们；以 `log/RPCS3.log` 首行为版本证据。

---

## 4. 无 GUI 启动参数（源码 + 实测）

源码基准：`RPCS3/rpcs3` commit `33afa21f`（与二进制同 commit）。关键点（`rpcs3/rpcs3.cpp`、`rpcs3/headless_application.cpp`）：

- `--no-gui <target>`：使用 GUI application 但隐藏主窗口（`SetShowGui(false)`），创建**游戏窗口**并用配置的 Vulkan 渲染；日志无 `GUI: Boot successful.`（该行仅在完整 GUI 启动时出现）。
- `--headless <target>`：强制 `headless_application`（`QCoreApplication`，无窗口）；启动时自动把不支持的设置改为 `Null`（本次日志：`The video renderer 'Vulkan' is currently not supported in headless mode and will therefore be set to 'Null'.`、`The music handler 'Qt' … set to 'Null'.`）；仅支持 Null 视频/Null 音乐，**无视频输出**，只适合逻辑回归/兼容性 smoke test。
- `--decrypt <path(s)>`：强制 headless；自动尝试无 KLIC → 运行中 key → appldr 密钥；`.BIN` 输出同目录同名 `.elf`（`.sprx` → `.prx`）；失败才交互输入 KLIC。本次 `EBOOT.BIN` 一次成功，无需 KLIC。
- 其他：`--config <path>`（仅 CLI boot 生效；不改变全局 `config/config.yml`）、`--fullscreen`（仅 `--no-gui`）、`--input-config <name>`、`--user-id`、`--installfw/--installpkg`、`--savestate` 等。无 `--help` 可用性（见第 3 节）。
- 启动方式：位置参数 `rpcs3.exe --no-gui "<ISO 或 目录>"`；`--headless` 同理。不能同时运行两个 RPCS3 实例（`RPCS3.buf` 单实例锁；GUI/headless 共用）。

---

## 5. 测试记录与时间线

### 5.1 旧环境官方 exe 的 GUI 运行（用户已有证据，2026-12-14，21 分钟）

来源：`<SM3E_FILES>/<path> `artifacts/logs/old_official_gui_20261214_RPCS3.log` 与 `.gz`；sha256 `1F2DE2FE…`）。该目录名为 0.0.40，但 root `rpcs3.exe` 实际已被自动更新为 `v0.0.44-20769-33afa21f`（`update_history.log`：`Updated from "0.0.40-19306" to "0.0.44-20769"`；`rpcs3_old/rpcs3.exe` 才是 0.0.40）。本次运行**使用官方原版 exe、完整 GUI、直接引导 ISO**（`Emulator::BootGame: … direct=1`）。

| 事件（emu 时间） | 证据 |
|---|---|
| 0:00:00（23:25:56） | 启动 GUI；`RPCS3 v0.0.44-20769-33afa21f Alpha | master`；`argc: 1` |
| 0:18:54.586 | 用户从 GUI 启动 ISO：`Emulator::BootGame: path='…Sengoku Musou 3 - Empires (Japan, Asia).iso'`；`Loading ISO`；`ISO: init: Set 'enc type': NONE` |
| 0:18:54.625 | `SYS: Title: 戦国無双３ Empires` / `Serial: BLJM60990` / `Localized Title: …`；`Cache: cache/BLJM60990/ppu-…-EBOOT.BIN/` |
| 0:18:56.680 | `RSX: Swapchain: present mode 0 in use.`（Vulkan 渲染链建立） |
| 0:18:57.287 | `GUI: Boot successful.` |
| 0:19:00.576–0:19:22.074 | PPU LLVM 编译 59 个模块（冷缓存） |
| 0:19:28.28–0:19:30.34 | SPU 函数生成（共 1915 条 `SPU: Building function`，含运行期） |
| 0:19:30.34 | 游戏 `cellSysutil: module_start`；RSX `Created context 0x55555555`（0:19:30.858） |
| 0:19:31.19–0:19:31.55 | `cellSysCacheMount("BLJM60990")`；`cellGameDataCheck` 找不到 `/dev_hdd0/game/BLJM60990`；trophy 提示框「トロフィー設定情報をロード中」 |
| 0:19:34.565 | 首个 RSX 程序编译成功（`Add program (vp id = 0, fp id = 1)`）；全程共 25 个 RSX program 编译成功 |
| 0:19:48.990 | 首个 `cellAtracXdec: _CellAdecCoreOpStartSeq`（ATRAC3+ BGM/语音开始；全程 26 次 start）；同一时刻磁盘上生成 `savedata/<SAVE_BACKUP>`（23:45:44） |
| 0:20:50–0:20:54 | `_libsail-control` / `_libsail-vdec_copy` 线程活动、ATRAC 启停——进入 cellSail 视频（开场/过场）播放序列 |
| 0:21:14.225 | 新一轮 ATRAC start（`KtslAt3Decoder`，48 kHz/2ch） |
| 0:21:17.594 | 用户按 `Alt+Return`（`gw_toggle_fullscreen`），切全屏独占 |
| 0:21:21.91–0:21:23.06 | 用户关闭游戏窗口：`cellSysutilUnregisterCallback`、`cellAudioPortStop/Quit`、`Closing game window`、`Objects cleared`、`Unloading ISO`、`Quit with main_window::closeEvent (autoexit=0)` |
| 0:21:45.578 | GUI 退出 |

- 从 BootGame 到退出约 **2 分 28 秒**；应用总运行约 21 分 45 秒；**无崩溃、无 fatal、正常关闭**。
- 错误统计（`·E` 共 1640 行）：`sys_fs_stat` ENOENT 1600（DLC `200.EDAT`~`…` 缺失、`/dev_hdd1` 初始缓存未建立等）、`SYS:` 29（`_sys_prx_get_module_id_by_name` UNKNOWN_MODULE ×1、`_sys_lwmutex_lock` ESRCH ×4 等）、`Trophy` 1（`TROPUSR.DAT` 复制失败）、其他 5。均为可忽略/已知 HLE 行为，未导致崩溃。
- 该日志证明：**官方 v0.0.44-20769 在正常桌面能启动 ISO 并进入开场/标题阶段（ATRAC BGM 与 cellSail 视频线程、存档已创建），稳定运行约 2.5 分钟后由用户正常关闭**；但旧日志没有截图，无法仅凭日志区分"标题画面 vs 开场影片"的精确画面。本次新测的窗口截图（5.4）补上了"进入游戏内 Load Save 菜单"的画面证据。

### 5.2 新环境 headless 基线（原始 ISO，冷缓存）

- 命令：`rpcs3_sandbox_workaround.exe --headless "<SM3E_FILES>/<path> Musou 3 - Empires (Japan, Asia).iso"`
- 输出：`artifacts/logs/baseline_headless_20261215_RPCS3.log`（3,622,325 B，40,460 行）+ `_metadata.json` + `_stdout/_stderr.txt`；截图：无（Null 渲染，无画面）。
- 时间：2026-12-15 00:26:04 启动；实际运行 **195.42 s**（脚本设定 180 s；`taskkill` 在低完整性令牌下被拒，`proc.wait(15)` 后 `TerminateProcess`，多 15 s；日志最后 emu 时间 0:03:10.494）。`stop_reason=duration`，`exit_code=1`（强制终止，非游戏崩溃）。

| 事件（emu 时间） | 证据 |
|---|---|
| 0:00:00.117 | `Emulator::BootGame: path='…iso'`；`Loading ISO` |
| 0:00:00.171 | `SYS: Title: 戦国無双３ Empires` / `Serial: BLJM60990` |
| 0:00:01.296–0:01:04.397 | PPU LLVM 编译 156 个模块（冷缓存；期间另有 SPRX 模块缓存生成） |
| 0:01:08.437 起 | SPU 函数生成，共 1705 条 `SPU: Building function` |
| 0:01:10.671 | 游戏主线程进入；12 条 `VM: Failed to lock sudo memory`（低完整性/HLE 内存锁定，非致命） |
| 0:01:11.14 | `cellSysCacheMount("BLJM60990")`；`cellAudioPortStart(portNum=0)`；`/dev_hdd1` 缓存被 `cellSysCacheClear` 后重建 |
| 0:01:13.687 | trophy 提示框「トロフィー設定情報をロード中」→「トロフィーデータをセットしています…」；0:01:15.972 `cellMsgDialogClose` |
| 0:01:16.06 | 创建 `KtslAt3Decoder` / `KtslStrDriver` / `KtslSeDriver` 线程；读取 `BGM/BGMLink.g1l`（379.77 MB）并批量写 `/dev_hdd1/1463_*` 缓存（最终 118 文件 / 26.3 MB） |
| 0:01:16.3 之后 | 日志仅剩周期 `PERF`/`PPU Syscall Usage Stats`；主线程 `sys_timer_usleep` 累计持续增长；无新错误 |
| 0:03:10.494 | 被强制停止（日志无退出记录） |

- 计数：`ppu_compile=156`、`spu_build=1705`、`rsx_program=0`（Null）、`·E=420`（400×`sys_fs_stat` ENOENT：DLC EDAT、/dev_hdd1 初始缺项；12×VM sudo mem；3×lwmutex ESRCH；2×Input null target；2×PPU per-instruction；1×PRX unknown module）、`·W=6759`。
- 结论：**headless 冷启动可稳定加载并运行至少 3 分钟，无崩溃/无 fatal**；hdd1 缓存与 PPU 缓存已生成，后续窗口运行因此显著加速。注意 headless 无视频输出，不能据此判断画面。

### 5.3 窗口化 Vulkan（默认 shader mode：预编译阻塞）

- 命令：`rpcs3_sandbox_workaround.exe --no-gui "<ISO>"`；配置：`config.baseline_active.yml`（`Shader Mode: Async Recompiler with Shader Interpreter`）。
- 输出：`artifacts/logs/baseline_window_20261215_RPCS3.log`（165,676 B）+ metadata；截图 17 张：`artifacts/screenshots/baseline_window_20261215_01_015s.png` … `_17_143s.png`。
- 时间线：00:30:35 启动；0:03.31 BootGame；0:03.40 Title/Serial；0:06.65 swapchain；窗口标题 `FPS: 105.92 | Vulkan | 0.0.44-20769 | 戦国無双３ Empires [BLJM60990]`；15 s 截图为游戏 Logo/启动背景 + RPCS3 叠加层 **"Precompiling shader interpreter variants. Please wait… Building base variant 64 of 6650"**；31 s→64，79 s→894，103 s→1204，135 s→1760（约 13–17 变体/s，**预计全量 7–8 分钟**）；150 s 处停止（实跑 152.77 s）。
- 原因（源码）：`VKGSRender::on_init()`（`Emu/RSX/VK/VKGSRender.cpp:1325-1378`）在 `boot_mode::application` 且 `shader_mode == async_with_interpreter || interpreter_only` 时调用 `preload_shaders()` → `shader_interpreter::preload()`（`VKShaderInterpreter.cpp:712`），生成 6650 个 interpreter base/派生变体；这是 RPCS3 0.0.44 的首启开销。旧日志未出现该阶段，可能与旧环境此前已有运行/缓存或当时配置差异有关（未完全定论；旧 `cache/BLJM60990/shaders_cache` 现存 12 raw + 25 pipeline 文件，来自 23:45–23:47 的旧运行）。
- 该次运行证明：Vulkan 游戏窗口、标题栏（FPS/Vulkan/版本/游戏名/ID）、游戏启动画面可正常渲染（Artwork + 「戦国無双」Logo），FPS ~100（预编译叠加层期间）；**未到达标题/菜单**。
- 另尝试把 `Shader Mode` 写成 `Async Recompiler`（无效枚举）：日志 `CFG: cfg::try_to_enum_value('Async Recompiler', 'Shader Mode'): invalid enum or integer`，自动回退到 `async_with_interpreter`，同样预编译（`baseline_window_async_20261215`，16 张截图，122.5 s，无新信息）。0.0.44 合法枚举名为：`Shader Interpreter only` / `Async Recompiler with Shader Interpreter` / `Async Recompiler (multi-threaded)` / `Legacy Recompiler (single-threaded)`（从 exe 字符串确认）。

### 5.4 窗口化 Vulkan（`Async Recompiler (multi-threaded)`：成功进入游戏内菜单）

- 命令：同上，配置 `config.visual_capture_asyncmt.yml`（当前 `config.yml`）；输出：`artifacts/logs/baseline_window_asyncmt_20261215_RPCS3.log`（2,263,558 B，27,892 行）+ metadata；截图 18 张：`artifacts/screenshots/baseline_window_asyncmt_20261215_01_010s.png` … `_18_095s.png`。
- 时间：00:36:00 启动；实跑 98.23 s（duration 95 s + 结束开销），`stop_reason=duration`，`exit_code=1`（TerminateProcess，非崩溃）；日志最后 emu 时间 0:01:36.633。

| 事件（emu 时间） | 证据 |
|---|---|
| 0:00:00.137 | `Emulator::BootGame: path='…iso'`；`Loading ISO` |
| 0:00:00.153 | `SYS: Title: 戦国無双３ Empires` / `Serial: BLJM60990` |
| 0:00:00.490 | `RSX: Swapchain: present mode 0 in use.` |
| 0:00:04.389 | `RSX: Created context 0x55555555`；`cellSysCacheMount`；`cellAudioPortStart` |
| 0:00:04.93 | trophy 提示框「トロフィー設定情報をロード中」；0:00:07.18 `cellMsgDialogClose` |
| 0:00:07.25 | `KtslAt3Decoder` 线程创建；0:00:08.18 起 3 个 RSX program 编译成功（`rsx_program_compiled=3`） |
| 0:00:10–0:00:15 | 窗口标题稳定显示 `FPS: 60.04 | Vulkan | 0.0.44-20769 | 戦国無双３ Empires [BLJM60990]`；截图 015 s 为黑底游戏内提示：**「このゲームはオートセーブに対応しています。オートセーブ中はHDDアクセスランプが点滅します。その間は電源を切らないでください」**（右下 ○ 确认图标） |
| 约 0:00:60–65 | 向窗口发送键盘序列（空格、z、x、c、v、a、s、d、w、Enter、Backspace）后，提示消失，进入 **Load Save** 画面（截图 065 s–095 s）：标题「Load Save」，存档 `セーブデータ01`，`Mon Dec 14 23:45:44 2026  2 MB`，`戦史演武 : 00`、`争覇演武 : 00`、`プレイ時間 : 0:00:06`，带「戦国無双3 Empires」存档图标 |
| 0:01:36.6 | 运行被停止；期间无崩溃、无 fatal；`·E=419`（400×sys_fs ENOENT DLC/缓存、12×VM sudo mem、3×lwmutex、2×Input、1×PRX、1×`_sys_prx…cellLibprof`），`·S=246`；`rsx_program_compiled=3`、`spu_build=1784` |

- 进入 Load Save 的存档时间（2026-12-14 23:45:44）与旧环境 `savedata/<SAVE_BACKUP>` 文件时间完全一致 → 游戏正确读取了复制过来的旧存档。截图为桌面实拍（含标题栏 FPS/Vulkan/版本/游戏名/ID，窗口 1280×720 带标题栏 1294×758）。
- 这证明：**v0.0.44-20769 下游戏已过 Logo/启动提示，进入可交互的游戏内存档菜单；Vulkan 渲染、日文字体/文本、音频初始化（cellAudioPortStart、Ktsl* 线程）、存档读取正常**。本次未测试战斗/新游戏/存盘写入/长时间稳定性；"Playable" 仍需更多验证。
- 输入备注：默认空 `input_configs/global/Default.yml` 下，单按 Enter 未确认 ○ 提示；上述键序列才生效。后续建议固定一份 keyboard pad 配置（`--input-config`）或使用手柄；自动化里应把"按键推进"做成可配置步骤。`--no-gui` 日志不含 `GUI: Boot successful.`（与 GUI 模式不同）；以窗口标题/截图+日志为准。

### 5.5 从解压目录启动（`work/extracted`）——未通过，原因已定位

- 命令：`rpcs3_sandbox_workaround.exe --headless <SM3E_ROOT>\work\extracted`（40 s 计划）。
- 结果：**4.51 s 即失败**，`exit_code=3221226505`（0xC0000409，fail-fast）；`stderr`：`RPCS3: Booting '…/work/extracted' failed! Reason: Invalid file or folder`；日志 `artifacts/logs/extracted_dir_headless_20261215_RPCS3.log`（8,087 B）：成功识别 `Title: 戦国無双３ Empires` / `Serial: BLJM60990` / `Category: DG` / `Version: APP_VER=01.00 VERSION=01.01`，`Load: is iso archive = 0 (m_path='…/extracted/PS3_GAME/USRDIR/EBOOT.BIN')`，随后 `Cannot find database config for: 'BLJM60990'`，引导失败。
- 原因：`work/extracted` 只有 `PS3_GAME/USRDIR` 的 EBOOT/BNS、PARAM.SFO、ICON0、PIC1，**缺少 disc 根的 `PS3_DISC.SFB`**（用 Bandizip 列 ISO 可见根目录有 `PS3_DISC.SFB` 1536 B，以及 `PS3_GAME/LICDIR/LIC.DAT`、`PS3_GAME/TROPDIR/NPWR02149_00/TROPHY.TRP`、`PS3LOGO.DAT`、`PIC0/2.PNG`、`USRDIR/BGM/BGMLink.g1l`、`USRDIR/movie/movie000.pam` 等）。RPCS3 源码 `Emu/System.cpp:3985` / `2207` / `4742`：从目录引导必须有合法 `PS3_DISC.SFB`（`IsValidSfb`）。因此**目录启动本身可行，但必须是完整 disc 根解包**（含 `PS3_DISC.SFB` 与全部被引导时访问的文件，尤其 BGM/movie）。
- 对后续汉化测试的含义：
  - 复测脚本 `tools/rpcs3/run_rpcs3_test.py` 已支持 ISO 与目录（目录需含 `PS3_GAME`，脚本会把 `…/PS3_GAME` 归一到其父目录），但本环境下**尚未验证**完整目录引导。
  - 端到端修改 BNS 验证建议：**复制原始 ISO 到 workspace（7.9 GB）→ 按 UDF extent 原位替换 6 字节（eqlen_poc 等价改动）**，直接用 `--headless` / `--no-gui` 指向 ISO 副本跑（不改原 ISO，也不需要完整重打包/完整解包）；或先完整解包 ISO 根（`PS3_DISC.SFB` + `PS3_GAME` 全量 + BGM/movie）再对目录跑。两者均在下一轮首项执行。

---

## 6. 兼容性等级对照

- 数据源：RPCS3 官方兼容性列表 API（`https://rpcs3.net/compatibility?api=v1&export`，2026-12-15 抓取，5,542,470 B，6,811 个 game_id；保存于 `work/rpcs3/_scratch/compat_export.json`；证据摘要 `artifacts/logs/compat_RPCS3_API_evidence.txt`）。网页版被 Cloudflare 403，API 可用。
- **BLJM60990（本作日版）未收录**：`?api=v1&g=BLJM60990` → `{"return_code": 1}`；导出表中 `BLJM60990`、`BLAS50364`、`BLJM60991` 均为 null。
- 标题搜索：`Sengoku Musou 3` → `BLJM60313 Sengoku Musou 3 Z`，**Ingame**，2026-09-21；`Sengoku Musou 3 Empires` 无精确结果，fuzzy 返回 `BLJM61307 Sengoku Musou 4 Empires`（Ingame，2017-02-27）；`Sengoku Musou` 列表中 `BLJM61092 Sengoku Musou 2 with Moushouden & Empires HD Version`（Ingame，2020-03-08）、`BLJM61144 Sengoku Musou 4`（Ingame，2017-12-22）、`BLJM61350 Sengoku Musou: Sanada Maru`（Ingame，2018-01-03）。同系列无 Playable 条目（除街机）。
- 对照结论：官方无该 SKU 的兼容性记录/测试日期；最近邻为 **Ingame**。本次实测在 v0.0.44-20769 下至少可进入游戏内 Load Save 菜单（无崩溃、Vulkan 正常、存档可读），**实测表现优于"未收录"的空白状态**；但未做完整流程/战斗/存档写入验证，故报告为"**可启动并进入游戏内菜单（基线达标）**"，不擅自标记为 Playable。建议后续把实测结果按 RPCS3 兼容性提交流程反馈（若需要）。

---

## 7. EBOOT 解密（--decrypt）

- 输入：`work/extracted/PS3_GAME/USRDIR/EBOOT.BIN` 的副本 `work/rpcs3/decrypted/EBOOT.BIN`（sha256 `85771649AD8BFB0119198ADC9FC127C169738BFED189A7E6192BBDD4079335D1`，8,579,992 B）。
- 命令：`rpcs3_sandbox_workaround.exe --decrypt work/rpcs3/decrypted/EBOOT.BIN`（`--mode decrypt` 亦可，见第 8 节）。
- 结果：**0.18 s 成功**，自动使用 appldr 密钥，无需 KLIC/交互；日志 `DECRYPT: Decrypted …/EBOOT.BIN -> …/EBOOT.elf`、`Finished decrypting all binaries.`、`SYS: Quitting headless application (force_quit=1)`。
- 产物：`work/rpcs3/decrypted/EBOOT.elf`；已复制 `work/extracted/PS3_GAME/USRDIR/EBOOT.elf`（同一 sha256）。大小 **8,577,560 B**，sha256 `20df4af49aee89e06a7ca1568857beff9182eed201d8168f00a960c80a64a637`；ELF64 big-endian，`e_machine=21`（EM_PPC64），entry `0x7e0bd8`，phoff 64，shoff 8,575,640。
- 证据日志：`artifacts/logs/rpcs3_decrypt_EBOOT_20261215.log`（早先直接运行）；`artifacts/logs/decrypt_ebooot_20261215_RPCS3.log` + `_metadata.json`（通过复测脚本 `--mode decrypt` 复跑验证，0.34 s，输出 sha256 一致）。
- 已通知 font-analyst；解密 ELF 供字库/映射分析使用。

---

## 8. 可重复执行的测试方法

工具（`tools/rpcs3/`）：

| 文件 | 用途 |
|---|---|
| `run_rpcs3_test.py` | 主复测脚本：ISO / 解包目录 / 解密 三种模式；自动轮转日志、记录里程碑（RPCS3 emu 时钟）、窗口标题与截图、输出 metadata JSON；低完整性沙盒下用 `--exe` 指定补丁副本 |
| `make_sandbox_patch.py` | 仅本机测试：由官方 exe 生成跳过 `SetProcessWorkingSetSize` 检查的副本（校验官方 sha256；不修改官方 exe） |
| `fetch_rpcs3_release.py` | 重新获取/校验官方 `v0.0.44-20769-33afa21f` 资产（GitHub API + sha256 校验） |
| `README.md` | 快速用法/排错（见文件） |

常用命令（工作区根目录执行；`<EXE>` 正常桌面用 `work\rpcs3\rpcs3-v0.0.44-20769\rpcs3.exe`，本沙盒用 `…\rpcs3_sandbox_workaround.exe`）：

```powershell
# 1) headless 启动回归（ISO 或完整解包 disc 根目录）
python tools\rpcs3\run_rpcs3_test.py "<SM3E_FILES>/<path> Musou 3 - Empires (Japan Asia)\Sengoku Musou 3 - Empires (Japan, Asia).iso" `
  --mode headless --duration 180 --exe "<EXE>" --outdir artifacts --tag my_headless_test

# 2) 窗口截图验证（到标题/菜单；当前 config.yml 已是 Async Recompiler (multi-threaded)）
python tools\rpcs3\run_rpcs3_test.py "<ISO 或 完整解包目录>" --mode window --duration 120 `
  --screenshot-start 10 --screenshot-interval 5 --exe "<EXE>" --outdir artifacts --tag my_window_test

# 3) 解密 EBOOT（输出同目录 .elf）
python tools\rpcs3\run_rpcs3_test.py work\extracted\PS3_GAME\USRDIR\EBOOT.BIN --mode decrypt --exe "<EXE>"

# 4) 修改版复测（下一轮）：把修改后的 ISO 副本 / 完整解包目录传入 --mode headless 或 window 即可
```

要点：
- 目录目标需含 `PS3_GAME`（脚本会把 `PS3_GAME` 归一到父目录）；**目录引导必须有合法 `PS3_DISC.SFB` 在 disc 根**（见 5.5）；`work/extracted` 目前不完整，不能直接用于目录引导。
- `--headless` 仅逻辑/日志；需要画面证据用 `--mode window`（Vulkan 窗口）并允许桌面短暂置顶（脚本用 `SetWindowPos TOPMOST` 截屏）。
- 若沿用默认 `Shader Mode: Async Recompiler with Shader Interpreter`（`config.baseline_active.yml`）：首次进入 Vulkan 会预编译 6650 个 interpreter 变体（本机约 7–8 分钟；可等它完成或改 `Async Recompiler (multi-threaded)`）；不要在 `config.yml` 写 `Async Recompiler`（非法枚举，会回退）。
- 需要按键推进时：默认空输入配置下本次用 `空格/z/x/c/v/a/s/d/w/Enter/Backspace` 序列生效；建议下一轮固定 `input_configs` + `--input-config`，并避免用 `Enter` 单键假设 ○。
- 日志在运行期间被 RPCS3 独占；脚本在进程结束（TerminateProcess）后解析并复制；不要并发启动两个 RPCS3（`RPCS3.buf` 单实例锁）。
- 所有写入均在 workspace（`work/rpcs3/`、`artifacts/`、`analysis/`、`tools/rpcs3/`）；`<SM3E_FILES>` 未改动。

---

## 9. 风险、限制与下一轮建议

1. **测试专用补丁**：本机全部成功运行（除旧日志）均使用 `rpcs3_sandbox_workaround.exe`（仅跳过 `SetProcessWorkingSetSize` 提示）。它不改变模拟逻辑，但严格来说不是官方二进制；交付/用户侧必须使用官方 `rpcs3.exe`（正常桌面已验证可运行，旧日志为证）。补丁副本不得分发。
2. **兼容性结论边界**：已证明"可启动 + 进入游戏内 Load Save 菜单 + 读取旧存档 + 日文渲染"；**未验证**：新游戏/战斗、存盘写入、长时稳定性、音频输出、DLC/网络、奖杯写入。RPCS3 兼容性库无 BLJM60990 条目，不能引用官方"Playable"结论。
3. **Shader Mode 差异**：旧配置默认 `Async Recompiler with Shader Interpreter` 在本次新环境中触发 6650 变体预编译（150 s 仅 1760），未能在时限内完成；成功进入菜单的 run 使用 `Async Recompiler (multi-threaded)`。旧日志显示用户旧环境默认模式下 0:18:57 引导成功、0:19:34 即有首个 RSX program，未出现该预编译（可能旧环境此前预热过缓存或配置差异）；后续需在用户桌面用官方 exe + 默认模式复核一次，确认是否仍需等待预编译。
4. **旧日志证明力**：旧日志是官方 exe + 完整 GUI + 21 分钟运行的真实记录，但没有截图，无法精确区分开场影片/标题画面；本次截图补足"进入菜单"，但**未截到标题画面本身**（在 Autosave 提示与 Load Save 之间被按键推进/切换）。如需标题截图，下一轮在 `Load Save` 前少按键、按 1 s 间隔连拍即可；或使用 5.4 的配置/流程复跑。
5. **时间/性能**：冷启动 PPU/SPU 编译在本机约 70 s（与其他 agent 并发、CPU 争用有关；旧日志同环境约 36 s）；headless 3 分钟日志 3.6 MB，窗口模式 2.3 MB；内存 headless ~0.5–1.0 GB、窗口 ~1.7–2.6 GB；14 GB 物理内存足够，但 12.8 GB 下不建议并行多个 RPCS3/重负载。
6. **目录引导与修改版 BNS**：`work/extracted` 不完整（缺 `PS3_DISC.SFB` 等），目录引导失败已定位；**修改版 BNS 的 RPCS3 实跑未做**。下一轮第一验证项：
   - 方案 A（推荐）：复制原始 ISO 到 workspace → 按 UDF extent 原位改 BNS 6 字节（`work/bns/repack/LINKDATA_PS3.BNS.eqlen_poc` 等价）→ `--headless`/`--no-gui` 指向 ISO 副本，核对 `Title/Serial`、`Boot successful`/窗口标题、`Load Save` 截图、无 fatal；再验证 `varlen_poc`（+8 字节）若需重排。
   - 方案 B：完整解包 ISO 根（`PS3_DISC.SFB` + `PS3_GAME` 全部文件含 BGM/movie）到 workspace → 替换 BNS → 脚本 `--mode headless`/`window` 指向该目录。
   - 任何情况下都不要改 `<SM3E_FILES>` 原始 ISO/模拟器；原 ISO 保持只读。
7. **低完整性环境**：本机 DSH 工具令牌无法 `taskkill`（Access denied）、`schtasks`/WMI 不可用；脚本用 `TerminateProcess` 结束进程，日志无正常退出尾部（旧日志有完整正常退出）。`--headless` 的 `VM: Failed to lock sudo memory` 与 `sys_fs_stat ENOENT` 属环境/HLE 已知噪声，非崩溃；若后续看到 `RPCS3: Fatal Error`，优先检查 `SetProcessWorkingSetSize`/令牌或 `log/RPCS3.log` 尾部。
8. **可复现性**：`work/rpcs3/_scratch/` 保留了探测/分析脚本与中间数据（`compat_export.json`、`release.json`、`commit.json`、日志分析等）；磁盘占用：RPCS3 环境约 1 GB 级（含固件 186 MB + 缓存 ~100 MB + hdd1 26 MB + 日志/截图 ~30 MB），未复制 ISO。无任何 `<SM3E_FILES>` 写入。

---

## 10. 证据文件清单

| 路径 | 内容 |
|---|---|
| `analysis/rpcs3_baseline.md` | 本报告 |
| `artifacts/logs/old_official_gui_20261214_RPCS3.log` / `.gz` | 旧环境官方 exe GUI 21 分钟运行原始日志（sha256 `1F2DE2FE…`） |
| `artifacts/logs/baseline_headless_20261215_RPCS3.log` + `_metadata.json` + `_stdout/_stderr.txt` | 新环境 headless 基线（195 s，冷缓存） |
| `artifacts/logs/baseline_window_20261215_RPCS3.log` + `_metadata.json` + 17 张 `artifacts/screenshots/baseline_window_20261215_*.png` | 默认 shader mode 窗口 run：启动画面 + 6650 变体预编译（未到菜单） |
| `artifacts/logs/baseline_window_async_20261215_*` + 16 张图 | 非法枚举 `Async Recompiler` 回退验证（与上类似，留作证据） |
| `artifacts/logs/baseline_window_asyncmt_20261215_RPCS3.log` + `_metadata.json` + 18 张 `artifacts/screenshots/baseline_window_asyncmt_20261215_*.png` | **成功 run**：15 s 游戏内 Autosave 提示、65–95 s Load Save 菜单（含旧存档信息）、FPS 60–78、无崩溃 |
| `artifacts/logs/rpcs3_decrypt_EBOOT_20261215.log`、`decrypt_ebooot_20261215_*` | EBOOT 解密日志与 metadata（EBOOT.elf sha256 20df4af4…） |
| `artifacts/logs/extracted_dir_headless_20261215_*` | 解包目录启动失败证据（缺 `PS3_DISC.SFB`，`Invalid file or folder`） |
| `artifacts/logs/compat_RPCS3_API_evidence.txt` | 兼容性 API 查询摘要 |
| `work/rpcs3/rpcs3-v0.0.44-20769/` | 独立便携环境（官方 exe + 测试补丁副本 + 固件 + 配置快照 + 解密 EBOOT.elf） |
| `work/rpcs3/decrypted/` | `EBOOT.BIN` 副本、`EBOOT.elf` |
| `work/extracted/PS3_GAME/USRDIR/EBOOT.elf` | 已复制给 font-analyst 的解密 ELF（同 sha256） |
| `tools/rpcs3/` | 复测脚本、沙盒补丁生成脚本、release 获取脚本、README |

---

## 11. 一句话给后续汉化测试

**v0.0.44-20769 的稳定基线已建立：官方/补丁副本均能引导原始 ISO；用 `--headless` 做逻辑回归、用 `--no-gui` + `Async Recompiler (multi-threaded)`（或等默认模式完成 6650 变体预编译）做画面验证；修改版 BNS 的第一项验证是把改动写进 workspace 内的 ISO 副本（或完整 disc 根解包，含 `PS3_DISC.SFB`）后用 `tools/rpcs3/run_rpcs3_test.py` 复跑。**

---

## Lead 整合补记（2026-12-15）

- 本报告结论采纳并写入 `docs/feasibility_report.md` §1/§2.2/§8：官方 v0.0.44-20769 基线、低完整性令牌诊断、`--headless` 195.4s、`--no-gui` + Async Recompiler (multi-threaded) 约 65s 进 Load Save、51 张截图、旧官方日志 21 分钟运行。
- R2 首项从“修改版 BNS 实跑”扩展为三个 P0：① **EBOOT UI 回封**（UI 文案位于 EBOOT.elf，初扫约 7,800 条 / 7.1 万字符，`%s/%d`、`[ss]`；完整 UI 汉化的关键）；② 修改版 BNS（eqlen/varlen）ISO 副本/完整解包实跑；③ 载体字库 `entry12_poc.bin` 写回 BNS 后的 RPCS3 截图验证。详见 `docs/next_round_plan.md`。
- 旧官方 exe 原始日志已由本任务复制到 `artifacts/logs/old_official_gui_20261214_RPCS3.log(.gz)`。
