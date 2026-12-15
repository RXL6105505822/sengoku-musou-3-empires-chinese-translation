#!/usr/bin/env python3
import json, re, sys, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
P = r"<SM3E_ROOT>\work\bns\root_text_inventory2.json"
d = json.load(open(P, encoding="utf-8"))
rows = []
seen = set()
for t in d["tables"]:
    for r in t["rows"]:
        key = (t["entry"], r["text"])
        if key in seen:
            continue
        seen.add(key)
        rows.append((t["entry"], r["text"]))

voice = re.compile("＠[0-9]{3,5}")
other_tok = re.compile(r"\[[A-Z0-9]{2,6}\]|\x0c|\x10|[\x00-\x08\x0b\x0e-\x1f]|%[sd]")
has_jp = lambda s: bool(re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", s))

def cat(s):
    v = bool(voice.search(s))
    o = bool(other_tok.search(s))
    nl = "\n" in s
    if not has_jp(s):
        return "non_jp"
    if v and not o and not nl:
        return "voice_only"
    if v and not o and nl:
        return "voice_multiline"
    if not v and not o and not nl:
        return "plain"
    if not v and not o and nl:
        return "multiline"
    if v and o:
        return "voice_plus_other"
    if o and not v:
        return "other_token"
    return "other"

stats = collections.defaultdict(lambda: [0, 0])
for e, s in rows:
    c = cat(s)
    stats[c][0] += 1
    stats[c][1] += len(s)
print("=== token strategy classes ===")
for c, (n, ch) in sorted(stats.items(), key=lambda kv: -kv[1][0]):
    print(f"{c:20s} rows={n:5d} ({n/len(rows)*100:5.1f}%) chars={ch:7d} ({ch/sum(len(s) for _,s in rows)*100:5.1f}%)")

tok = re.compile(r"\[[A-Z0-9]{2,6}\]")
toks = collections.Counter()
vids = collections.Counter()
for _, s in rows:
    for m in tok.findall(s):
        toks[m] += 1
    for m in voice.findall(s):
        vids[m] += 1
print("\n=== top bracket tokens ===", toks.most_common(25))
print("distinct voice ids:", len(vids), "top:", vids.most_common(8))

# by entry groups
def grp(e):
    if e == 5: return "entry5 章节/剧情"
    if e == 8: return "entry8 战斗/事件对白"
    if e == 9: return "entry9 武将列传"
    if e == 10: return "entry10 地名/合战解说"
    if e == 1045: return "entry1045 战斗消息/目标"
    if e == 1047: return "entry1047 战况/事件台词"
    if e == 1048: return "entry1048 台词/事件数据"
    if 1050 <= e <= 1314: return "entry1050-1314 关卡/事件脚本"
    if 1315 <= e <= 2001: return "entry1315-2001 剧本/事件/数据"
    return f"other"
g = collections.defaultdict(lambda: [0, 0, 0])
for e, s in rows:
    k = grp(e)
    g[k][0] += 1
    g[k][1] += len(s)
    g[k][2] += 1 if voice.search(s) else 0
print("\n=== general groups ===")
for k, (n, ch, v) in sorted(g.items(), key=lambda kv: -kv[1][1]):
    print(f"{k:30s} rows={n:5d} chars={ch:7d} voice_rows={v:5d}")
