#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Verify R4 rebuilt BNS against expected replacements and original bytes."""
import collections, json, os, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
sys.path.insert(0, os.path.join(ROOT, "tools", "bns")); sys.path.insert(0, os.path.join(ROOT, "tools", "r4"))
import bns_build as BB
from bns_common import parse_toc
import encoding as E

def main(orig_path, new_path, mapping=None, out_path=None):
    toc0, toc1 = parse_toc(orig_path), parse_toc(new_path)
    char_map, ascii_fw = E.load_mapping(mapping or None)
    rows = [json.loads(l) for l in open(os.path.join(ROOT, "work", "r4", "strings.jsonl"), encoding="utf-8") if l.strip()]
    text_repl = {}; inline_repl = {}
    for r in rows:
        if not r["changed"] or r["ruby"]: continue
        if r["inline"]:
            b, _ = E.map_for_inline(r["new"], char_map, ascii_fw, len(r["old"].encode("cp932")))
            if b: inline_repl[r["abs"]] = b
        else:
            text_repl[r["abs"]] = E.enc(E.map_for_textpack(r["new"], char_map, ascii_fw))
    print("expected text repl", len(text_repl), "inline repl", len(inline_repl))
    stats = collections.Counter(); errs = []
    def compare(n0, n1, entry_i, eoff0, eoff1):
        if n0.kind != n1.kind:
            errs.append((entry_i, n0.abs, "kind", n0.kind, n1.kind)); return
        if n0.kind == "leaf":
            if n0.abs in text_repl:
                exp = text_repl[n0.abs] + b"\x00"
                if n1.raw != exp:
                    errs.append((entry_i, n0.abs, "leaf_bytes", len(n1.raw), len(exp), n1.text[:30], exp[:30])); stats["leaf_bad"] += 1
                else: stats["leaf_changed_ok"] += 1
            else:
                if n1.text != n0.text:
                    errs.append((entry_i, n0.abs, "leaf_text", n0.text[:30], n1.text[:30])); stats["leaf_bad"] += 1
                else: stats["leaf_same_ok"] += 1
        elif n0.kind == "binary":
            if len(n0.raw) != len(n1.raw):
                errs.append((entry_i, n0.abs, "bin_len", len(n0.raw), len(n1.raw))); return
            exp = bytearray(n0.raw)
            # inline replacements inside this binary child (orig abs range)
            for abs_off, b in inline_repl.items():
                if n0.abs <= abs_off < n0.abs + len(n0.raw):
                    rel = abs_off - n0.abs
                    exp[rel:rel + len(b)] = b
            if bytes(exp) != n1.raw:
                errs.append((entry_i, n0.abs, "bin_bytes")); stats["bin_bad"] += 1
            else:
                stats["bin_ok"] += 1
                if bytes(exp) != n0.raw: stats["bin_with_inline"] += 1
        else:
            if len(n0.children) != len(n1.children):
                errs.append((entry_i, n0.abs, "child_count", len(n0.children), len(n1.children))); return
            if [len(g) for g in n0.gaps] != [len(g) for g in n1.gaps]:
                errs.append((entry_i, n0.abs, "gap_lens"))
            for c0, c1 in zip(n0.children, n1.children):
                compare(c0, c1, entry_i, eoff0, eoff1)
    with open(orig_path, "rb") as f0, open(new_path, "rb") as f1:
        for e0, e1 in zip(toc0["entries"], toc1["entries"]):
            i = e0["index"]
            f0.seek(e0["offset"]); d0 = f0.read(e0["size"])
            f1.seek(e1["offset"]); d1 = f1.read(e1["size"])
            if i in BB.RUBY_ENTRIES or (i != 12 and i not in {r["entry"] for r in rows if r["changed"]}):
                if d0 == d1: stats["unchanged_exact"] += 1
                else: errs.append((i, "unchanged_diff", len(d0), len(d1)))
                continue
            if i == 12:
                if d0 == d1: stats["entry12_same"] += 1
                else: stats["entry12_changed"] += 1
                continue
            n0, _ = BB.parse_entry(d0, e0["offset"], i in BB.LOGICAL_ENTRIES)
            n1, _ = BB.parse_entry(d1, e1["offset"], i in BB.LOGICAL_ENTRIES)
            compare(n0, n1, i, e0["offset"], e1["offset"]); stats["entries_checked"] += 1
    print("stats", dict(stats), "errors", len(errs))
    for e in errs[:20]: print(" ERR", e)
    out_path = out_path or os.path.join(ROOT, "work", "r4", "verify_build.json")
    json.dump({"stats": dict(stats), "errors": errs[:100], "error_count": len(errs)},
              open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("new_path", nargs="?", default=os.path.join(ROOT, "work", "r4", "LINKDATA_PS3.BNS.textonly"))
    ap.add_argument("--mapping", default="")
    ap.add_argument("--out", default="")
    aa = ap.parse_args()
    main(BB.BNS, aa.new_path, aa.mapping or None, aa.out or None)
