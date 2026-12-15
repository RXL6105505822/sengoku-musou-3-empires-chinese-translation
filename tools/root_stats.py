#!/usr/bin/env python3
"""Compute placeholder/control-code and charset statistics from root_text_inventory2.json."""
import json, re, sys, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
P = r"<SM3E_ROOT>\work\bns\root_text_inventory2.json"
d = json.load(open(P, encoding="utf-8"))
rows = []
seen = set()
for t in d["tables"]:
    for r in t["rows"]:
        s = r["text"]
        key = (t["entry"], s)
        if key in seen:
            continue
        seen.add(key)
        rows.append((t["entry"], s))

print("unique (entry,text) rows:", len(rows))
alltext = "".join(s for _, s in rows)
print("characters:", len(alltext), "unique chars:", len(set(alltext)))
kana = sum(1 for c in alltext if 0x3040 <= ord(c) <= 0x30FF)
kanji = sum(1 for c in alltext if 0x4E00 <= ord(c) <= 0x9FFF)
ascii_ = sum(1 for c in alltext if ord(c) < 128)
other = len(alltext) - kana - kanji - ascii_
print(f"kana={kana} kanji={kanji} ascii={ascii_} other={other}")

# placeholder/control markers
patterns = {
    "voice_at": re.compile("＠[0-9]{3,5}"),
    "ag": re.compile(r"\[AG\]"),
    "dc": re.compile(r"\[DC\]"),
    "wl": re.compile(r"\[WL\]"),
    "bracket_any": re.compile(r"\[[A-Z0-9]{2,6}\]"),
    "percent_var": re.compile(r"%[sd]"),
    "newline": re.compile(r"\n"),
    "ctrl_0c": re.compile(r"\x0c"),
    "ctrl_10": re.compile(r"\x10"),
    "ctrl_other": re.compile(r"[\x00-\x08\x0b\x0e-\x1f]"),
    "digits": re.compile(r"[0-9０-９]"),
    "kanji_num": re.compile(r"[一二三四五六七八九十百千万億]"),
}
for name, pat in patterns.items():
    n = sum(1 for _, s in rows if pat.search(s))
    print(f"rows with {name}: {n} ({n/len(rows)*100:.1f}%)")

# classify rows
def cls(s):
    has_ctrl = bool(re.search(r"[\x00-\x08\x0b\x0e-\x1f]", s))
    has_tok = bool(re.search(r"\[[A-Z0-9]{2,6}\]|＠[0-9]{3,5}|%[sd]", s))
    has_nl = "\n" in s
    has_jp = bool(re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", s))
    if not has_jp:
        return "non_jp"
    if has_ctrl or has_tok:
        return "placeholder_or_ctrl"
    if has_nl:
        return "multiline_only"
    return "plain_jp"

c = collections.Counter(cls(s) for _, s in rows)
print("class counts:", dict(c))
chars_by = collections.Counter()
for _, s in rows:
    chars_by[cls(s)] += len(s)
print("chars by class:", dict(chars_by))

# By entry groups
groups = collections.defaultdict(lambda: [0, 0, 0])  # rows, chars, jp
for e, s in rows:
    if e == 9: g = "entry9 武将列传"
    elif e == 10: g = "entry10 地名/合战解说"
    elif e == 8: g = "entry8 战斗/事件对白(71组)"
    elif e == 1045: g = "entry1045 战斗消息/目标"
    elif e == 1047: g = "entry1047 战况/事件台词(42组)"
    elif e == 1048: g = "entry1048 台词/事件数据"
    elif 1050 <= e <= 1314: g = "entry1050-1314 关卡/事件脚本"
    elif 1315 <= e <= 2001: g = "entry1315-2001 剧本/事件/数据"
    elif e == 5: g = "entry5 章节/剧情"
    else: g = f"other ({e})"
    groups[g][0] += 1
    groups[g][1] += len(s)
    groups[g][2] += 1 if re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", s) else 0
print("\n=== groups ===")
for g, (nr, nc, nj) in sorted(groups.items(), key=lambda kv: -kv[1][1]):
    print(f"{g:34s} rows={nr:5d} chars={nc:7d} jp_rows={nj:5d}")

# samples per group
print("\n=== samples ===")
for g in ["entry9 武将列传", "entry10 地名/合战解说", "entry8 战斗/事件对白(71组)", "entry1045 战斗消息/目标", "entry1047 战况/事件台词(42组)", "entry1048 台词/事件数据", "entry1050-1314 关卡/事件脚本", "entry1315-2001 剧本/事件/数据"]:
    ss = [s for e, s in rows if (e == 9 and g.startswith("entry9")) or (e == 10 and g.startswith("entry10")) or (e == 8 and g.startswith("entry8")) or (e == 1045 and g.startswith("entry1045")) or (e == 1047 and g.startswith("entry1047")) or (e == 1048 and g.startswith("entry1048")) or (1050 <= e <= 1314 and g.startswith("entry1050")) or (1315 <= e <= 2001 and g.startswith("entry1315"))]
    print(f"\n-- {g}: {len(ss)} rows --")
    for s in ss[:3]:
        print(repr(s[:150]))

# cp932 encodability of a sample of common simplified Chinese chars is tested elsewhere.
