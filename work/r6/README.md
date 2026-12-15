# work/r6 — 0.5-fix（变体 U）构建与 R6 数据

只含 0.5-fix 脚本/文本/记录；不含 ELF/BIN/ISO/截图/日志（留原工作区，含二进制/游戏画面/个人路径）。

| 文件 | 说明 |
|---|---|
| `build_u.py` | 原版 ELF + `ui_new_strings` + `overrides`/fit → `variantU.elf`；期望 `unfit_unresolved=0`、`orig_mismatch=0` |
| `fitlib.py` / `shorten_lib.py` | 原位 fit 编码器（ASCII 1B）+ token/PUA/字节校验；读 `work/r5/char_mapping_v2.json`、`font_codes.json` |
| `overrides.py` | 325 条人工压缩译文 |
| `unfit349.jsonl` | 349 条超长记录 |
| `variantU_fit349.json` | 349 条最终写入记录（override/auto、文本/字节/长度） |
| `variantU_build.json` | 构建统计（325/24/2866/2699/0/0；U ELF SHA） |
| `variantU_fakeself.json` | fake SELF 校验记录（原工作区副本，已脱敏） |
| `build_0.5fix.py` | 组装 0.5-fix 文件夹 + ISO（需 0.5 base；见 BUILD.md） |
| `build_0.5-fix.json` | 最终构建/哈希/ISO diff 记录（副本） |
| `t_and_u_preserved_hashes.json` | T/U ELF/BIN 哈希（证明 T 未覆盖） |
| `unfit_report.txt` | 349 条人读清单 |
| `try_shorten.py` / `gen_shorten.py` | 早期自动压缩实验（历史参考；以 `overrides.py` 为准） |
| `audit_tokens.py` / `audit_len.py` | 审计辅助 |
| `hold_keys.py` | RPCS3 窗口长按按键（测试）；依赖 `tools/rpcs3/run_rpcs3_test.py`、`work/r4/send_keys.py` |

## 构建

```powershell
$env:SM3E_ROOT = (Get-Location).Path
$env:SM3E_ORIG_ELF = "$env:SM3E_ROOT\work\extracted\PS3_GAME\USRDIR\EBOOT.elf"
python work/r6/build_u.py
python tools/r5/eboot_ui_apply.py fakeself --elf work/r6/variantU.elf --out work/r6/variantU.BIN
```

期望：U ELF `0344af04e3bb9f8495e3cd0c1bdb49d3e82a9370deb402b60539dca35b2b9add`；U BIN `32eb0c2f8454606dac183985838128ed73ce59e5db92411d447241a6615e8969`。

## 注意

- **不要**用 0.5 的 `eboot_ui_apply.py build`（新布局）重建可玩 EBOOT。
- T 与 0.5 保留对照，不要覆盖。
- 修改 `overrides.py` 后必须重跑 `build_u.py`（`unfit_unresolved=0`）并按 MEMO 测试。
- 详见 [docs/BUILD.md](../../docs/BUILD.md)、[docs/R6_ROOT_CAUSE.md](../../docs/R6_ROOT_CAUSE.md)。
