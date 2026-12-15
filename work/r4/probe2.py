#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Refined structure probe: classify containers / text leaves / binary leaves / empty slots."""
import sys, os, json, struct, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
BNS = os.path.join(ROOT, "work", "extracted", "PS3_GAME", "USRDIR", "LINKDATA_PS3.BNS")
sys.path.insert(0, os.path.join(ROOT, "tools", "bns"))
import bns_text as B

def load(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
INV = load(os.path.join(ROOT, "work", "bns", "text_inventory.jsonl"))
toc = B.parse_toc(BNS); E = toc["entries"]
text_entries = sorted(set(r["entry"] for r in INV))
inv_by_entry = collections.defaultdict(list)
for r in INV: inv_by_entry[r["entry"]].append(r)

f = open(BNS, "rb")
data = {}
for i in text_entries:
    e = E[i]; f.seek(e["offset"]); data[i] = f.read(e["size"])
f.close()

RUBY_RANGE = set(range(1466, 1495))
LOGICAL_RANGE = set([8]) | set(range(1594, 2002))

def try_container(seg):
    n = len(seg)
    if n < 12: return None
    c = struct.unpack(">I", seg[:4])[0]
    if c < 1 or c > 5000 or 4 + 8 * c > n: return None
    pairs = [struct.unpack(">II", seg[4+8*k:12+8*k]) for k in range(c)]
    if pairs[0][0] != 4 + 8 * c: return None
    offs = [p[0] for p in pairs]
    if any(offs[k] > offs[k+1] for k in range(c-1)): return None
    if offs[-1] > n: return None
    for o, s in pairs:
        if o + s > n + 64: return None
        if o == n and s != 0: return None
    return pairs

def parse_node(seg, depth=0, path=(), stats=None):
    """Try container; else leaf classification. Returns node dict."""
    pairs = try_container(seg) if depth < 8 else None
    if pairs is not None:
        n = len(seg)
        node = {"kind": "container", "count": len(pairs), "len": n, "path": list(path),
                "pairs": pairs, "kids": [], "gaps": [], "trailing": b""}
        prev_end = 4 + 8 * len(pairs)
        for k, (o, s) in enumerate(pairs):
            if o < prev_end:
                node["gaps"].append(("OVERLAP", k, o, prev_end - o))
            elif o > prev_end:
                node["gaps"].append(("GAP", k, prev_end, o - prev_end, seg[prev_end:o]))
            if s == 0:
                node["kids"].append({"kind": "empty", "path": list(path)+[k], "off": o, "s": s})
                prev_end = max(prev_end, o)
                continue
            child = seg[o:min(o+s, n)]
            kid = parse_node(child, depth+1, path+(k,), stats)
            kid["off"] = o; kid["s"] = s
            node["kids"].append(kid)
            phys = phys_len(kid)
            prev_end = o + phys
        if prev_end < n:
            node["trailing"] = seg[prev_end:]
        elif prev_end > n:
            node["trailing"] = ("OVERFLOW", prev_end - n)
        return node
    # leaf
    n = len(seg)
    end = seg.find(b"\x00")
    info = {"kind": "binary", "len": n, "path": list(path), "nul": end}
    if end == 0 and n == 1:
        info.update({"kind": "text", "raw": b"", "text": "", "logical": False})
        return info
    if end > 0:
        raw = seg[:end]
        try:
            t = raw.decode("cp932")
            ok = True
        except UnicodeDecodeError:
            ok = False; t = None
        if ok:
            lf = raw.count(b"\n")
            if n == end + 1 or (lf > 0 and n == end + 1 + lf):
                info.update({"kind": "text", "raw": raw, "text": t, "nul": end,
                             "phys": end + 1, "lf": lf,
                             "logical_match": (lf > 0 and n == end + 1 + lf)})
                return info
    info["raw"] = seg
    return info

def phys_len(kid):
    if kid["kind"] == "empty": return 0
    if kid["kind"] == "text": return kid["nul"] + 1
    return kid["len"]

def dump_summary(node, acc):
    k = node["kind"]
    if k == "container":
        acc["containers"] += 1; acc["max_depth"] = max(acc["max_depth"], len(node["path"]))
        for g in node["gaps"]:
            acc["gaps"].append((node["path"], g))
        if isinstance(node["trailing"], tuple): acc["overflow"].append((node["path"], node["trailing"]))
        elif node["trailing"]: acc["trailing"].append((node["path"], len(node["trailing"]), node["trailing"][:16]))
        for kid in node["kids"]: dump_summary(kid, acc)
    elif k == "text":
        acc["text"] += 1
        acc["text_logical"] += 1 if node.get("logical_match") else 0
        acc["text_with_ctrl"] += 1 if any(b < 0x20 and b not in (0x09,0x0a,0x0d) for b in node["raw"]) else 0
    elif k == "binary":
        acc["binary"] += 1; acc["binary_bytes"] += node["len"]
    else:
        acc["empty"] += 1

# pass 1: structure stats
per_entry = {}
for i in text_entries:
    d = data[i]
    if i in RUBY_RANGE:
        per_entry[i] = {"kind": "ruby", "len": len(d)}
        continue
    acc = {"containers": 0, "max_depth": 0, "gaps": [], "trailing": [], "overflow": [],
           "text": 0, "text_logical": 0, "text_with_ctrl": 0, "binary": 0, "binary_bytes": 0, "empty": 0}
    node = parse_node(d, 0, ())
    dump_summary(node, acc)
    acc["kind"] = node["kind"]; acc["top_count"] = node.get("count")
    per_entry[i] = acc
    per_entry[i]["_node"] = node

print("== summary by entry-kind ==")
print("ruby entries:", sum(1 for i in text_entries if i in RUBY_RANGE))
print("non-ruby top kind:", collections.Counter(per_entry[i]["kind"] for i in text_entries if i not in RUBY_RANGE))

# gap/trailing analysis
gap_total = 0; gap_nonzero = []
trail_total = 0; trail_nonzero = []
gap_align4 = 0; gap_other = []
for i, a in per_entry.items():
    if i in RUBY_RANGE: continue
    for path, g in a["gaps"]:
        if g[0] == "GAP":
            _, k, st, ln, raw = g
            gap_total += ln
            if any(raw): gap_nonzero.append((i, path, k, st, ln, raw[:16].hex()))
            if (st + ln) % 4 == 0: gap_align4 += 1
            else: gap_other.append((i, path, k, st, ln, raw.hex()))
        else:
            gap_other.append((i, path, g))
    for path, ln, raw in a["trailing"]:
        if isinstance(raw, tuple): continue
        trail_total += ln
        if any(raw): trail_nonzero.append((i, path, ln, raw[:16].hex()))
print(f"gaps: total={len([1 for a in per_entry.values() if '_node' in a for _ in a['gaps']])} bytes={gap_total} nonzero={len(gap_nonzero)} align4_end={gap_align4} other={len(gap_other)}")
print("gap_nonzero sample:", gap_nonzero[:10])
print("gap_other sample:", gap_other[:15])
print(f"trailing: entries={sum(1 for a in per_entry.values() if '_node' in a and a['trailing'])} bytes={trail_total} nonzero={len(trail_nonzero)}")
print("trail_nonzero sample:", trail_nonzero[:10])
print("overflow:", [(i, a["overflow"]) for i, a in per_entry.items() if a.get("overflow")][:20])

# Check alignment hypothesis: containers with any gap/trailing => child offsets align4? 
aligned_sets = collections.Counter()
for i, a in per_entry.items():
    if "_node" not in a: continue
    for path, g in a["gaps"]:
        pass
# per container: inspect from node tree
def walk_containers(node, out):
    if node["kind"] == "container":
        out.append(node)
        for kid in node["kids"]: walk_containers(kid, out)
    return out
rules = collections.Counter()
for i in text_entries:
    if i in RUBY_RANGE: continue
    node = per_entry[i]["_node"]
    for c in walk_containers(node, []):
        n = c["len"]; offs = [k.get("off") for k in c["kids"]]
        nonempty = [(k, k.get("off")) for k in c["kids"] if k["kind"] != "empty"]
        hs = 4 + 8 * c["count"]
        has_pad = bool(c["gaps"]) or bool(c["trailing"])
        all4 = all((o % 4 == 0) for _, o in nonempty) and (not isinstance(c["trailing"], tuple)) and (n % 4 == 0) and (hs % 4 == 0)
        any4 = any((o % 4 == 0) for _, o in nonempty)
        # classify gap pattern: gaps are exactly to align next child to 4 or 8 or 16
        def fits(align):
            if hs % align != 0: return False
            if n % align != 0: return False
            for k in c["kids"]:
                if k["kind"] == "empty": continue
                if k["off"] % align != 0: return False
            # check gap lengths are minimal to next aligned offset
            for g in c["gaps"]:
                if g[0] != "GAP": return False
                kk, st, ln = g[1], g[2], g[3]
                nxt = c["kids"][kk]["off"]
                exp = (-st) % align
                if ln != exp: return False
            return True
        tag = []
        for al in (4, 8, 16, 2):
            if fits(al): tag.append(al)
        rules[(has_pad, tuple(tag), n % 4 == 0, all4)] += 1

print("\n== container padding rules (has_pad, align candidates, len%4==0, all children 4-aligned) ==")
for k, v in rules.most_common(20):
    print(" ", k, v)

# save per-entry structural summary
out = {}
for i in text_entries:
    a = per_entry[i]
    if i in RUBY_RANGE:
        out[i] = {"kind": "ruby", "len": a["len"]}
    else:
        out[i] = {k: v for k, v in a.items() if k != "_node"}
        out[i]["gap_count"] = len(a["gaps"]); del out[i]["gaps"]
        out[i]["trail"] = [(p, ln) for p, ln, _r in a["trailing"]]
        del out[i]["trailing"]
json.dump(out, open(os.path.join(ROOT, "work", "r4", "probe2_stats.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# ---- pass 2: text leaf vs inventory mapping, and binary inline scan ----
print("\n== text leaves not represented in inventory (by entry) ==")
missing = collections.defaultdict(list)
phys_formula = collections.Counter()
for i in text_entries:
    if i in RUBY_RANGE: continue
    node = per_entry[i]["_node"]
    rows = inv_by_entry[i]
    # map inventory rows by abs rel offset
    inv_rels = sorted(r["rel_offset"] for r in rows)
    leaves = []
    def collect(n):
        if n["kind"] == "container":
            for kid in n["kids"]: collect(kid)
        elif n["kind"] == "text":
            leaves.append(n)
        elif n["kind"] == "binary":
            leaves.append(n)
    collect(node)
    # text leaf formulas
    def walkc(n, base):
        if n["kind"] == "container":
            for kid in n["kids"]:
                walkc(kid, base + kid.get("off", 0))
        elif n["kind"] == "text":
            off = base
            phys = n["nul"] + 1
            s = n.get("s")
            lf = n["raw"].count(b"\n")
            if s == phys: phys_formula["physical"] += 1
            elif s == phys + lf: phys_formula["logical_lf"] += 1
            elif s == phys + lf and lf == 0: phys_formula["both"] += 1
            else: phys_formula["other"] += 1
            # is it covered by an inventory row? (inventory abs = entry_off + rel; rel = off)
            hit = [r for r in rows if r["rel_offset"] >= off and r["rel_offset"] < off + phys and r["path"] != ["inline", 0]]
            # actually match by start offset
            starts = [r for r in rows if r["rel_offset"] == off]
            if not starts:
                missing[i].append({"off": off, "phys": phys, "s": s, "text": n["text"][:60],
                                   "ctrl": [hex(b) for b in n["raw"] if b < 0x20 and b not in (9,10,13)][:8]})
    walkc(node, 0)
print("text leaf size formula counts:", phys_formula)
tot_missing = sum(len(v) for v in missing.values())
print("entries with unrepresented text leaves:", len(missing), "leaves:", tot_missing)
for i in sorted(missing)[:40]:
    print(" entry", i, "n=", len(missing[i]), "examples:", missing[i][:3])

# map inline inventory rows to containing node
print("\n== inline rows mapping (1050-1435) ==")
inline_total = 0; inline_in_text = 0; inline_in_binary = 0
inline_in_binary_rows = []
inline_in_text_rows = []
for i in range(1050, 1436):
    if i not in per_entry: continue
    node = per_entry[i]["_node"]
    rows = [r for r in inv_by_entry[i] if r["path"] and r["path"][0] == "inline"]
    if not rows: continue
    # collect leaf physical spans with cumulative abs
    spans = []
    def collect2(n, base):
        if n["kind"] == "container":
            for kid in n["kids"]:
                collect2(kid, base + kid.get("off", 0))
        elif n["kind"] == "text":
            spans.append(("text", base, n["nul"] + 1, n))
        elif n["kind"] == "binary":
            spans.append(("binary", base, n["len"], n))
    collect2(node, 0)
    for r in rows:
        inline_total += 1
        off = r["rel_offset"]
        hit = [s for s in spans if s[1] <= off < s[1] + s[2]]
        if hit:
            if hit[0][0] == "text":
                inline_in_text += 1; inline_in_text_rows.append((i, off, r["text"][:30], len(hit[0][3]["text"])))
            else:
                inline_in_binary += 1; inline_in_binary_rows.append((i, off, r["text"][:30], hit[0][0]))
        else:
            inline_in_binary += 1; inline_in_binary_rows.append((i, off, r["text"][:30], "NOHIT"))
print(f"inline rows total={inline_total} in_text_leaf={inline_in_text} in_binary_or_nohit={inline_in_binary}")
print("in_binary examples:", inline_in_binary_rows[:20])

# binary leaf scan for Japanese runs
def scan_jp(b):
    out = []
    i = 0; n = len(b)
    while i < n:
        st = i
        while i < n:
            x = b[i]
            if x in (0x0a, 0x0d, 0x09): i += 1; continue
            if 0x20 <= x < 0x7f: i += 1; continue
            if 0x81 <= x <= 0x9f or 0xe0 <= x <= 0xef:
                if i + 1 < n and 0x40 <= b[i+1] <= 0xfc and b[i+1] != 0x7f:
                    i += 2; continue
                break
            if 0xa1 <= x <= 0xdf: i += 1; continue
            break
        if i - st >= 4:
            seg = b[st:i]
            try: t = seg.decode("cp932")
            except UnicodeDecodeError: t = None
            if t:
                jp = sum(1 for ch in t if "\u3000" <= ch <= "\u30ff" or "\u4e00" <= ch <= "\u9fff" or "\uff01" <= ch <= "\uff60")
                if jp >= 2: out.append((st, seg, t))
        if i == st: i += 1
    return out

print("\n== Japanese runs inside binary leaves (1050-1435 + all text entries) ==")
bin_hits = []
for i in text_entries:
    if i in RUBY_RANGE: continue
    node = per_entry[i]["_node"]
    spans = []
    def collectb(n, base):
        if n["kind"] == "container":
            for kid in n["kids"]: collectb(kid, base + kid.get("off", 0))
        elif n["kind"] == "binary":
            spans.append((base, n["len"], n))
    collectb(node, 0)
    inv_offs = set(r["rel_offset"] for r in inv_by_entry[i])
    for base, ln, nd in spans:
        for st, seg, t in scan_jp(nd.get("raw", b"")) if "raw" in nd else []:
            pass
    # binary nodes don't keep raw; re-read from entry data
    for base, ln, nd in spans:
        raw = data[i][base:base+ln]
        for st, seg, t in scan_jp(raw):
            absrel = base + st
            # covered by any inline row?
            covered = any(r["rel_offset"] <= absrel < r["rel_offset"] + r["byte_len"] + 1 for r in inv_by_entry[i])
            if not covered:
                bin_hits.append((i, absrel, ln, t[:40]))
print("uncovered jp runs in binary leaves:", len(bin_hits))
for x in bin_hits[:30]: print("  ", x)

json.dump({"missing_text_leaves": {str(k): v for k, v in missing.items()},
           "inline_in_binary": inline_in_binary_rows[:100],
           "binary_uncovered_jp": bin_hits[:100]},
          open(os.path.join(ROOT, "work", "r4", "probe2_cov.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
