# tools/bns — LINKDATA_PS3.BNS 解析 / 文本抽取 / 回写 PoC

针对 PS3《战国无双3 帝国》（Sengoku Musou 3 Empires）的 `LINKDATA_PS3.BNS`。
格式与验证见 `analysis/archive_structure.md`；文本盘点见 `analysis/text_inventory.md`。

## 环境
- Python 3.12（仅标准库；`bns_text.py` 抽取不需要 numpy）。Windows 控制台建议 `set PYTHONIOENCODING=utf-8`。
- 所有脚本只读原始 BNS/ISO；PoC 只写 `work/bns/` 下的副本。

## 脚本

### `bns_common.py`
最小 TOC 解析库：`parse_toc(path)`、`read_entry`。
```python
import sys; sys.path.insert(0, r"...\tools\bns")
from bns_common import parse_toc
toc = parse_toc(r"...\LINKDATA_PS3.BNS")
print(toc["count"], toc["entries"][10])   # 2002, {'offset': 0x210800, 'size': 0x27fa, ...}
```

### `bns_text.py` — 文本抽取 + 字符集 + 样本
```powershell
python tools/bns/bns_text.py extract work/extracted/PS3_GAME/USRDIR/LINKDATA_PS3.BNS work/bns
```
输出（`work/bns/`）：
- `text_inventory.jsonl`：每条 `{entry, path, category, sub, abs_offset, rel_offset, byte_len, char_len, text, flags...}`；
- `text_inventory.csv`：同内容 CSV（text 为 JSON 字符串，便于 Excel/脚本）；
- `text_stats.json` / `category_summary.json`：类别/占位/总量统计；
- `charset_stats.json`、`charset_chars.tsv`、`charset_kanji.txt`、`charset_hiragana.txt`、`charset_katakana.txt`、`charset_ascii.txt`、`charset_fullwidth.txt`、`charset_other.txt`；
- `samples/<category>.txt`：每类去重前 25 条样本（含 entry/path/abs/字节数）。

解析规则（详见 docstring）：
- 通用容器/文本包：`u32 count; count×{u32 rel_off, u32 size} ; NUL 结尾 cp932 串`；递归；首项 `rel_off==4+8*count`；叶子截到首个 NUL。
- 特殊：`size` 字段在 entry 8 / 事件脚本（1594–2001）为“逻辑长度”= 字节数+1+`#LF`；其余为字节数+1。
- ruby 包（1466–1494）：`count; 2*count u32 未知; count 条 NUL 串`；串内含 `#reading#kanji#`。
- inline：1050–1435 二进制脚本里未被文本包覆盖的 cp932 串（武器名/物品名/规则提示）。
- 跳过：0、2、12、13–815（LZP2）、1461（RIFF）、1463（WBH）——这些不产出文本。

### `bns_stats.py` — 分流统计 + 译量估算 + entry 类型表
```powershell
python tools/bns/bns_stats.py work/bns work/extracted/PS3_GAME/USRDIR/LINKDATA_PS3.BNS
```
输出 `work/bns/routing_analysis.json`（clean / simple_stripped / complex_inline、真实待译量、各类别）、`work/bns/entry_map.csv`（2002 条类型/文本数/类别）。

### `bns_repack_poc.py` — 修改与重打包 PoC
```powershell
python tools/bns/bns_repack_poc.py work/extracted/PS3_GAME/USRDIR/LINKDATA_PS3.BNS work/bns
```
- A：entry 10 rec0「大坂城」→「大阪城」（等长 6 字节原位替换，绝对偏移 `0x2109B0`；仅 `0x2109B3` 的 E2→E3 不同）→ `work/bns/repack/LINKDATA_PS3.BNS.eqlen_poc`；
- B：entry 10 rec0 追加「（増補）」+8 字节，重建该 entry 并把 2002 条重新 0x800 对齐、重写 TOC → `work/bns/repack/LINKDATA_PS3.BNS.varlen_poc`；
- 自动验证：TOC、逐条字节/抽取字符串对比、原文件 SHA-256 不变；结果写 `work/bns/repack_poc.json`。运行约 30–40 秒，需约 5.5 GB 空闲磁盘（两份 2.6 GB 副本）。

## 关键格式速查
```
BNS header (BE): u32 0x00019DAD, u32 count(2002), u32 block(0x800), u32 0
TOC @0x10:       count × {u32 block_offset, u32 size}; offset = block_offset * 0x800
data @0x4000
文本包:          u32 count; count × {u32 rel_off, u32 len}; NUL-terminated cp932 text
                 首项 rel_off == 4 + 8*count
entry 8/事件:    len = byte_len + 1 + count('\n')   (逻辑长度)
ruby (1466-1494): u32 count; 2*count × u32 unknown; count × NUL-terminated ruby strings
inline strings:  脚本内 NUL 结尾 cp932 串，前后可能有 \x0c \x0f \x0c\x12 \x10 等控制字节
```

## 常用类别（categories）
`character_bio`(678) / `battlefield_lore`(28) / `chapter_intro`(30) / `event_script`(408 脚本, 3,379 串) /
`character_quotes`(2,394) / `character_quotes_b`(4,260) / `battle_situation_quotes`(776 非空) /
`character_banter`(968, 含占位) / `stage_script`(56 脚本, 1,263 串) / `stage_rules_inline`(38 唯一) /
`battle_system_messages`(128) / `mission_rule_messages`(6 唯一) / `ruby_text`(293) /
`weapon_names_inline`(88 唯一) / `weapon_script`(2 唯一) / `reward_script`(4 唯一) / `reward_items_inline`(4 唯一) /
`voice_cue_table`(1,081 纯占位，不译)

## 限制 / 注意
- 未覆盖 LZP2/H0002/WBH/EBOOT；菜单/UI 标签不在本清单（见 `analysis/text_inventory.md` §8）。
- 事件/8 的逻辑长度、inline 脚本引用、ruby 头字段尚未完全逆向；正式回写工具需按类型处理并做游戏内验证。
- 重排 PoC 会丢弃 gap/tail 过期副本（当前判断其非有效数据）；若游戏实测依赖，需改用保留 gap 或追加式方案。
