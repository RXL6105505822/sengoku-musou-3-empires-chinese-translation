#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Aggregate numbers for the bns_layout_report."""
import sys, os, json, struct, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
BNS = os.path.join(ROOT, "work", "extracted", "PS3_GAME", "USRDIR", "LINKDATA_PS3.BNS")
sys.path.insert(0, os.path.join(ROOT, "tools", "r4"))
import bns_tree as T
def load(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
INV = load(os.path.join(ROOT, "work", "bns", "text_inventory.jsonl"))
CATS = json.load(open(os.path.join(ROOT, "work", "bns", "category_summary.json"), encoding="utf-8"))
STR = load(os.path.join(ROOT, "work", "r4", "strings.jsonl"))
toc = T.parse_toc(BNS); E = toc["entries"]
text_entries = sorted(set(r["entry"] for r in INV))
inv_by = collections.defaultdict(list)
for r in INV: inv_by[r["entry"]].append(r)

agg = collections.Counter()
depth = collections.Counter()
ctrl_entries = collections.Counter()
text_bytes = 0; logical_overhead = 0
top_shapes = collections.Counter()
for i in text_entries:
    d = T.read_entry(BNS, E[i]); t = T.load_entry(d, i)
    lv, nd = T._index_leaves(t)
    for n in nd:
        if n.kind == "container":
            agg["containers"] += 1; depth[len(n.path)] += 1
            if n.align == 4: agg["padded_conts"] += 1
            if n.kind == "empty": pass
        elif n.kind == "binary":
            agg["binary_leaves"] += 1; agg["binary_bytes"] += len(n.raw)
        elif n.kind == "empty":
            agg["empty_slots"] += 1
    for l in lv:
        if l.kind == "text":
            agg["text_leaves"] += 1; text_bytes += len(l.raw)
            if l.node.logical:
                agg["logical"] += 1; logical_overhead += l.raw.count(b"\n")
            if any(b < 0x20 and b not in (9, 10, 13) for b in l.raw):
                agg["ctrl_text_leaves"] += 1; ctrl_entries[i] += 1
            if len(l.raw) == 0:
                agg["empty_text"] += 1
        else:
            agg["ruby_strings"] += 1
    if t.kind == "ruby":
        agg["ruby_entries"] += 1
    else:
        top_shapes[(t.kind, t.align) if t.kind == "container" else (t.kind,)] += 1
print("aggregate:", dict(agg))
print("container depth distribution:", dict(depth))
print("top (kind,align):", dict(top_shapes))
print("text raw bytes:", text_bytes, "logical LF overhead:", logical_overhead)
print("entries with control-byte text leaves:", len(ctrl_entries), "total leaves:", sum(ctrl_entries.values()))
print("  by entry:", dict(sorted(ctrl_entries.items())))

# per-entry structures for special entries
print("\n== special entries ==")
for i in [5, 8, 9, 10, 1045, 1046, 1047, 1048]:
    d = T.read_entry(BNS, E[i]); t = T.load_entry(d, i); lv, nd = T._index_leaves(t)
    kids = [(k, c.kind, c.rel, c.span) for k, c in enumerate(t.children[:8])]
    print(f"entry {i}: size={len(d)} top_align={t.align} top_count={t.count} containers={sum(1 for n in nd if n.kind=='container')} "
          f"text={sum(1 for l in lv if l.kind=='text')} logical={sum(1 for l in lv if l.kind=='text' and l.logical)} "
          f"binary={sum(1 for n in nd if n.kind=='binary')} empty={sum(1 for n in nd if n.kind=='empty')} "
          f"empty_text={sum(1 for l in lv if l.kind=='text' and len(l.raw)==0)}")
    print("   top kids:", kids, "..." if len(t.children) > 8 else "")
    if i == 5:
        print("   chapter0 children:", [(k, c.kind, c.rel, c.span, c.count if c.kind=='container' else None) for k, c in enumerate(t.children[0].children)])
    if i == 1045:
        print("   sections:", [(k, c.kind, c.rel, c.span, c.count) for k, c in enumerate(t.children)])
    if i == 1046:
        print("   children:", [(k, c.kind, c.rel, c.span, c.count) for k, c in enumerate(t.children)])
    if i == 1047:
        lens = collections.Counter(c.count for c in t.children)
        print("   record lengths:", dict(lens))
        empties = [(l.path, l.rel) for l in lv if l.kind == 'text' and len(l.raw) == 0]
        print("   empty text paths:", empties[:6], "... count", len(empties))
        print("   records with empties:", collections.Counter(p[0] for p, _ in empties))
    if i == 1048:
        print("   child0:", t.children[0].kind, t.children[0].count, t.children[0].rel, t.children[0].span)

# changed vs unchanged entries
changed = set(r["entry"] for r in STR if r["changed"] and not r["ruby"])
unchanged = [i for i in text_entries if i not in changed]
print("\nchanged entries:", len(changed), "unchanged text entries:", len(unchanged), unchanged)
# mode counts
cnt = collections.Counter()
for r in STR:
    if r["changed"]:
        cnt["inline" if r["inline"] else "textpack"] += 1
    else:
        cnt["unchanged"] += 1
print("row modes:", dict(cnt))
# ruby details
print("\n== ruby counts ==")
counts = []
for i in range(1466, 1495):
    t = T.load_entry(T.read_entry(BNS, E[i]), i)
    counts.append(t.count)
    ints = list(struct.unpack(">%dI" % (2 * t.count), t.header_raw))
print("ruby entries", len(counts), "counts", counts, "total strings", sum(counts))
# entry byte table
print("\n== entry byte sums ==")
orig_text_sum = sum(E[i]["size"] for i in text_entries)
orig_all = sum(e["size"] for e in E)
print("text entries orig bytes:", orig_text_sum, "all entries orig bytes:", orig_all, "all entries count:", len(E))
print("orig file:", os.path.getsize(BNS), "header+gaps:", os.path.getsize(BNS) - orig_all)
# root build verification numbers
v = json.load(open(os.path.join(ROOT, "work", "r4", "root_build_verification.json"), encoding="utf-8"))
print("\n== root verification ==")
print(json.dumps({k: v[k] for k in ("rows", "changed_entries", "textpack_entries", "inline_only_entries", "layout", "encoded_byte_delta_total", "analysis_json_estimate")}, ensure_ascii=False, indent=1))
print("root_vs_ours:", v["root_vs_ours"])
