#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extra checks: archive-level root build checks, empty strings, 1090 hit, 1050-1435 details."""
import sys, os, json, struct, collections, hashlib
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
BNS_ORIG = os.path.join(ROOT, "work", "extracted", "PS3_GAME", "USRDIR", "LINKDATA_PS3.BNS")
BNS_FULL = os.path.join(ROOT, "work", "r4", "LINKDATA_PS3.BNS.full")
sys.path.insert(0, os.path.join(ROOT, "tools", "r4"))
import bns_tree as T

def load(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
toc_o = T.parse_toc(BNS_ORIG); Eo = toc_o["entries"]
toc_f = T.parse_toc(BNS_FULL); Ef = toc_f["entries"]
STR = load(os.path.join(ROOT, "work", "r4", "strings.jsonl"))
INV = load(os.path.join(ROOT, "work", "bns", "text_inventory.jsonl"))
changed_entries = set(r["entry"] for r in STR if r["changed"] and not r["ruby"])

print("== A. archive-level checks of root build ==")
print("orig file size:", os.path.getsize(BNS_ORIG), "full file size:", os.path.getsize(BNS_FULL))
print("toc count:", toc_f["count"], "magic:", hex(toc_f["magic"]), "block:", toc_f["block"])
# offsets = 0x4000 + running align
pos = 0x4000; ok_off = True
for e in Ef:
    if e["offset"] != pos:
        ok_off = False; print("  offset mismatch", e["index"], e["offset"], pos); break
    pos += (e["size"] + 0x7FF) // 0x800 * 0x800
print("TOC offsets == 0x4000 + running 0x800 align:", ok_off, "end:", pos, "file:", os.path.getsize(BNS_FULL))
# unchanged entries byte-identical (excluding changed_entries and entry 12)
mism = []
with open(BNS_ORIG, "rb") as fo, open(BNS_FULL, "rb") as ff:
    for i, e in enumerate(Eo):
        if i in changed_entries or i == 12: continue
        fo.seek(e["offset"]); a = fo.read(e["size"])
        fe = Ef[i]
        ff.seek(fe["offset"]); b = ff.read(fe["size"])
        if a != b or len(a) != len(b): mism.append(i)
print("unchanged entries (not 600 changed, not entry12): byte mismatches:", len(mism), mism[:10])
# header + TOC same? 
with open(BNS_ORIG, "rb") as fo, open(BNS_FULL, "rb") as ff:
    ho = fo.read(0x4000); hf = ff.read(0x4000)
print("header+padding identical:", ho[:16] == hf[:16], "TOC differs entries:", sum(1 for i in range(2002) if ho[16+8*i:24+8*i] != hf[16+8*i:24+8*i]))
# tail zero padding
with open(BNS_FULL, "rb") as ff:
    ff.seek(pos); tail = ff.read()
print("tail after used:", len(tail), "all zero:", not any(tail))
# entry12 atlas check
atlas = open(os.path.join(ROOT, "work", "r4", "entry12_full.bin"), "rb").read()
print("entry12 == entry12_full.bin:", open(BNS_FULL, "rb").read()[0:0] == b"" or (lambda f: (f.seek(Ef[12]["offset"]), f.read(Ef[12]["size"]) == atlas)[1])(open(BNS_FULL, "rb")))
# changed entry sizes: root vs ours from verification json
ver = json.load(open(os.path.join(ROOT, "work", "r4", "root_build_verification.json"), encoding="utf-8"))
pe = ver["per_entry"]
print("changed entries:", len(pe), "root size > ours:", sum(1 for v in pe.values() if v.get("root_new_size", 0) > v["our_new_size"]),
      "equal:", sum(1 for v in pe.values() if v.get("root_new_size") == v["our_new_size"]),
      "root total size sum:", sum(v.get("root_new_size", 0) for v in pe.values()),
      "ours total:", sum(v["our_new_size"] for v in pe.values()),
      "orig total:", sum(v["old_size"] for v in pe.values()))

print("\n== B. empty strings / empty slots ==")
empty_text = 0; empty_entries = collections.Counter()
for i, e in enumerate(Eo):
    if i not in set(r["entry"] for r in INV): continue
    d = T.read_entry(BNS_ORIG, e)
    if i in range(1466, 1495): continue
    t = T.load_entry(d, i)
    lv, nd = T._index_leaves(t)
    for l in lv:
        if l.kind == "text" and len(l.raw) == 0:
            empty_text += 1; empty_entries[i] += 1
print("empty text leaves (size=1, NUL only):", empty_text, "by entry:", dict(empty_entries))
empty_slots = collections.Counter()
for i, e in enumerate(Eo):
    if i not in set(r["entry"] for r in INV): continue
    d = T.read_entry(BNS_ORIG, e)
    if i in range(1466, 1495): continue
    t = T.load_entry(d, i)
    lv, nd = T._index_leaves(t)
    c = sum(1 for n in nd if n.kind == "empty")
    if c: empty_slots[i] = c
print("empty container slots (size=0):", dict(empty_slots))

print("\n== C. 1594-2001 logical leaves / entries with none ==")
logical_entries = []; no_logical = []
for i in range(1594, 2002):
    d = T.read_entry(BNS_ORIG, Eo[i])
    t = T.load_entry(d, i)
    lv, nd = T._index_leaves(t)
    n = sum(1 for l in lv if l.kind == "text" and l.logical)
    if n: logical_entries.append(i)
    else: no_logical.append(i)
print("event entries:", 408, "with logical leaves:", len(logical_entries), "without:", no_logical)
# entry 8
d = T.read_entry(BNS_ORIG, Eo[8]); t = T.load_entry(d, 8); lv, nd = T._index_leaves(t)
print("entry 8: text leaves", sum(1 for l in lv if l.kind=='text'), "logical", sum(1 for l in lv if l.kind=='text' and l.logical))
# last-child logical overrun examples (declared size > parent physical end)
over = []
for i in [8] + logical_entries:
    d = T.read_entry(BNS_ORIG, Eo[i]); t = T.load_entry(d, i); lv, nd = T._index_leaves(t)
    # for each logical leaf, compute parent container rel+span; check declared end vs leaf phys + lf
    for l in lv:
        if l.kind == "text" and l.node.logical and l.node.declared_size > len(l.raw) + 1:
            pass
    # find leaves whose declared end (rel + declared_size) > entry size or > parent end
    for l in lv:
        if l.kind != "text" or not l.node.logical: continue
        de = l.rel + l.node.declared_size
        pe_ = l.node.declared_size
        # parent end: find parent container
        def find_parent(n, target):
            if n.kind == "container":
                for c in n.children:
                    if c is l.node: return n
                    r = find_parent(c, target)
                    if r is not None: return r
            return None
        par = find_parent(t, l.node)
        if par is not None and de > par.rel + par.span:
            over.append((i, list(l.path), l.rel, len(l.raw) + 1, l.raw.count(b"\n"),
                         l.node.declared_size, de - (par.rel + par.span),
                         d[par.rel + par.span:de].hex()[:16]))
print("logical leaves whose declared size overruns parent end:", len(over))
for x in over[:8]: print("  ", x)

print("\n== D. entry 1090 hit inspection ==")
d = T.read_entry(BNS_ORIG, Eo[1090]); t = T.load_entry(d, 1090)
print("entry 1090 size", len(d), "top children:", [(k, c.kind, c.rel, c.span) for k, c in enumerate(t.children)])
b = t.children[0].raw
print("binary[0] len", len(b), "first u32s:", struct.unpack(">8I", b[:32]))
# where does value 1280 occur in binary[0]
hits = [off for off in range(0, len(b) - 3, 4) if struct.unpack(">I", b[off:off+4])[0] == 1280]
print("offsets of u32 1280 in binary[0]:", hits, "context:", [b[h-8:h+12].hex() for h in hits[:2]])
print("entry 1090 text packs:", [(k, c.rel, c.span) for k, c in enumerate(t.children) if c.kind == 'container'])
# siblings 1089/1091: binary size & pack offset
for j in (1089, 1091):
    dj = T.read_entry(BNS_ORIG, Eo[j]); tj = T.load_entry(dj, j)
    bj = tj.children[0].raw
    print(f"entry {j}: top {[(k,c.kind,c.rel,c.span) for k,c in enumerate(tj.children)]}, u32 1280 in bin:",
          sum(1 for off in range(0, len(bj)-3, 4) if struct.unpack('>I', bj[off:off+4])[0] == 1280))

print("\n== E. 1050-1435 detail ==")
groups = [(1050, 1054, "mission_rule"), (1055, 1055, "stage_1055"), (1056, 1058, "mission_rule_b"),
          (1059, 1113, "stage_script"), (1315, 1358, "weapon_script"), (1359, 1361, "reward_inline"),
          (1362, 1435, "reward_script")]
inv_by = collections.defaultdict(list)
for r in INV: inv_by[r["entry"]].append(r)
for lo, hi, name in groups:
    shapes = collections.Counter(); pack_paths = collections.Counter(); n_text = n_ctrl = n_inline = 0
    bin_rels = collections.Counter()
    for i in range(lo, hi + 1):
        d = T.read_entry(BNS_ORIG, Eo[i]); t = T.load_entry(d, i); lv, nd = T._index_leaves(t)
        shapes["top=[" + ",".join(c.kind for c in t.children) + "] align=%d" % t.align] += 1
        for k, c in enumerate(t.children):
            if c.kind == "container":
                pack_paths[(k, c.count)] += 1
        for l in lv:
            if l.kind == "text":
                n_text += 1
                if any(b < 0x20 and b not in (9, 10, 13) for b in l.raw): n_ctrl += 1
        n_inline += sum(1 for r in inv_by[i] if r["path"] and r["path"][0] == "inline")
    print(f"{name} {lo}-{hi}: shapes={dict(shapes)} pack_paths(top_idx,count)={dict(pack_paths)} text_leaves={n_text} ctrl_leaves={n_ctrl} inline_rows={n_inline}")
