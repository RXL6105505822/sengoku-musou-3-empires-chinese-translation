#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent verification of root's R4 BNS build + exact layout/size estimates.

Uses tools/r4/bns_tree.py + root's work/r4/strings.jsonl + tools/r4/encoding.py.
Read-only; writes only under work/r4/.
"""
import sys, os, json, struct, collections, hashlib
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
BNS_ORIG = os.path.join(ROOT, "work", "extracted", "PS3_GAME", "USRDIR", "LINKDATA_PS3.BNS")
BNS_FULL = os.path.join(ROOT, "work", "r4", "LINKDATA_PS3.BNS.full")
sys.path.insert(0, os.path.join(ROOT, "tools", "r4"))
import bns_tree as T
import encoding as E

def load(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
STR = load(os.path.join(ROOT, "work", "r4", "strings.jsonl"))
toc_o = T.parse_toc(BNS_ORIG); Eo = toc_o["entries"]
toc_f = T.parse_toc(BNS_FULL) if os.path.exists(BNS_FULL) else None
Ef = toc_f["entries"] if toc_f else None
char_map, ascii_fw = E.load_mapping()

BLOCK = 0x800; DATA_START = 0x4000
def align(x): return (x + BLOCK - 1) // BLOCK * BLOCK

def _all_nodes(root):
    out = []
    def walk(n):
        out.append(n)
        if n.kind == "container":
            for c in n.children: walk(c)
    walk(root)
    return out

# ---- 1. Build expected edits/patches per entry from strings.jsonl + encoding ----
edits_by_entry = collections.defaultdict(dict)
patches_by_entry = collections.defaultdict(list)
row_stats = collections.Counter()
row_bytes = collections.Counter()
inline_how = collections.Counter()
errors = []
for r in STR:
    if not r["changed"] or r["ruby"]:
        continue
    i = r["entry"]; rel = r["abs"] - Eo[i]["offset"]
    if r["inline"]:
        target = len(r["old"].encode("cp932"))
        b, how = E.map_for_inline(r["new"], char_map, ascii_fw, target)
        inline_how[how] += 1
        if b is None or len(b) != target:
            errors.append((i, "inline", rel, r["old"], r["new"], how)); continue
        patches_by_entry[i].append((rel, target, b))
        row_stats[(i, "inline")] += 1
        row_bytes[(i, "inline")] += len(b) - target
    else:
        try:
            m = E.map_for_textpack(r["new"], char_map, ascii_fw)
            b = E.enc(m)
        except Exception as ex:
            errors.append((i, "textpack", rel, str(ex)[:80])); continue
        oldb = r["old"].encode("cp932")
        edits_by_entry[i][tuple(r["path"])] = b
        row_stats[(i, "textpack")] += 1
        row_bytes[(i, "textpack")] += len(b) - len(oldb)
print(f"rows: textpack={sum(v for (i,m),v in row_stats.items() if m=='textpack')} "
      f"inline={sum(v for (i,m),v in row_stats.items() if m=='inline')} inline_how={dict(inline_how)} errors={len(errors)}")
for x in errors[:10]: print("  ERR", x)
changed_entries = sorted(set(edits_by_entry) | set(patches_by_entry))
print("changed entries:", len(changed_entries), "textpack entries:", len(edits_by_entry),
      "inline-only:", sorted(set(patches_by_entry) - set(edits_by_entry)))

# ---- 2. Rebuild every changed entry with our bns_tree; compare with root's built archive ----
rebuilt_ours = {}
align_stats = collections.Counter()
size_diff = []
leaf_mismatch = []
root_parse_fail = []
root_entry_match = 0; root_entry_diff_padding = 0
per_entry = {}
for i in changed_entries:
    e = Eo[i]
    orig = T.read_entry(BNS_ORIG, e)
    tree = T.load_entry(orig, i, strict=True)
    assert T.serialize(tree) == orig, ("orig roundtrip", i)
    newb = T.serialize(tree, edits=edits_by_entry.get(i), patches=patches_by_entry.get(i))
    rebuilt_ours[i] = newb
    rec = {"old_size": len(orig), "our_new_size": len(newb), "our_delta": len(newb) - len(orig),
           "text_edits": len(edits_by_entry.get(i, {})), "inline_patches": len(patches_by_entry.get(i, []))}
    if Ef is not None:
        rootb = T.read_entry(BNS_FULL, Ef[i])
        rec["root_new_size"] = len(rootb)
        rec["size_equal"] = (len(rootb) == len(newb))
        if len(rootb) == len(newb):
            if rootb == newb:
                root_entry_match += 1
                rec["bytes_equal"] = True
            else:
                root_entry_diff_padding += 1
                rec["bytes_equal"] = False
        else:
            size_diff.append((i, len(newb), len(rootb), rec["our_delta"]))
            rec["bytes_equal"] = False
        # parse root's entry leniently and compare leaf/binary content by path
        try:
            rt = T.load_entry(rootb, i, strict=False)
            lv, _ = T._index_leaves(rt)
            lv_o, _ = T._index_leaves(tree)
            exp = {}
            # expected leaf/binary raw from our rebuilt tree
            lv_n, nodes_n = T._index_leaves(T.load_entry(newb, i, strict=False))
            exp = {l.path: (l.kind, l.raw) for l in lv_n}
            for n in nodes_n:
                if n.kind == "binary":
                    exp[n.path] = ("binary", n.raw)
            got = {l.path: (l.kind, l.raw) for l in lv}
            for n in nodes_n:
                if n.kind == "container":
                    continue
            gotn = {}
            for n in _all_nodes(rt):
                if n.kind == "binary":
                    gotn[n.path] = ("binary", n.raw)
            mism = []
            for p, v in exp.items():
                if v[0] == "binary":
                    if gotn.get(p) != v: mism.append((p, "binary"))
                else:
                    if got.get(p) != v: mism.append((p, "text"))
            if mism: leaf_mismatch.append((i, mism[:5]))
            # alignment/padding diagnostics on root's entry
            bad_align = 0; nonmin_gap = 0; nonmin_trail = 0; padded_conts = 0
            for n in _all_nodes(rt):
                if n.kind != "container": continue
                if n.align != 4: continue
                padded_conts += 1
                hdr = 4 + 8 * n.count
                pos = hdr
                for k, ch in enumerate(n.children):
                    o = ch.off
                    if o % 4: bad_align += 1
                    if o > pos:
                        if (o - pos) != ((-pos) % 4):
                            nonmin_gap += 1
                    if ch.kind != "empty":
                        pos = o + ch.span
                if n.orig_len > pos:
                    if (n.orig_len - pos) != ((-pos) % 4):
                        nonmin_trail += 1
            rec["root_padded_conts"] = padded_conts
            rec["root_unaligned_children"] = bad_align
            rec["root_nonmin_gap"] = nonmin_gap
            rec["root_nonmin_trailing"] = nonmin_trail
            align_stats["padded_conts"] += padded_conts
            align_stats["unaligned_children"] += bad_align
            align_stats["nonmin_gap"] += nonmin_gap
            align_stats["nonmin_trailing"] += nonmin_trail
        except Exception as ex:
            root_parse_fail.append((i, str(ex)[:120]))
    per_entry[i] = rec
print(f"root built entry vs ours: bytes_equal={root_entry_match} bytes_diff_padding={root_entry_diff_padding} "
      f"size_diff={len(size_diff)} root_parse_fail={len(root_parse_fail)} leaf_mismatch={len(leaf_mismatch)}")
if size_diff: print("  size_diff sample:", size_diff[:10])
if root_parse_fail: print("  parse_fail:", root_parse_fail[:10])
if leaf_mismatch: print("  leaf_mismatch:", leaf_mismatch[:5])
print("root rebuilt-entry alignment diagnostics:", dict(align_stats))

# ---- 3. Layout / total size ----
orig_layout_used = DATA_START + sum(align(e["size"]) for e in Eo)
ours_sizes = {e["index"]: e["size"] for e in Eo}
for i, b in rebuilt_ours.items(): ours_sizes[i] = len(b)
ours_used = DATA_START + sum(align(ours_sizes[e["index"]]) for e in Eo)
file_size = os.path.getsize(BNS_ORIG)
res = {"orig_file_size": file_size, "orig_layout_used": orig_layout_used,
       "ours_layout_used": ours_used, "ours_layout_delta": ours_used - orig_layout_used}
if Ef is not None:
    root_used = DATA_START + sum(align(e["size"]) for e in Ef)
    root_toc_ok = all(Ef[k]["size"] == Eo[k]["size"] for k in range(2002) if k not in rebuilt_ours and k != 12)
    res.update({"root_layout_used": root_used, "root_layout_delta": root_used - orig_layout_used,
                "root_file_size": os.path.getsize(BNS_FULL),
                "root_spare_to_orig_size": file_size - root_used,
                "root_toc_offsets_aligned": all(e["offset"] % BLOCK == 0 for e in Ef),
                "root_untouched_sizes_ok": root_toc_ok,
                "root_used_matches_build_stats": root_used == 2611425280})
print("\n== layout ==")
for k, v in res.items(): print(f"  {k}: {v}")
print("  entry byte delta (sum new-old for changed):", sum(per_entry[i]["our_delta"] for i in changed_entries),
      "root:", sum(per_entry[i].get("root_new_size", 0) - per_entry[i]["old_size"] for i in changed_entries))
print("  block-rounded delta: ours", ours_used - orig_layout_used,
      "root", (DATA_START + sum(align(e['size']) for e in Ef)) - orig_layout_used if Ef else None)

# ---- 4. per-category / per-entry deltas ----
INV = load(os.path.join(ROOT, "work", "bns", "text_inventory.jsonl"))
row_entry = {(r["entry"], tuple(r["path"]), r["rel_offset"]): r for r in INV}
cat_delta = collections.Counter(); cat_rows = collections.Counter(); cat_entries = collections.defaultdict(set)
for r in STR:
    if not r["changed"] or r["ruby"]: continue
    i = r["entry"]; c = r["category"]; cat_entries[c].add(i)
    rel = r["abs"] - Eo[i]["offset"]
    if r["inline"]:
        target = len(r["old"].encode("cp932"))
        b, _ = E.map_for_inline(r["new"], char_map, ascii_fw, target)
        d = len(b) - target if b else 0
        cat_rows[(c, "inline")] += 1
    else:
        m = E.map_for_textpack(r["new"], char_map, ascii_fw); b = E.enc(m)
        d = len(b) - len(r["old"].encode("cp932"))
        cat_rows[(c, "textpack")] += 1
    cat_delta[c] += d
print("\n== per-category changed rows / encoded byte delta ==")
for c in sorted(cat_rows):
    pass
for c in sorted(set(k[0] for k in cat_rows)):
    print(f"  {c:24s} entries={len(cat_entries[c]):3d} rows={sum(v for (cc,m),v in cat_rows.items() if cc==c):5d} "
          f"byte_delta={cat_delta[c]:+7d}")
print("  TOTAL encoded byte delta:", sum(cat_delta.values()))

# ---- 5. compare with work/r4/analysis.json estimate ----
ana = json.load(open(os.path.join(ROOT, "work", "r4", "analysis.json"), encoding="utf-8"))
ana_delta = {e: d for e, d in ana["entry_deltas"]}
ana_sizes = {e["index"]: e["size"] for e in Eo}
for i, d in ana_delta.items(): ana_sizes[i] += d
ana_used = DATA_START + sum(align(ana_sizes[e["index"]]) for e in Eo)
print("\n== analysis.json (elen) estimate ==")
print("  sum(entry_deltas)=", sum(ana_delta.values()), "layout_used=", ana_used,
      "layout_delta=", ana_used - orig_layout_used)

# ---- 6. export ----
out = {
    "rows": {"textpack": sum(v for (i,m),v in row_stats.items() if m=='textpack'),
             "inline": sum(v for (i,m),v in row_stats.items() if m=='inline'),
             "inline_how": dict(inline_how), "errors": errors[:50]},
    "changed_entries": len(changed_entries),
    "textpack_entries": len(edits_by_entry),
    "inline_only_entries": sorted(set(patches_by_entry) - set(edits_by_entry)),
    "root_vs_ours": {"bytes_equal": root_entry_match, "bytes_diff_padding": root_entry_diff_padding,
                     "size_diff": size_diff[:20], "root_parse_fail": root_parse_fail[:20],
                     "leaf_mismatch": leaf_mismatch[:20],
                     "root_alignment_diagnostics": dict(align_stats)},
    "layout": res,
    "encoded_byte_delta_total": sum(cat_delta.values()),
    "category": {c: {"entries": len(cat_entries[c]),
                     "rows": sum(v for (cc,m),v in cat_rows.items() if cc==c),
                     "byte_delta": cat_delta[c]} for c in sorted(set(k[0] for k in cat_rows))},
    "analysis_json_estimate": {"sum_entry_deltas": sum(ana_delta.values()),
                                "layout_used": ana_used, "layout_delta": ana_used - orig_layout_used},
    "per_entry": {str(k): v for k, v in per_entry.items()},
}
json.dump(out, open(os.path.join(ROOT, "work", "r4", "root_build_verification.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("\nwrote root_build_verification.json")
