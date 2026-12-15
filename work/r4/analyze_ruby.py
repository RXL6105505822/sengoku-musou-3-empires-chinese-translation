#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ruby pack header analysis + script binary reference checks."""
import sys, os, json, struct, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
sys.path.insert(0, os.path.join(ROOT, "tools", "r4"))
import bns_tree as T
BNS = os.path.join(ROOT, "work", "extracted", "PS3_GAME", "USRDIR", "LINKDATA_PS3.BNS")
toc = T.parse_toc(BNS); E = toc["entries"]

print("== ruby packs 1466..1494 ==")
rows = []
for i in range(1466, 1495):
    d = T.read_entry(BNS, E[i])
    t = T.load_entry(d, i)
    ints = list(struct.unpack(">%dI" % (2 * t.count), t.header_raw))
    slens = [len(s) for s in t.strings]
    sclens = [len(s.decode("cp932")) for s in t.strings]
    rows.append({"entry": i, "size": len(d), "count": t.count, "ints": ints,
                 "str_byte_lens": slens, "str_char_lens": sclens,
                 "head": t.strings[0].decode("cp932")[:24]})
    print(f"entry {i} size={len(d)} count={t.count}:")
    print("   ints=", ints)
    print("   byte_lens=", slens, "char_lens=", sclens, "sum_bytes=", sum(slens), "sum_chars=", sum(sclens))
    print("   first_str=", repr(t.strings[0].decode("cp932")[:40]))

# hypothesis checks on header ints
print("\n== hypothesis tests ==")
# H1: first count ints are start offsets / second count are end offsets? (relative to something)
ok_mono1 = ok_mono2 = ok_pairs = 0
for r in rows:
    n = r["count"]
    a = r["ints"][:n]; b = r["ints"][n:]
    if all(a[k] < a[k+1] for k in range(n-1)): ok_mono1 += 1
    if all(b[k] < b[k+1] for k in range(n-1)): ok_mono2 += 1
    if all(a[k] <= b[k] for k in range(n)): ok_pairs += 1
print("first-half strictly increasing:", ok_mono1, "/", len(rows))
print("second-half strictly increasing:", ok_mono2, "/", len(rows))
print("first[k] <= second[k] all:", ok_pairs, "/", len(rows))

# print 1467/1469 ints vs char lengths
for r in rows:
    if r["entry"] in (1467, 1469):
        print("entry", r["entry"], "count", r["count"])
        print(" ints:", r["ints"])
        print(" charlens:", r["str_char_lens"])
        print(" bytelens:", r["str_byte_lens"])
        print(" diffs ints:", [r["ints"][k+1]-r["ints"][k] for k in range(len(r["ints"])-1)])

# Check: are ints maybe pairs (char_offset, voice_id) or (reading index, char count)?
# For 1466: ints [2016,136], charlen ?, bytelen 39
r = rows[0]
print("\n1466: ints", r["ints"], "charlens", r["str_char_lens"], "bytelen", r["str_byte_lens"])
print("1466 text:", repr(T.load_entry(T.read_entry(BNS, E[1466]), 1466).strings[0].decode("cp932")))
print("1466 ruby markup count #:", T.load_entry(T.read_entry(BNS, E[1466]), 1466).strings[0].decode("cp932").count("#"))

# Search whether ints appear as char offsets / reading offsets in other ruby strings
print("\n== script entries 1050..1435: structure & binary internal tables ==")
inv = [json.loads(l) for l in open(os.path.join(ROOT, "work", "bns", "text_inventory.jsonl"), encoding="utf-8") if l.strip()]
inv_by = collections.defaultdict(list)
for r in inv: inv_by[r["entry"]].append(r)

script_entries = list(range(1050, 1436))
shape_counter = collections.Counter()
bad_bin = []
bin_table_stats = collections.Counter()
abs_hits = []
for i in script_entries:
    d = T.read_entry(BNS, E[i])
    t = T.load_entry(d, i)
    leaves, nodes = T._index_leaves(t)
    # top-level children kinds & rel
    top = [(k, c.kind, c.rel if c.kind != "container" else c.rel,
            c.span if c.kind != "container" else c.span) for k, c in enumerate(t.children)]
    shape = "top=[" + ",".join(f"{k}:{kind}" for k, kind, _, _ in top) + "]"
    shape_counter[shape] += 1
    # find text packs: containers whose ancestors... identify text-pack containers
    def find_packs(n, path=()):
        res = []
        if n.kind == "container":
            # text pack if children are all text/empty/binary-that-are-text? use direct: first child text or no container children
            if n.count and all(c.kind in ("text", "binary", "empty") for c in n.children):
                # verify by physical layout: is it a text pack? child count vs leaf count
                if any(c.kind == "text" for c in n.children):
                    res.append((path, n))
            for k, c in enumerate(n.children):
                res.extend(find_packs(c, path + (k,)))
        return res
    packs = find_packs(t)
    pack_paths = [p for p, _ in packs]
    # binary leaves and internal tables
    for n in nodes:
        if n.kind == "binary":
            b = n.raw
            c0 = struct.unpack(">I", b[:4])[0] if len(b) >= 4 else 0
            # check relative offset table: c0 entries, first offset == 4+4*c0
            if 1 <= c0 <= 500 and 4 + 4 * c0 <= len(b):
                off0 = struct.unpack(">I", b[4:8])[0]
                if off0 == 4 + 4 * c0:
                    offs = struct.unpack(">%dI" % c0, b[4:4 + 4 * c0])
                    mono = all(offs[k] <= offs[k + 1] for k in range(c0 - 1))
                    within = offs[-1] <= len(b) if c0 else True
                    bin_table_stats[("rel_table_ok" if (mono and within) else "rel_table_weird")] += 1
                    if not (mono and within):
                        bad_bin.append((i, n.path, len(b), c0, offs[:8]))
                else:
                    bin_table_stats["no_rel_table"] += 1
            else:
                bin_table_stats["no_rel_table"] += 1
            # search for absolute entry-relative offsets of top-level text packs / leaves (4-byte BE, aligned)
            targets = set()
            for n2 in nodes:
                if n2.kind == "text":
                    targets.add(n2.rel)
            # only scan 4-byte aligned u32 for values that equal a top-level text pack rel offset
            pack_rels = set()
            for p, pk in packs:
                # absolute rel of pack = sum of ancestor offsets; compute from root path
                if len(p) == 1:
                    pack_rels.add(t.children[p[0]].rel)
            vals = []
            for off in range(0, len(b) - 3, 4):
                v = struct.unpack(">I", b[off:off + 4])[0]
                if v in pack_rels and v != 0:
                    vals.append((off, v))
            if vals:
                abs_hits.append((i, n.path, len(b), vals[:5]))

print("script entry top shapes:")
for k, v in shape_counter.most_common():
    print("  ", v, k)
print("binary internal table stats:", dict(bin_table_stats))
print("bad_bin:", bad_bin[:10])
print("binary u32-aligned hits equal to top-level text pack rel offset:", len(abs_hits))
for x in abs_hits[:20]: print("  ", x)

# check whether all text packs in 1050-1435 are top-level children, and whether any text leaf lives in non-top pack
non_top = []
for i in script_entries:
    d = T.read_entry(BNS, E[i]); t = T.load_entry(d, i)
    leaves, nodes = T._index_leaves(t)
    for l in leaves:
        if l.kind == "text" and len(l.path) > 2:
            non_top.append((i, l.path))
print("text leaves deeper than 2 in 1050-1435:", len(non_top), non_top[:10])
# text leaf path depth distribution in 1050-1435
depths = collections.Counter()
for i in script_entries:
    d = T.read_entry(BNS, E[i]); t = T.load_entry(d, i)
    leaves, nodes = T._index_leaves(t)
    for l in leaves:
        if l.kind == "text": depths[len(l.path)] += 1
print("text leaf path-depth distribution in 1050-1435:", dict(depths))
# top-level child kind sequences for each entry range
for lo, hi, name in [(1050,1054,"mission_rule"),(1055,1055,"stage 1055"),(1056,1058,"mission_rule_b"),(1059,1113,"stage_script"),(1315,1358,"weapon"),(1359,1361,"reward_inline"),(1362,1435,"reward_script")]:
    sh = collections.Counter()
    for i in range(lo, hi + 1):
        d = T.read_entry(BNS, E[i]); t = T.load_entry(d, i)
        sh["top=[" + ",".join(c.kind for c in t.children) + "]"] += 1
    print(f"{name} {lo}-{hi}:", dict(sh))
