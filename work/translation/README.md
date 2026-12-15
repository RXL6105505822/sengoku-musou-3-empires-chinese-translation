# work/translation — 翻译文本与工作数据

BNS + UI 翻译的全部文本数据（约 48MB；不含密钥/请求头/存档/游戏二进制）。

## 最终文本
- `translations/bns_translated.jsonl`：BNS 最终译文（11,863；`src/dst/category/...`；MT `request_id` 已移除）
- `translations/ui_formal_translated.jsonl`：UI 最终译文（5,914；`text/dst/class/subclass/...`）
- `translations/all_translated.jsonl`：BNS+UI+ruby 汇总（历史工作产物）
- `glossary_r3.json`、`glossary_pilot.json`、`manual_fixes.jsonl`、`translations/fix*.jsonl`：术语/人工修正

## 过程数据
- `splits/`：MT 分批/重试分片
- `*.jsonl`：`bns_mt_worklist`、`bns_complex_worklist`、`bns_skip`、`ui_formal_remaining`、`ui_formal_reuse`、`pilot_*` 等
- `qa/`、`pilot_review.md`：QA 样例/审阅

## 说明
- 原日文文本来自游戏（版权归原作权利人），仅用于对照/补丁构建；不可商用。
- MT 密钥通过 `TOKENHUB_API_KEY`/`TOKENHUB_KEY_FILE` 环境变量读取；仓库不含密钥、请求/响应头；`request_id` 已移除。
- 编码/回写规则见 [../../docs/TRANSLATION_PIPELINE.md](../../docs/TRANSLATION_PIPELINE.md)。
