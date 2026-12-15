# R4 P0-2：BNS 文本包树结构回写与边界分析报告

> 任务：`task-8`（R4 P0-2，执行者 r4-bns-layout）
> 工作区：`<SM3E_ROOT>`
> 输入（只读）：`work/extracted/PS3_GAME/USRDIR/LINKDATA_PS3.BNS`（2,611,531,776 B，SHA-256 `ea5255667234399b4f403a39b5f2f8c166f30a1c7e616cb4e58584566aec4730`，本轮复核未变）
> 产出：`tools/r4/bns_tree.py`、本报告、`work/r4/tree_roundtrip.json`、`work/r4/bns_structure_matrix.json`、`work/r4/root_build_verification.json`、`work/r4/tree_coverage.json`、`work/r4/samples/`
> 约束遵守：未改原 BNS/ISO；未调用 MT；未跑 RPCS3；写操作仅 `work/r4/`、`tools/r4/`。

---

## 1. 结论摘要（先看这里）

1. **630 个含文本条目全部可解析并逐字节 roundtrip**：601 个顶层 container + 29 个 ruby pack；`tools/r4/bns_tree.py` 原样 `parse → serialize` **630/630 逐字节一致**（合计 5,349,442 B，差异 0 字节）。
2. **1050–1435 脚本条目里不存在“藏在二进制里的文本”**：全部 1,196 个 `*_inline` 文本出现（inventory 的 `["inline",k]` 行）**100% 位于文本包叶子内**（带 `\x0c\x0f`/`\x0c\x12`/`\x10` 的 NUL 终止字符串），**0 个位于二进制叶子**。文本包是顶层 container 的直接子块（路径 `(1,)`/`(2,)`/`(3,)`，叶子路径深度 2），**不是嵌在二进制里**。二进制子块 raw 原样保留时，文本包**可以安全变长重建**；脚本内 181 个带偏移表的二进制叶子均为**自相对偏移表**（`count; offsets[0]==4+4*count`，单调、界内，0 异常），不依赖文本包位置。
   - 保守方案（root 当前构建采用）：inline 等长原位替换（1,070 行全部成功：670 精确等长 + 400 用全角空格补齐，0 跳过），文本包变长。**结构上安全**。
   - 进一步：inline 变长在结构上同样安全（它就在文本包叶子里，可用 `patches` 重建）；但受 UI 换行/显示宽度等游戏侧因素约束，本轮不必用。
3. **ruby（1466–1494）保留原样安全**。29 条 ruby 的 `2*count` 个 u32 是 `count` 个**递增不重叠区间对 `(a,b)`**（全部 `a<b`、`b[k]<=a[k+1]`；`1490–1494` 的单个全角空格均为 `(300,600)`；全局范围 24–3750）。**29/29 条的 `max(int) > 条目自身长度`**（如 1466：2190 > 52；1467：2958 > 727；1490：600 > 15），因此它们**不是**指向本条 entry 字符串区的本地偏移/长度，也不是字符串字节长度；目标在条目之外（外部读音/语音/索引表，具体表未定位）。**头部可按字节原样保留**，字符串不动则零风险；即使将来 ruby 正文变长重排，头部也无需随字符串长度改动（只需 count 不变）。
4. **entry 8 与 events（1594–2001）逻辑长度公式确认**：`size_field = len(cp932字节) + 1 + count('\n')`（每个 LF 计 2 次）。全量 2,453 个 logical 叶子：`sum(declared) - sum(physical) = 242,825 - 239,004 = 3,821 = sum(#LF)`，0 例外。NUL 后多出的 `#LF` 字节**不是额外数据**，而是**下一个叶子/下一个兄弟块/尾部填充的起始字节被重复计数**（`declared_size` 越过了 NUL）；物理布局始终是 `raw + NUL`。246 个 logical 叶子的 declared 区间越过父 container 末尾（最多越到后续 padding/兄弟块/entry 末尾之外），同样不算错。
5. **结构边界干净**：801 个 gap（1,610 B）+ 362 个 trailing（804 B）**全部为 0x00**；575 个 container 用 4 字节对齐（子块起点/末尾 4 对齐、gap 为最小补零），1,379 个紧排无 padding；39 个空槽（entry 5：25；entry 8：14，位于 99052）；42 个空串（全在 entry 1047，每条记录的最后一个槽 `size=1` 仅 NUL）；无重叠、无非零 gap/trailing、无未知尾部数据。
6. **全量变长回写总量（已与 root 构建互验）**：
   - 编码后行级字节净变化 **−85,274 B**（文本包 12,331 行；inline 1,070 行等长、净 0；ruby 0 行）。
   - 归档重排后实际使用 **2,611,425,280 B（`0x9BA73000`）**；原文件 2,611,531,776 B（`0x9BA8D000`）→ **净减少 106,496 B（0x1A000 = 26 块）**，其中条目字节 −85,274、块对齐填充 −21,222。
   - **新数据完全放得进原大小**：`LINKDATA_PS3.BNS.full` 被 root 补零到原大小，尾部 spare **106,496 B**（`0x9BA73000..0x9BA8D000` 全 0）；因此 **ISO 可原位替换、无需改文件大小/UDF 扇区分配**。
   - 用 `work/r4/analysis.json` 的 `elen` 估算 `sum(entry_deltas) = −87,947`，与编码后 −85,274 相差 +2,673（ASCII 全角化 2B、控制字符 1B 等）；**块对齐后的总用量两者完全一致：−106,496 B**，总大小估算对编码细节不敏感。
7. **对 root 当前构建（`work/r4/LINKDATA_PS3.BNS.full`，SHA-256 `6d9433dd…`）的独立复核**：
   - 内容层：600 个重建条目中 **0 个叶子/二进制内容不一致**（逐一对比全部 text 叶子 raw 与 binary raw）；未改条目（除 entry 12）**逐字节相同**；TOC 2002 条、偏移严格按 `0x4000 + Σalign0x800(size)`；entry 12 与 `entry12_full.bin` 逐字节一致；尾部 106,496 B 全 0。
   - 唯一差异是 **padding 策略**：root 的 builder 保留每个子块后原有的 gap 字节长度，而文本包变长量不总是 4 的倍数，导致 376/600 个条目的新长度比“最小 4 对齐”多 1–3 B（合计 132 B）、574 个重建 padded container 中有 445 个子块起点不再 4 对齐、213 个 trailing 非最小。**块级布局与总大小不受影响**（两者都是 −106,496）。游戏按表读取 offsets，预计无功能影响；若想保持原始“4 对齐”不变量，可用 `bns_tree.serialize`（最小 4 对齐重算，见 §7）。
8. **未覆盖/未翻译**：33 个隐藏控制叶子不在 inventory（1045：16、1047：17）→ 保持原文；42 个空串、25+14 个空槽不参与翻译但必须原样保留（本树会保留）。`1046` 与 29 条 ruby 无译文变化，构建时原样复制。

---

## 2. 解析/序列化模型（已全量验证）

### 2.1 节点类型

| 节点 | 结构 | 物理长度 | 父表 `size` |
|---|---|---|---|
| `container` | `u32 count; count×{u32 rel_off,u32 size}; payload`；`rel_off` 相对本容器起点；首项 `== 4+8*count` | 见 §2.2 | = 物理长度 |
| `text` 叶子 | NUL 终止 cp932 字符串；允许格式控制字节（`\x0c\x0f\x10\x12` 等）；原始串可含 `\n` | `len(raw)+1` | 普通包：`len+1`；logical 包：`len+1+#LF`（entry 8、1594–2001） |
| `binary` 叶子 | 任意二进制（脚本/表/数据） | 原样 `len(raw)` | = 物理长度 |
| `empty` 槽 | `size==0`，不占字节，`off` 为当前位置 | 0 | 0 |
| `ruby` pack | `u32 count; 2*count×u32; count×NUL 串` | 整条 entry | —（顶层 entry） |

- 文本/二进制/容器判定：先尝试 container（`count∈[1,5000]`、首项 `==4+8c`、off 非降、不越界）；否则按 NUL 与 size 公式判文本叶子；否则 binary。**关键**：必须校验 `size ∈ {len+1, len+1+#LF}`，否则会把以 `9G\0`、`\0` 等开头的二进制误判为文本（开发中踩过：entry 1594 的 `binary[0]` 以 `"9G\0"` 开头）。
- logical 判定是**逐叶子**的：`size == len+1+#LF` 且 `#LF>0` 才是 logical；`#LF==0` 时两种公式相同。事件标题叶子/无换行台词为物理等价。**不存在“非 logical 包却用逻辑长度”或反过来的情况**。

### 2.2 padding 规则

- 每个 container 记录 `align ∈ {0,4}`（从原始数据推断并在严格模式下校验）：
  - `align=4`：header 后每个**非空**子块起点 4 对齐，子块结束后补 0 到下一个 4 对齐；末尾也补 0 到 4 对齐（空槽放在当前对齐位置，不推进）。原始 575 个。
  - `align=0`：子块紧排（无 gap/trailing）。原始 1,379 个。
- 实测：**全部 gap/trailing 字节 = 0x00**，无其它填充值；共 801 个 gap（1,610 B）+ 362 个 trailing（804 B），其余容器无 padding。`align=4` 的原始 gap 长度全部等于“到下一 4 对齐的最小补零”，严格模式逐项校验通过。
- `bns_tree.serialize` 对 `align=4` 容器在子块长度变化后**重新计算最小 4 对齐 padding**，对 `align=0` 保持紧排 → 原样 roundtrip 精确，变长重建保持原始对齐不变量。

### 2.3 API（`tools/r4/bns_tree.py`）

```python
import sys; sys.path.insert(0, r"<root>\tools\r4")
import bns_tree as T

toc  = T.parse_toc(bns_path)
data = T.read_entry(bns_path, toc["entries"][10])
tree = T.load_entry(data, 10)                 # 自动识别 container / ruby；strict=True 校验原始对齐
leaves, nodes = T.index_leaves(tree)          # LeafInfo: kind, path, rel, span, raw, text, logical
new = T.serialize(tree)                       # 原样逐字节还原
new = T.serialize(tree, edits={path_or_rel: "新文本"})        # 整叶替换（变长）
new = T.serialize(tree, patches=[(rel, old_len, b"新字节")])   # 叶内子串替换（rel 用 inventory 的 rel_offset；可等长/变长）
new = T.apply_inline_patches(data, [(rel, old_len, b"等长字节")])  # 纯字节级等长原位，不改任何 offset
```

- `path` = 从 entry 根开始各层容器子块下标（inventory 非 inline 行的 `path` 可直接用；如 entry 9 第 5 条 `(5,)`、entry 8 第 3 记录第 7 条 `(3,7)`、事件 1594 第 2 行 `(2,2)`、entry 5 `(章,子块,0)`、1045 `(4,人物,0)`）。
- `edits` 也可用整数 key（= 原 entry 相对偏移 `rel`，即 inventory `rel_offset`；对 ruby 用 `("ruby", i)` 或 rel）。
- `patches` 的 `rel` 是**原始 entry 相对偏移**（inventory `rel_offset`），必须落在某个文本叶子的 raw 区间内；按原偏移一次性解析再重建，所以同一叶内多处 patch 不会因前面变长而错位。**1050–1435 的 inline 行可直接用 patches 变长重建**（已验证，见 §5）。
- `load_entry(..., strict=False)`：可解析“长度变了但保留旧 gap 长度”的重建归档（如 root 当前 builder 的输出）用于复核；`strict=True` 要求原始最小 4 对齐（用于原始归档与 `bns_tree` 自己的输出）。
- CLI：`roundtrip`（全量逐字节验证）、`info`（结构摘要）、`selfcheck`（小规模变长重建 + 样例写 `work/r4/samples/`）。

---

## 3. 结构矩阵

### 3.1 总量（630 条，原始 5,349,442 B）

| 指标 | 数值 |
|---|---:|
| 含文本条目 | 630（601 container + 29 ruby） |
| 顶层 container align | 4：559；0：42（entry 5/9/10 + 39 个 reward_script） |
| container 总数 | 1,954（depth 0：601；depth 1：1,252；depth 2：101；嵌套最深 2 层容器 / 叶子路径深度 3，仅 entry 5、1045） |
| padded / contiguous container | 575 / 1,379 |
| text 叶子 | 15,951（raw 字节 877,603；logical 2,453；物理 13,498） |
| binary 叶子 | 809（4,285,018 B；全部 raw 保留） |
| empty 槽（size=0） | 39（entry 5：25；entry 8：14） |
| 空串（size=1，仅 NUL） | 42（全在 entry 1047） |
| ruby 串 | 298（29 条；每条 1–23 串，见 §4.3） |
| gap / trailing | 801 gap（1,610 B）+ 362 trailing（804 B），全部 0x00 |

### 3.2 顶层形状（按 entry 组）

| entry 组 | 条数 | 顶层结构（子块 kind 序列） | align | 说明 |
|---|---:|---|---|---|
| 1594–2001 events | 408 | `[binary, container, container]` | 4 | `[0]` 剧本二进制；`[1]` 标题包（1 串）；`[2]` 台词包（2–24 串，logical） |
| 1050–1058 mission/stage | 9 | `[binary, container, container, container]` | 4 | `[0]` 脚本二进制；`[1]` 主文本包（含隐藏控制叶子）；`[2]`/`[3]` 小文本包（1 串或若干） |
| 1059–1113 stage_script | 55 | 同上 | 4 | `[1]` 规则消息/控制叶；`[2]` 台词；`[3]` 1 串 |
| 1315–1358 weapon_script | 44 | `[binary, container, binary]` | 4 | `[1]` 文本包 9 串：3×`武器を獲得` + 6×`レア武器\x0c\x12「…」\x10を獲得`（控制叶） |
| 1359–1361 reward inline | 3 | `[binary, container, binary]` | 4 | `[1]` 文本包 3 串：`\x0c\x12玉鋼\x10を獲得` 等（控制叶）；inline-only 条目 |
| 1362–1435 reward_script | 74 | `[binary, container, binary]` | 4:35 / 0:39 | `[1]` 文本包 3–4 串（`武器/防具を獲得` 等）；无控制叶 |
| 1045 | 1 | `[container×6]` | 4 | sec0(59)/1(11)/2(20)/3(34)/5(20) 消息包；sec4 = 71×60 人物台词（depth 3 叶子） |
| 1046 | 1 | `[container×2]` | 4 | 881 条 cue 字符串 + 200 条记录；无译文变化 |
| 1047 | 1 | `[container×42]` | 4 | 41×19 + 1×56 槽位；42 个空串（每记录末槽）；53 个控制叶（36 个 `\x0c/\x10` 可提取 + 17 个隐藏） |
| 1048 | 1 | `[container×1]` | 4 | 968 条战斗互动台词 |
| 5 | 1 | `[container×15]` | 0 | 15 章 × 10 子块（6 二进制 + 2 单串文本包 + 2 空槽）；叶子路径深度 3 |
| 8 | 1 | `[container×40, empty, container×15, empty×13, container×2]` | 4 | 71 对：57 记录 ×42 串 + 14 空槽（off=99052） |
| 9 | 1 | `[text×678]` | 0 | 平铺文本包 |
| 10 | 1 | `[text×28]` | 0 | 平铺文本包 |
| 1466–1494 ruby | 29 | ruby pack（非 container） | — | 见 §4.3 |

### 3.3 按类别（注意 1045/1050–1113 等条目可同时属于两类）

| category | entries | orig bytes | text 叶子 | logical | binary 叶/字节 |
|---|---:|---:|---:|---:|---:|
| chapter_intro (5) | 1 | 1,526,572 | 30 | 0 | 95 / 1,523,684 |
| character_quotes (8) | 1 | 102,440 | 2,394 | 158 | 0 |
| character_bio (9) | 1 | 155,440 | 678 | 0 | 0 |
| battlefield_lore (10) | 1 | 10,234 | 28 | 0 | 0 |
| battle_system_messages / character_quotes_b (1045) | 1 | 158,248 | 4,404 | 0 | 0 |
| voice_cue_table (1046) | 1 | 106,308 | 1,081 | 0 | 0 |
| battle_situation_quotes (1047) | 1 | 75,760 | 835 | 0 | 0 |
| character_banter (1048) | 1 | 32,332 | 968 | 0 | 0 |
| mission_rule_messages (1050–1058) | 8 | 4,184 | 50 | 0 | 8 / 1,992 |
| stage_script (1055,1059–1113) | 56 | 157,808 | 1,444 | 0 | 56 / 81,592 |
| stage_rules_inline (60 条) | 60 | 161,400 | 1,482 | 0 | 60 / 83,568 |
| weapon_script (1315–1358) | 44 | 101,024 | 390 | 0 | 88 / 86,702 |
| weapon_names_inline (43 条) | 43 | 100,020 | 387 | 0 | 86 / 85,828 |
| reward_script (1362–1435) | 74 | 89,364 | 261 | 0 | 148 / 79,574 |
| reward_items_inline (1359–1361) | 3 | 2,944 | 9 | 0 | 6 / 2,622 |
| ruby_text (1466–1494) | 29 | 15,424 | 0（298 串） | 0 | 0 |
| event_script (1594–2001) | 408 | 2,811,360 | 3,379 | 2,295 | 408 / 2,508,852 |

> 逐 entry 的完整矩阵见 `work/r4/bns_structure_matrix.json`（entry、offset、size、top_kind、top_align、top_kids、containers、max_depth、text/logical/binary/empty 计数、ruby header ints 等）。

---

## 4. 重点问题

### 4.1 1050–1435 脚本条目：文本包位置与变长安全性

- 该区间含文本的条目共 **185 条**（1050–1058 = 9、1059–1113 = 55、1315–1358 = 44、1359–1361 = 3、1362–1435 = 74）。**1114–1314 的 201 条是无文本二进制关卡数据，不属于 630 条**，不在本树解析/重建范围。
- **文本包位置**：全部是**顶层 container 的直接子块**，不是嵌套在二进制内部；所有 text 叶子路径深度均为 2（`(p,)` 容器 → `(p,k)` 叶子），无更深嵌套。
  - 64 条（1050–1113）：3 个文本包路径 `(1,)`、`(2,)`、`(3,)`；`[0]` 为脚本二进制。
  - 121 条（1315–1435）：1 个文本包路径 `(1,)`；`[0]`、`[2]` 为二进制。
- **二进制内部引用**：按 4 字节对齐扫描 1050–1435 的全部 binary 叶子：
  - 185 条文本脚本条目内共 306 个 binary 叶子：其中 181 个以 `u32 count; count×u32 offsets` 开头，且 `offsets[0] == 4+4*count`、offsets 单调不降、末项 ≤ 叶子长度 → **自相对偏移表**（0 异常，`bad_bin=[]`）；其余 125 个无此表（纯字节码/其它结构；若连同 1114–1314 的 201 条无文本条目则共 929 个无此表）。
  - 二进制内部值是否引用顶层文本包相对偏移：对所有 binary 叶子扫描 4 字节对齐 u32 是否等于同 entry 任一文本包 rel：仅 1 处命中：entry 1090 binary `(0,)` 偏移 516/640/704 处值为 1280 = 文本包 `(2,)` 的 rel。**判定为巧合**：相邻同族 entry 1089（文本包 rel=1288/1600/2712）的 binary 中同样出现 4 次 1280、1091（rel=1172/1452/2316）出现 1 次 → 1280 是脚本内常量/ID，而非指向文本包的指针。
  - 结论：**保留 binary 叶子 raw 时，文本包变长只改变父表 offsets 和后续兄弟的起点**（由父 container 重新计算），不影响二进制内部相对偏移；未发现二进制内指向文本包的绝对/相对引用。
- **建议**：
  1. **文本包可安全变长重建**（任何叶子变长/变短/增删 LF；1050–1435 均为非 logical 包，`size=len+1`）。
  2. 二进制叶子始终 raw 保留（`bns_tree` 没有修改 binary 的 API；`edits` 只接受文本叶子）。
  3. inline：保守做法（root 当前）等长原位替换；进一步可用 `patches` 在叶内变长重建（结构安全，但显示宽度/换行需运行时验证）。
  4. 若保持原始 4 字节对齐风格，用 `bns_tree.serialize` 重算最小 padding（见 §6.3 与 root builder 的差异说明）。

### 4.2 inline 边界（1196 行全部落在文本包控制叶内）

- `work/bns/text_inventory.jsonl` 中 `path[0]=="inline"` 的行共 **1,196 行**（`stage_rules_inline`、`weapon_names_inline`、`reward_items_inline`；其中 1,070 行有译文变化），全部位于 1050–1435：
  - 1,196/1,196 行的 `[rel, rel+byte_len)` 落在某个 **text 叶子**的 raw 内，且原字节 == `text.encode('cp932')`（0 例外）；**0 行在 binary 叶子内**。
- 这些文本叶子含 `\x0f` 或 `\x12` 控制字节（`bns_text.is_text_bytes` 的 `ALLOW_CTRL` 不含它们），所以 `walk` 跳过、`find_inline_strings` 把它们拆成了 `inline` 行：
  - 例 1050：文本包 `(1,)` 叶子 `(1,2)` = `0004\x0c\x0f味方\x10本陣の陥落により、敗北！` → inline 行 `味方`（rel 652）、`本陣の陥落により、敗北！`（rel 657）。
  - 例 1315：`(1,3)` = `レア武器\x0c\x12「炎槍素戔嗚」\x10を獲得` → inline 行 `レア武器` / `「…」` / `を獲得` 三行；`(1,6)` 等同理。
  - 例 1359：`(1,0)` = `\x0c\x12玉鋼\x10を獲得` → `玉鋼` / `を獲得`。
- 计数：全量 799 个含控制字节的 text 叶子（排除 `\t\n\r`）：**495 个含 `\x0f/\x12`**（walk 看不到；其中 462 个被 1,196 个 inline 行覆盖，33 个无任何 inventory 行：1045 16 个、1047 17 个）；另 304 个只含 `\x0c/\x10`（被 walk 当普通文本行提取，例如 1047 的 36 个、1045 的 5 个、1050–1113 的 263 个）。
- **风险/建议**：
  - 等长替换：可直接 `apply_inline_patches(data, patches)` 原位改字节，**不改变任何 offset/长度**，最保守；root 当前正是先把 inline 等长 patch 进 raw，再只重建文本包，逻辑正确。
  - 变长：因为 inline 在文本叶子内，可把替换合并到叶子 raw 后用 `serialize` 重建整叶（`patches` 支持变长）；不触及二进制。**但 1050–1113 的控制码是格式化标记（`\x0c\x0f`/`\x0c\x12`/`\x10`），变长后文本显示宽度/换行需实机验证；本轮保持等长是稳妥的。**
  - 33 个隐藏控制叶（1045/1047）无译文，保持原文；若后续要译需新增条目并整叶编辑。
  - root 的 400 行 inline 采用“全角空格补齐到原长度”（`encoding.map_for_inline`：`padded`），字符串尾部会多出全角空格；结构安全，显示上可能表现为尾随空白，属可接受/需抽检项。

### 4.3 ruby（1466–1494）：头部语义线索与保留策略

- 29 条，`count` 1–23（合计 298 串）；结构 `u32 count; 2*count×u32; count×NUL 串`；全部 29 条 roundtrip 逐字节一致。
- 头部 `2*count` 个 u32 的实测约束（29/29）：
  1. 按顺序两两成对 `(a,b)`：`a < b`；`b[k] <= a[k+1]`（**递增、不重叠区间**）；全局范围 24–3750。
  2. `max(int) > entry 自身长度`（29/29）→ **不可能是本条 entry 字符串区的偏移或长度**；也不是字符串长度/字符数（例 1466：串 39 B/24 字符，pair `(2016,2190)`；1490：单个全角空格 2 B，pair `(300,600)`）。
  3. 1490–1494 五条相同的全角空格 `　`：pair 均为 `(300,600)`；相同字符串在不同条目出现时 pair 多数相同（仅 2 个重复串 pair 不同）→ 更像按内容查外部表（读音/语音/索引），而非本地布局信息。
- **判断**：这些整数指向**条目之外**的表（读音/语音/字形或其它全局表，具体目标未定位；不在本 entry，也不在邻近 1455–1465 的小表中——检索 readings 未命中；可能是 EBOOT 或其它归档区）。因此：
  - **保留 ruby 整条原样（root 当前做法）完全安全**：头部字节、字符串、count 都不变。
  - 若将来要改 ruby 正文：字符串区起始恒为 `4+8*count`，重排/变长只需重建 `count` 个 NUL 串，头部 2*count 个 u32 可原样保留（它们不依赖正文偏移/长度）；**唯一未知**是这些整数若与“每条字符串序号”绑定的外部表项存在对应关系，则必须保持 count/顺序不变（重排不允许）。建议在未定位外部表前不要改 ruby。
- ruby 字符串含 `#reading#base#` 标记（如 `お#まえ#前#…`）；R4 未翻译 ruby（changing rows 0），无回写需求。

### 4.4 entry 8 / events（1594–2001）逻辑长度

- 结构：`text 叶子 size_field = len(cp932 bytes) + 1 + #LF`。
  - 2453 个 logical 叶子分布在 **404 条 entry**：entry 8（158 个）+ 403 条 events；5 条 event 无 logical 叶子（1800、1849、1902、1904、1913——没有含 LF 的台词）。
  - 校验：`sum(declared)=242,825`，`sum(phys)=239,004`，差 `3,821 = sum(#LF)`；逐叶 0 例外。
  - NUL 后多出的 `#LF` 字节：**就是紧随其后的字节**（下一叶子的开头、下一兄弟块的开头，或 padding/entry 末尾之后）。例：entry 8 `(0,27)` 末尾 `…できたのだから＠1902`，LF=2，extra=`8e9f`，后续字节 `8e9f82cc…` = 下一叶 `"…" ` 的开头；entry 8 `(0,39)` LF=1，extra=`93` = 下一叶首字节。**并非独立数据，重建时无需保存 extra**。
  - 246 个 logical 叶子的 declared 区间越过父 container 末尾：最后一片的 `#LF` 字节落在父块之后的 padding（如 entry 8 记录 19 后 `00`）或下一个兄弟块/entry 末尾之外；原始布局仍按物理 `raw+NUL` 紧排。
- **重建公式**：`size_field = len(new_raw)+1+new_raw.count(b'\n')`；容器物理长度/offset 按 `len+1` 计算。**换行数变化必须重算**（本轮 root 的 12,331 行译文中有 52 行 newline 不一致，按实际 `#LF` 重算即可；`bns_tree` 已验证 entry 1594 追加 `\n` 的 +16B 样例）。
- entry 8 细节：71 对 = 57 记录×42 串 + 14 空槽（off=99052，size=0）；记录容器 `align=0` 紧排；顶层 `align=4`；空槽在 top 表占位，不占字节；重建时保持 71 对与 14 空槽位置（`bns_tree` 的 `empty` 节点自动保留）。158 个 logical 叶子来自台词中的换行。

### 4.5 空串、空槽、gap、padding

- **空串**：42 个，全部在 entry 1047，每记录最后一个槽（41 条记录 `(r,18)` + 最后记录 `(41,55)`）`size=1`、内容仅 NUL；不属于 inventory（`strings.jsonl` 过滤空文本），重建时保留为 `text raw=""`。
- **空槽**：39 个（entry 5 每章末尾 2 个 ×15 = 25；entry 8 的 14 个，位于 top pair 40、56–68，均 `off=99052,size=0`）。重建保留数量/位置。
- **gap/trailing**：见 §2.2；全部零字节，无数据丢失风险。重排归档时丢弃原始 2,246,834 B 的条目间 gap+尾（含 0x4000 头区则为 2,263,218 B），由新的 0x800 块对齐补零（2,225,612 B）替代；新数据比原文件小 106,496 B。

---

## 5. 小规模验证（`work/r4/samples/`）

`python tools/r4/bns_tree.py selfcheck <BNS>` 全部 PASS（`small_validation.json`）：

| 用例 | 操作 | 旧→新大小 | 校验 |
|---|---|---:|---|
| entry 10 变长 | `(0,)` 追加 `（増補）`（+8 cp932 B） | 10,234 → 10,242（+8） | roundtrip 原样；其余 27 串不变；重解析/对表一致；写 `entry10_varlen.bin` |
| entry 1594 event 变长 | `(2,0)` 追加 `（追記）\n二行目`（+15 B 文本、+1 LF） | 11,940 → 11,956（+16） | 公式 `delta = 文本字节 + ΔLF`；其余 16 串不变；`entry1594_varlen.bin` |
| entry 1315 脚本文本包变长 | 控制叶 `(1,3)` `…を獲得`→`…を獲得しました`（+8 B） | 2,332 → 2,340（+8） | 整叶重建；其他叶/二进制 raw 不变；`entry1315_script_varlen.bin` |
| entry 1050 inline 变长 patch | 叶子 `(1,2)` 内 `本陣の陥落により、敗北！`→`…敗北しました！`（+8 B） | 880 → 888（+8） | 叶内子串替换后整叶重建；其余叶不变；`entry1050_inline_varlen.bin` |
| entry 10 等长原位 | `大坂→大阪`（6 B→6 B） | 10,234 → 10,234 | `apply_inline_patches`；条目长度/offset 不变，目标串变化，其余不变 |

> 说明：`entry 10` +8B 重建后条目的 TOC 由归档层重写；在“归档层”层面，除 entry 10 外其余 2001 条内容不变、TOC 仅 entry 10 size 与后续 block offset 变化（见 `work/r4/root_build_verification.json` 与 root 的 `build_full.py` 实测）。

---

## 6. 全量变长回写：精确估算 + root 构建独立复核

### 6.1 root 当前构建（截至 02:47）

- root 自建 writer 状态（消息）：全量 roundtrip **802 容器 0 差异**（802 = 本报告 601 个文本 container + 1050–1435 区间 201 个无文本二进制容器，后 201 条即 [binary×4] 的关卡数据；本报告 `bns_tree` 独立覆盖 630 条文本 entry 的 630/630 逐字节一致）；`verify_build.json` **0 errors**；已注入 ISO。
- 产物：`work/r4/LINKDATA_PS3.BNS.full`（2,611,531,776 B，SHA-256 `6d9433ddc5a6b05c5aad4015277e3561bb484074e4e7ece4344d4ef75e992f84`）；`work/r4/build_stats.json` / `verify_build.json`。
- 应用：**12,331 个 textpack 叶子**（变长）+ **1,070 个 inline 行**（等长：670 exact + 400 全角空格 padded，0 跳过/0 错误）；600 条 entry 重建（597 textpack + 3 inline-only：1359–1361）；entry 12 替换为 `entry12_full.bin`；1046 与 29 条 ruby 原样。
- 布局：`0x4000 + Σalign0x800(size)` = **2,611,425,280 B（0x9BA73000）**；< 原大小，尾部补 0 至 2,611,531,776；TOC 2002 条全部 0x800 对齐，`0x9BA73000..0x9BA8D000` 共 106,496 B 全 0。

### 6.2 独立复核（`work/r4/verify_root_build.py` → `root_build_verification.json`）

- 用 `strings.jsonl` + `tools/r4/encoding.py` 重新编码，经 `bns_tree.serialize` 重建 600 条；与 root 输出逐项对比：
  - 全部 text 叶子 raw、binary 叶子 raw **0 不一致**（`leaf_mismatch=[]`）；root 的 600 条重建 entry 全部可被 `bns_tree` 读取（`root_parse_fail=[]`）。
  - 归档层：未改条目（除 entry 12）**逐字节相同**；header 相同；TOC 偏移严格等于 `0x4000 + 累积 0x800 对齐`；entry 12 == `entry12_full.bin`（SHA 校验一致）；尾部全 0；`used` 与 `build_stats` 一致。
  - 174 条重建 entry 与 `bns_tree` 逐字节相同；50 条同大小但 padding 字节不同；376 条 root 比“最小 4 对齐”大 1–3 B（合计 +132 B）。
- **padding 差异说明**：root `bns_build.py` 保留原每个子块后的 gap 长度（`node.gaps[k]` 原样拼回），未按新长度重算；文本变长/缩短量非 4 的倍数时，后续兄弟起点不再 4 对齐、trailing 可能非最小（诊断：574 个重建 padded container 中 445 个子块未对齐、376 个非最小 gap、213 个非最小 trailing）。**内容与块级布局不受影响**；原始 writer 只是做 4 对齐，游戏按 pair offsets 读取。**判断：可接受，低风险**；若想保持原始对齐不变量，可改用 `bns_tree.serialize`（重算最小 4 对齐）：总条目字节再少 132 B（−85,406 vs −85,274），块级 `used` 仍为 2,611,425,280（不变），文件仍可补零到原大小。
- 分类字节变化（编码后，行级；`verify_root_build.out`）：

| category | changed rows | encoded byte delta |
|---|---:|---:|
| event_script | 3,323 | −33,789 |
| character_bio | 678 | −17,092 |
| character_quotes | 2,189 | −10,372 |
| character_quotes_b | 3,165 | −9,140 |
| battle_situation_quotes | 774 | −9,080 |
| stage_script | 1,205 | −3,204 |
| battlefield_lore | 28 | −942 |
| character_banter | 402 | −932 |
| reward_script | 261 | −522 |
| weapon_script | 132 | −264 |
| chapter_intro | 30 | −108 |
| mission_rule_messages | 20 | −20 |
| battle_system_messages | 124 | +191 |
| stage_rules_inline / weapon_names_inline / reward_items_inline | 401 / 654 / 15 | 0（等长；400 行含 padding） |
| **合计** | **13,401**（12,331 textpack + 1,070 inline） | **−85,274** |

### 6.3 总量分解

| 项 | 字节 |
|---|---:|
| 原文件 / 原布局 `0x4000+Σalign(size)` | 2,611,531,776（`0x9BA8D000`） |
| 原 630 条文本 entry 合计 | 5,349,442（全 2002 条 2,609,268,558） |
| 原条目间 gap+tail（不含 0x4000 头区） | 2,246,834（含头区 2,263,218） |
| 编码后条目字节净变化（root，gap 保留） | −85,274 |
| 新 630 条合计（root） | 5,264,168（−85,274） |
| 新条目间对齐填充 + 尾部（含 0x4000） | 2,225,612 + 16,384 |
| **新布局 used** | **2,611,425,280（`0x9BA73000`）** |
| **块对齐净变化** | **−106,496（−26 × 0x800）** |
| 文件补零 spare（保持原大小） | 106,496（`0x9BA73000..0x9BA8D000`） |
| 若采用 `bns_tree` 最小 4 对齐 | 条目 −85,406、填充 −21,090；used 仍 2,611,425,280 |
| `analysis.json`（elen）估算 | Σentry_deltas −87,947；used 同样 2,611,425,280 |

> 结论：**无论用 `analysis.json` 粗估还是精确编码，块对齐后的归档总用量都是 2,611,425,280 B（比原文件小 106,496 B）**；原文件 2.26 MB 的 gap（过期副本）被丢弃后仍绰绰有余，root 补零回原大小即可原位替换 ISO。

---

## 7. 给 root 的使用说明与建议

1. **可继续使用 root 现有 `build_full.py` 产物**：内容已独立复核通过；若保持现状，仅需知悉“重建条目的内部 4 对齐不再保持”（低风险）。若想恢复对齐不变量，可在 root 的 builder 中把 `serialize` 的 gap 拼接改为按 `align=4` 重新计算最小补零（或直接调用 `bns_tree.serialize`）：
   ```python
   import bns_tree as T
   tree = T.load_entry(orig_entry_bytes, entry_index)
   new_entry = T.serialize(tree,
       edits={tuple(path): new_cp932_bytes, ...},          # 文本包整叶替换
       patches=[(rel_offset, old_len, new_cp932_bytes), ...])  # 可选：叶内 inline（可等长/变长）
   ```
   `rel_offset` 直接用 inventory 的 `rel_offset`（不是绝对地址）；`edits` 也用 inventory 的 `path`。返回条目字节包含内部 offsets/sizes、logical `#LF`、4 对齐 padding、空槽，全部重算。
2. **inline**：继续用 `encoding.map_for_inline` 等长（root 已 1,070/1,070 成功）；如需变长/取消尾部空格，可用 `patches` 整叶重建（结构安全，需游戏内验证显示）。注意 400 行 padded 的尾随全角空格是当前唯一“文本外观”折衷。
3. **ruby**：保持整条原样；不要改 count/顺序；头部 ints 原样。
4. **event/entry 8**：继续用 `size = len+1+#LF`；root 的 `psize = len(b) + (lf if logical else 0)` 与实测一致（`b = raw+NUL`）。
5. **1045/1047 的 33 个隐藏控制叶**未翻译（保持日文）；1047 的 42 个空串、entry 5/8 的 39 个空槽需原样保留（root builder 以 binary raw 处理控制叶时同样保留；`bns_tree` 自动保留）。
6. **验证建议**：重建后可用 `bns_tree.load_entry(..., strict=False)` 读取新条目，核对 `text` 叶子数/文本/`size_field`、`binary` raw 未变；原样 roundtrip 用 `python tools/r4/bns_tree.py roundtrip <BNS>`（630/630）。

---

## 8. 风险与未决

1. **游戏侧未验证**：本轮只做结构/字节级验证；重排后的 TOC/偏移、变长文本、inline 尾部空格、对齐变化是否被游戏接受需 RPCS3/实机（root/emulator 负责）。原 2.26 MB gap 是过期副本，丢弃在 PoC 中已验证；若游戏读取 gap 内容则需回退保留（无证据）。
2. **TOC 之外的绝对引用**：若 EBOOT/脚本存在指向 BNS 条目或条内偏移的绝对地址，任何重排都会破坏；本轮未发现 1050–1435 binary 内指向文本包的引用（仅 1 处 1280 常量巧合已排除），但无法证明全归档不存在。
3. **ruby 头部外部表**：目标表未定位；保留原样无风险，改正文/顺序前需先定位。
4. **显示/换行**：译文变长/缩短后文本框排版、行宽、控制码（`\x0c\x0f`/`\x0c\x12`/`\x10`）语义需运行时抽检；400 行 inline 尾部填充空格、52 行 newline 变化是重点抽检项。
5. **字库/载体**：汉字显示依赖 `work/r4/char_mapping.json`/`entry12_full.bin`（另任务）；本报告只保证 BNS 结构。
6. **JSONL/编码边界**：`strings.jsonl` 过滤了 42 个空串；`bns_text.walk` 会漏掉 495 个隐藏控制叶（462 个由 inline 行覆盖、33 个未覆盖）；若重新生成 inventory 需注意。

---

## 9. 产物与复现

| 产物 | 内容 |
|---|---|
| `tools/r4/bns_tree.py` | 解析/索引/重建/校验 API + CLI（`roundtrip`、`info`、`selfcheck`） |
| `work/r4/tree_roundtrip.json` | 630 条 roundtrip 结果（逐 entry：ok、长度、叶子/容器/二进制/空槽计数、logical 数） |
| `work/r4/bns_structure_matrix.json` | 630 条结构矩阵（top 形状/对齐/计数/ruby header） |
| `work/r4/tree_coverage.json` | 叶子↔inventory 对账（33 未覆盖隐藏叶、inline 映射、logical 校验） |
| `work/r4/root_build_verification.json` | root 构建独立复核 + 精确字节/布局估算 + 分类 delta |
| `work/r4/samples/` | `small_validation.json`、`entry10_varlen.bin`、`entry1594_varlen.bin`、`entry1315_script_varlen.bin`、`entry1050_inline_varlen.bin` |
| `work/r4/analyze_tree.py`、`analyze_ruby.py`、`verify_root_build.py`、`checks_extra.py`、`aggregate.py`、`probe2.py`、`dump_tree.py` | 可复现分析脚本（输出 `*.out` 同目录） |

复现命令（只读原 BNS）：

```powershell
cd <SM3E_ROOT>
python tools/r4/bns_tree.py roundtrip work/extracted/PS3_GAME/USRDIR/LINKDATA_PS3.BNS --json work/r4/tree_roundtrip.json
python tools/r4/bns_tree.py selfcheck work/extracted/PS3_GAME/USRDIR/LINKDATA_PS3.BNS
python work/r4/analyze_tree.py        # 结构矩阵/覆盖/逻辑长度/live 统计
python work/r4/verify_root_build.py   # 独立复核 root 构建 + 总大小
```

> 复核哈希：原 BNS `ea525566…c4730`（未变）；root 构建 `6d9433dd…92f84`（截至 2026-12-15 02:47）。
