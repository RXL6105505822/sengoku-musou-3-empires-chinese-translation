#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Full tree analysis for R4: coverage, logical-length proof, structure matrix,
exact variable-length rebuild estimate using the R4 translations."""
import sys, os, json, struct, collections, hashlib
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
BNS = os.path.join(ROOT, "work", "extracted", "PS3_GAME", "USRDIR", "LINKDATA_PS3.BNS")
sys.path.insert(0, os.path.join(ROOT, "tools", "r4"))
import bns_tree as T

def load(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
INV = load(os.path.join(ROOT, "work", "bns", "text_inventory.jsonl"))
CATS = json.load(open(os.path.join(ROOT, "work", "bns", "category_summary.json"), encoding="utf-8"))
TR = load(os.path.join(ROOT, "work", "translation", "translations", "bns_translated.jsonl"))
toc = T.parse_toc(BNS); E = toc["entries"]
text_entries = sorted(set(r["entry"] for r in INV))
inv_by = collections.defaultdict(list)
for r in INV: inv_by[r["entry"]].append(r)

# entry -> categories
entry_cats = collections.defaultdict(list)
for c, info in CATS.items():
    for e in info["entries"]:
        entry_cats[e].append(c)

print("== 1. roundtrip + structure matrix ==")
mat = {}
tot = collections.Counter()
for i in text_entries:
    d = T.read_entry(BNS, E[i])
    st = T.roundtrip_entry(d, i)
    tree = T.load_entry(d, i)
    ss = T.structure_summary(tree)
    leaves, nodes = T._index_leaves(tree)
    # gap / empty / alignment summary
    empties = sum(1 for n in nodes if n.kind == "empty")
    # top-level child kinds & padding
    top_kids = [c.kind for c in tree.children] if tree.kind == "container" else []
    rec = {"entry": i, "offset": E[i]["offset"], "size": E[i]["size"],
           "categories": sorted(entry_cats.get(i, [])),
           "roundtrip": bool(st["ok"]),
           "top_kind": ss.get("top"),
           "top_count": tree.count if tree.kind == "container" else tree.count,
           "top_align": tree.align if tree.kind == "container" else None,
           "top_kids": top_kids,
           "containers": ss.get("containers"),
           "max_depth": ss.get("max_depth"),
           "padded_containers": ss.get("padded_containers"),
           "contiguous_containers": ss.get("contiguous_containers"),
           "text_leaves": ss.get("text_leaves"),
           "logical_leaves": ss.get("logical_text_leaves"),
           "physical_leaves": ss.get("physical_text_leaves"),
           "binary_leaves": ss.get("binary_leaves"),
           "binary_bytes": ss.get("binary_bytes"),
           "empty_slots": ss.get("empty_slots"),
           "ruby_strings": ss.get("strings") if tree.kind == "ruby" else 0,
           "ruby_header_ints": (list(struct.unpack(">%dI" % (2 * tree.count), tree.header_raw))
                                if tree.kind == "ruby" else None)}
    mat[i] = rec
    if not rec["roundtrip"]:
        print("  ROUNDTRIP FAIL", i, st)

print("roundtrip pass:", sum(1 for r in mat.values() if r["roundtrip"]), "/", len(mat))
print("total orig bytes of 630 entries:", sum(r["size"] for r in mat.values()))
print("total text leaves:", sum(r["text_leaves"] or 0 for r in mat.values()),
      "logical:", sum(r["logical_leaves"] or 0 for r in mat.values()),
      "physical:", sum(r["physical_leaves"] or 0 for r in mat.values()))
print("total binary leaves:", sum(r["binary_leaves"] or 0 for r in mat.values()),
      "binary bytes:", sum(r["binary_bytes"] or 0 for r in mat.values()))
print("total empty slots:", sum(r["empty_slots"] or 0 for r in mat.values()))
print("top-shape distribution:")
sh = collections.Counter()
for r in mat.values():
    if r["top_kind"] == "ruby":
        sh["ruby"] += 1
    else:
        def rl(kids):
            out = []
            for k in kids:
                if out and out[-1][0] == k: out[-1][1] += 1
                else: out.append([k, 1])
            return ",".join("%s%d" % (a, b) for a, b in out)
        sh["top=C[%s] align=%s" % (rl(r["top_kids"]), r["top_align"])] += 1
for k, v in sh.most_common():
    print("  %3d  %s" % (v, k))

print("\n== 2. category matrix ==")
bycat = collections.defaultdict(lambda: collections.Counter())
for i, r in mat.items():
    for c in r["categories"]:
        a = bycat[c]
        a["entries"] += 1
        a["orig_bytes"] += r["size"]
        a["text_leaves"] += r["text_leaves"] or 0
        a["logical_leaves"] += r["logical_leaves"] or 0
        a["binary_leaves"] += r["binary_leaves"] or 0
        a["binary_bytes"] += r["binary_bytes"] or 0
        a["empty_slots"] += r["empty_slots"] or 0
        a["containers"] += r["containers"] or 0
        a["ruby_strings"] += r["ruby_strings"] or 0
for c in sorted(bycat):
    a = bycat[c]
    print(f"  {c:24s} entries={a['entries']:4d} orig={a['orig_bytes']:8d} text={a['text_leaves']:6d} "
          f"logical={a['logical_leaves']:5d} bin={a['binary_leaves']:4d}/{a['binary_bytes']:7d} empty={a['empty_slots']:4d} "
          f"ruby={a['ruby_strings']:4d}")

print("\n== 3. leaf <-> inventory reconciliation ==")
n_normal = n_inline = n_ruby = 0
unrep = []            # text leaves with no inventory row starting at leaf start
unrep_ctrl = 0
rep_mismatch = []     # normal row rel matches leaf start but path/text differs
inline_bad = []       # inline row not contained in text leaf / bytes mismatch
row_leaf_extra = []   # normal rows that match multiple leaves?
leaf_cover = collections.Counter()
for i in text_entries:
    d = T.read_entry(BNS, E[i]); tree = T.load_entry(d, i)
    leaves, nodes = T._index_leaves(tree)
    text_leaves = [l for l in leaves if l.kind == "text"]
    by_rel = {}
    for l in text_leaves: by_rel.setdefault(l.rel, []).append(l)
    rows = inv_by[i]
    normal = [r for r in rows if not (r["path"] and r["path"][0] == "inline")]
    inline = [r for r in rows if r["path"] and r["path"][0] == "inline"]
    n_normal += len(normal); n_inline += len(inline)
    n_ruby += sum(1 for r in rows if r["category"] == "ruby_text")
    matched_leaf = set()
    for r in normal:
        if r["category"] == "ruby_text":
            continue
        ls = by_rel.get(r["rel_offset"])
        if not ls:
            rep_mismatch.append((i, r["path"], r["rel_offset"], "no leaf at rel", r["text"][:24]))
            continue
        l = ls[0]
        if l.text != r["text"]:
            rep_mismatch.append((i, r["path"], r["rel_offset"], "text differs", r["text"][:24], l.text[:24]))
        if list(l.path) != r["path"]:
            rep_mismatch.append((i, r["path"], r["rel_offset"], "path differs", list(l.path), r["text"][:24]))
        matched_leaf.add(id(l))
    for r in inline:
        off = r["rel_offset"]; blen = r["byte_len"]
        hit = None
        for l in text_leaves:
            if l.rel <= off and off + blen <= l.rel + len(l.raw):
                hit = l; break
        if hit is None:
            inline_bad.append((i, r["path"], off, blen, r["text"][:24], "not in text leaf"))
            continue
        old = d[off:off + blen]
        try:
            enc = r["text"].encode("cp932")
        except UnicodeEncodeError:
            enc = None
        if old != enc:
            inline_bad.append((i, r["path"], off, blen, r["text"][:24], "bytes mismatch", old.hex()))
        matched_leaf.add(id(hit))
    for l in text_leaves:
        if id(l) not in matched_leaf:
            unrep.append((i, l.path, l.rel, len(l.raw), l.text[:50],
                          [hex(b) for b in l.raw if b < 0x20 and b not in (9, 10, 13)][:8]))
            if any(b < 0x20 and b not in (9, 10, 13) for b in l.raw):
                unrep_ctrl += 1
print(f"inventory rows: total={sum(len(v) for v in inv_by.values())} normal={n_normal} inline={n_inline} ruby={n_ruby}")
print(f"normal-row mismatches: {len(rep_mismatch)}")
for x in rep_mismatch[:15]: print("   ", x)
print(f"inline rows not inside a text leaf or byte-mismatch: {len(inline_bad)}")
for x in inline_bad[:15]: print("   ", x)
print(f"text leaves with no inventory row covering them: {len(unrep)} (with control bytes: {unrep_ctrl})")
print("  by entry:", dict(collections.Counter(x[0] for x in unrep)))
for x in unrep[:8]:
    print("   ", x)
# distinct control bytes in unrepresented leaves
ctrlc = collections.Counter()
for _, _, _, _, _, ctrl in unrep:
    for c in ctrl: ctrlc[c] += 1
print("  control-byte histogram (unrepresented leaves):", dict(ctrlc))

print("\n== 4. logical-length proof ==")
log_leaves = []
viol = []
extra_bytes_eq_next = 0; extra_total = 0; extra_examples = []
for i in text_entries:
    d = T.read_entry(BNS, E[i]); tree = T.load_entry(d, i)
    if tree.kind != "container": continue
    leaves, nodes = T._index_leaves(tree)
    for l in leaves:
        if l.kind != "text": continue
        if l.logical:
            log_leaves.append((i, l))
            phys = len(l.raw) + 1
            lf = l.raw.count(b"\n")
            if l.node.declared_size != phys + lf:
                viol.append((i, l.path, l.rel, l.node.declared_size, phys, lf))
            # extra bytes in the original entry
            ex = d[l.rel + phys: l.rel + phys + lf]
            extra_total += lf
            # compare to the following bytes in the entry (trivially equal) - instead
            # prove the declared region extends into following bytes
            extra_examples.append((i, l.path, l.rel, phys, lf, ex.hex()[:24],
                                   l.text[-12:], d[l.rel + phys: l.rel + phys + 8].hex()))
    # also any text leaf whose declared size != physical and not logical
    for l in leaves:
        if l.kind == "text":
            phys = len(l.raw) + 1
            if l.node.declared_size != phys and not (l.node.declared_size == phys + l.raw.count(b"\n")):
                viol.append((i, l.path, "anomaly", l.node.declared_size, phys, l.raw.count(b"\n")))
print("logical leaves:", len(log_leaves), "violations:", len(viol), viol[:10])
print("extra bytes total (=#LF):", extra_total)
# entries with logical leaves
log_entries = collections.Counter(i for i, _ in log_leaves)
print("entries with logical leaves:", len(log_entries), "range:", min(log_entries), max(log_entries))
print("logical leaves per entry (sample):", list(log_entries.items())[:5])
# show proof examples: first bytes after NUL are the next sibling's/next record's bytes or zero pad
print("sample logical leaves (entry, path, rel, phys, #LF, extra_hex, text_tail, following_bytes):")
for x in extra_examples[:8]:
    print("   ", x)
# check: for each logical leaf, do the extra bytes equal the next physical bytes in the entry? (by construction yes)
# Instead test the alternative hypothesis: size = physical + #LF; verify on second occurrence: sum(declared)-sum(phys)==total LF
sum_decl = sum(l.node.declared_size for _, l in log_leaves)
sum_phys = sum(len(l.raw) + 1 for _, l in log_leaves)
sum_lf = sum(l.raw.count(b"\n") for _, l in log_leaves)
print(f"sum(declared)={sum_decl} sum(physical)={sum_phys} sum(#LF)={sum_lf} => declared-physical==#LF: {sum_decl - sum_phys == sum_lf}")
# last-child overrun examples
over = []
for i, l in log_leaves:
    # find whether the leaf's declared end exceeds its parent container's physical end
    pass

print("\n== 5. gap / trailing / empty / alignment checks ==")
gapcnt = 0; gapbytes = 0; gapnz = 0; trcnt = 0; trbytes = 0; trnz = 0
aligned = collections.Counter()
for i in text_entries:
    if mat[i]["top_kind"] == "ruby": continue
    d = T.read_entry(BNS, E[i]); tree = T.load_entry(d, i)
    # recompute gaps/trailing from pairs vs physical lengths: use children rel/span
    leaves, nodes = T._index_leaves(tree)
    for n in nodes:
        if n.kind != "container": continue
        hdr = 4 + 8 * n.count
        pos = hdr
        for k, ch in enumerate(n.children):
            off = ch.rel - n.rel
            if off > pos:
                gapcnt += 1; gapbytes += off - pos
                raw = d[n.rel + pos:n.rel + off]
                if any(raw): gapnz += 1
            pos = off + ch.span
        if pos < n.orig_len:
            trcnt += 1; trbytes += n.orig_len - pos
            raw = d[n.rel + pos:n.rel + n.orig_len]
            if any(raw): trnz += 1
        aligned[(n.align, n.align == 4)] += 1
print(f"gaps: count={gapcnt} bytes={gapbytes} nonzero={gapnz}; trailing: count={trcnt} bytes={trbytes} nonzero={trnz}")
print("containers by align:", dict(aligned))

print("\n== 6. entry 8 / event pack structure ==")
for i in [8, 1594, 1600, 2001]:
    d = T.read_entry(BNS, E[i]); tree = T.load_entry(d, i)
    leaves, nodes = T._index_leaves(tree)
    print(f"entry {i}: size={len(d)} top_count={tree.count} align={tree.align} "
          f"text={sum(1 for l in leaves if l.kind=='text')} logical={sum(1 for l in leaves if l.kind=='text' and l.logical)} "
          f"binary={sum(1 for n in nodes if n.kind=='binary')} empty={sum(1 for n in nodes if n.kind=='empty')}")
    if i == 8:
        empt = [n.path for n in nodes if n.kind == "empty"]
        print("  empty slots at top paths:", empt[:20], "count", len(empt))
        # first record leaves count
        recs = collections.Counter(l.path[0] for l in leaves if l.kind == "text")
        print("  text leaves per top record:", collections.Counter(recs.values()))

print("\n== 7. ruby packs ==")
ruby = [i for i in text_entries if mat[i]["top_kind"] == "ruby"]
print("ruby entries:", len(ruby), ruby)
# hypothesis: 2*count ints are (a,b) pairs with a<b, pairs non-overlapping? look at structure
h = collections.Counter()
for i in ruby:
    ints = mat[i]["ruby_header_ints"]; c = mat[i]["ruby_strings"]
    a = ints[:c]; b = ints[c:]
    h["count_ok"] += (len(ints) == 2 * c)
    h["a<b_all"] += all(x < y for x, y in zip(a, b))
    h["b_inc"] += all(b[k] < b[k+1] for k in range(c - 1))
    h["a_inc"] += all(a[k] < a[k+1] for k in range(c - 1))
    h["a_lt_next_a"] += all(a[k+1] > b[k] for k in range(c - 1))
print("ruby header hypothesis counts out of", len(ruby), ":", dict(h))
for i in ruby[:3] + ruby[-6:]:
    ints = mat[i]["ruby_header_ints"]; c = mat[i]["ruby_strings"]
    a = ints[:c]; b = ints[c:]
    print(f"  entry {i} c={c} pairs={list(zip(a,b))[:6]}...")

print("\n== 8. export matrix ==")
json.dump(mat, open(os.path.join(ROOT, "work", "r4", "bns_structure_matrix.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("wrote bns_structure_matrix.json")

# save coverage details
json.dump({"unrepresented_leaves": [{"entry": x[0], "path": list(x[1]), "rel": x[2], "byte_len": x[3],
                                     "text": x[4], "ctrl": x[5]} for x in unrep],
           "normal_mismatches": rep_mismatch[:100],
           "inline_bad": inline_bad[:100],
           "logical_violations": viol[:100],
           "logical_last_overrun_examples": over[:50]},
          open(os.path.join(ROOT, "work", "r4", "tree_coverage.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("wrote tree_coverage.json")
