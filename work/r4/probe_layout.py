#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Exploratory probe of BNS text-entry structure for R4 tree rebuild."""
import sys, os, json, struct, collections
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
BNS = os.path.join(ROOT, "work", "extracted", "PS3_GAME", "USRDIR", "LINKDATA_PS3.BNS")
sys.path.insert(0, os.path.join(ROOT, "tools", "bns"))
import bns_text as B

def load(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
INV = load(os.path.join(ROOT, "work", "bns", "text_inventory.jsonl"))
CATS = json.load(open(os.path.join(ROOT, "work", "bns", "category_summary.json"), encoding="utf-8"))
toc = B.parse_toc(BNS)
E = toc["entries"]
text_entries = sorted(set(r["entry"] for r in INV))
print("text entries:", len(text_entries))
bycat = {}
for r in INV:
    bycat.setdefault(r["category"], set()).add(r["entry"])
for c, s in bycat.items():
    print(f"  {c:24s} entries={len(s)} range={min(s)}..{max(s)}")

# read all text entries
data = {}
f = open(BNS, "rb")
for i in text_entries:
    e = E[i]
    f.seek(e["offset"]); data[i] = f.read(e["size"])
f.close()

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

def probe(seg, depth=0, path=(), maxdepth=8):
    """Return dict describing node."""
    pairs = try_container(seg) if depth < maxdepth else None
    if pairs is not None:
        n = len(seg)
        gaps = []
        prev_end = 4 + 8 * len(pairs)
        for k, (o, s) in enumerate(pairs):
            if o > prev_end: gaps.append((k, prev_end, o - prev_end))
            if o < prev_end: gaps.append((k, o, ("overlap", prev_end - o)))
            prev_end = o + s
        trailing = n - prev_end
        kids = []
        for k, (o, s) in enumerate(pairs):
            child = seg[o:min(o+s, n)]
            kids.append(probe(child, depth+1, path+(k,), maxdepth))
        return {"kind": "container", "count": len(pairs), "n": n, "hdr_end": 4+8*len(pairs),
                "gaps": gaps, "trailing": trailing, "kids": kids, "pairs": pairs,
                "path": path}
    # leaf candidate
    end = seg.find(b"\x00")
    raw = seg if end < 0 else seg[:end]
    extra = b"" if end < 0 else seg[end+1:]
    info = {"kind": "leaf", "n": len(seg), "nul": end, "raw": raw, "extra": extra,
            "path": path, "decodable": None, "is_text": False, "text": None}
    if end == 0:
        info["is_text"] = True; info["text"] = ""; info["decodable"] = True
    elif raw:
        try:
            t = raw.decode("cp932")
            info["decodable"] = True
            info["text"] = t
            info["is_text"] = B.is_text_bytes(raw)
        except UnicodeDecodeError:
            info["decodable"] = False
    return info

def summary(node, acc, depth=0):
    if node["kind"] == "leaf":
        key = ("leaf", depth, node["n"], node["nul"], len(node["extra"]))
        acc["leaves"].append({"depth": depth, "n": node["n"], "nul": node["nul"],
                              "extra_len": len(node["extra"]), "is_text": node["is_text"],
                              "path": list(node["path"])})
        if node["extra"] and node["is_text"]:
            acc["extra_examples"].append({"path": list(node["path"]), "n": node["n"],
                                          "nul": node["nul"], "extra": node["extra"].hex()[:64],
                                          "extra_len": len(node["extra"]),
                                          "text": (node["text"] or "")[:30]})
    else:
        acc["containers"] += 1
        acc["max_depth"] = max(acc["max_depth"], depth)
        for g in node["gaps"]:
            acc["gaps"].append({"path": list(node["path"]), "gap": g})
        if node["trailing"]:
            acc["trailing"].append({"path": list(node["path"]), "trailing": node["trailing"]})
        for k in node["kids"]:
            summary(k, acc, depth+1)

# classify top-level per entry
stats = {}
agg = collections.defaultdict(lambda: {"containers": 0, "max_depth": 0, "gaps": [], "trailing": [],
                                       "leaves": [], "extra_examples": []})
shapes = collections.Counter()
for i in text_entries:
    d = data[i]
    node = probe(d)
    acc = {"containers": 0, "max_depth": 0, "gaps": [], "trailing": [], "leaves": [], "extra_examples": []}
    summary(node, acc)
    kind = node["kind"]
    if kind == "container":
        child_kinds = "".join("C" if k["kind"] == "container" else "L" for k in node["kids"])
        shape = f"top=container n={node['count']} kids={child_kinds[:20]}{'...' if len(child_kinds)>20 else ''}"
        # compress child kinds run-length
        rl = []
        for ch in child_kinds:
            if rl and rl[-1][0] == ch: rl[-1][1] += 1
            else: rl.append([ch, 1])
        shape = f"top=C n={node['count']} kids=" + ",".join(f"{a}{b}" for a, b in rl)
    else:
        shape = f"top=L n={node['n']} nul={node['nul']} extra={len(node['extra'])} text={node['is_text']}"
    cat = bycat
    cats = sorted(c for c, s in bycat.items() if i in s)
    stats[i] = {"shape": shape, "cats": cats,
                "containers": acc["containers"], "max_depth": acc["max_depth"],
                "n_gaps": len(acc["gaps"]), "gap_bytes": sum(g["gap"][2] if isinstance(g["gap"][2], int) else 0 for g in acc["gaps"]),
                "trailing": acc["trailing"], "n_leaves": len(acc["leaves"]),
                "leaf_n": collections.Counter(x["n"] for x in acc["leaves"]),
                "extra_examples": acc["extra_examples"][:2],
                "gaps_sample": acc["gaps"][:3],
                "n_extra": sum(1 for x in acc["leaves"] if x["extra_len"] and x["is_text"]),
                "extra_sizes": collections.Counter(x["extra_len"] for x in acc["leaves"] if x["extra_len"] and x["is_text"]),
                "leaf_isdepth": collections.Counter(x["depth"] for x in acc["leaves"]),
                }
    shapes[shape.split(" n=")[0]] += 1

print("\n== top-level kind ==", shapes)
print("\n== per-entry compact (shape, cats) ==")
for i in text_entries:
    s = stats[i]
    print(f"{i:4d} {s['cats']} {s['shape']} | leaves={s['n_leaves']} depth={s['max_depth']} gaps={s['n_gaps']}/{s['gap_bytes']} trail={s['trailing']} extra={s['n_extra']}")

# aggregate anomalies
print("\n== anomaly summary ==")
tot_gaps = sum(s["n_gaps"] for s in stats.values())
print("entries with gaps:", sum(1 for s in stats.values() if s["n_gaps"]), "total gaps:", tot_gaps)
print("entries with trailing:", sum(1 for s in stats.values() if s["trailing"]))
for i in text_entries:
    s = stats[i]
    if s["trailing"] or s["gap_bytes"]:
        print(" ", i, "trail=", s["trailing"], "gaps=", s["gaps_sample"])
print("\n== entries with extra bytes on leaves ==")
for i in text_entries:
    s = stats[i]
    if s["n_extra"]:
        print(" ", i, "n_extra=", s["n_extra"], "examples=", s["extra_examples"][:1])

json.dump({str(k): v for k, v in stats.items()}, open(os.path.join(ROOT, "work", "r4", "probe_stats.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
