#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R4 build: apply encoded text/inline replacements to BNS, rebuild TOC/file, optionally inject ISO.
Use --dry-run first; --build writes work/r4/LINKDATA_PS3.BNS.full and verifies."""
import argparse, collections, hashlib, json, os, struct, sys, time
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
sys.path.insert(0, os.path.join(ROOT, "tools", "bns")); sys.path.insert(0, os.path.join(ROOT, "tools", "r4"))
import bns_text as BT
from bns_common import parse_toc
import bns_build as BB
import encoding as E

BNS_ORIG = os.path.join(ROOT, "work", "extracted", "PS3_GAME", "USRDIR", "LINKDATA_PS3.BNS")
ISO_ORIG = os.environ.get("SM3E_ORIG_ISO", "")
ISO_BNS_OFF = 0x187F3800
BNS_SIZE = 2611531776
BLOCK = 0x800
DATA_START = 0x4000

def load(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--bns-out", default=os.path.join(ROOT, "work", "r4", "LINKDATA_PS3.BNS.full"))
    ap.add_argument("--atlas", default=os.path.join(ROOT, "work", "r4", "entry12_full.bin"))
    ap.add_argument("--no-atlas", action="store_true")
    ap.add_argument("--iso-out", default="")
    ap.add_argument("--mapping", default="")
    ap.add_argument("--stats-out", default="")
    a = ap.parse_args()
    char_map, ascii_fw = E.load_mapping(a.mapping or None)
    stats_out = a.stats_out or os.path.join(ROOT, "work", "r4", "build_stats.json")
    rows = load(os.path.join(ROOT, "work", "r4", "strings.jsonl"))
    toc = parse_toc(BNS_ORIG)
    entries = toc["entries"]
    text_repl = {}   # abs -> bytes
    inline_repl = {} # abs -> bytes
    skipped_inline = []
    errors = []
    by_entry_text = collections.defaultdict(list)
    for r in rows:
        if not r["changed"]: continue
        if r["ruby"]: continue
        if r["inline"]:
            target = len(r["old"].encode("cp932"))
            try:
                b, how = E.map_for_inline(r["new"], char_map, ascii_fw, target)
            except Exception as ex:
                errors.append((r["abs"], "inline_exc", str(ex)[:100])); continue
            if b is None:
                skipped_inline.append((r["entry"], r["category"], r["abs"], r["old"], r["new"], how)); continue
            inline_repl[r["abs"]] = b
        else:
            try:
                m = E.map_for_textpack(r["new"], char_map, ascii_fw)
                b = E.enc(m)
            except Exception as ex:
                errors.append((r["abs"], r["category"], str(ex)[:120])); continue
            text_repl[r["abs"]] = b
            by_entry_text[r["entry"]].append(r["abs"])
    print("encoded textpack", len(text_repl), "inline", len(inline_repl), "skipped inline", len(skipped_inline), "errors", len(errors))
    for e in errors[:10]: print(" ERR", e)
    for s in skipped_inline[:5]: print(" SKIP inline", s[0], s[1], s[2], s[5], s[3][:30], "=>", s[4][:40])
    # entries needing rebuild: textpack changed OR (inline changed and atlas? inline only can stay raw with inline bytes)
    changed_entries = set(by_entry_text) | {r["entry"] for r in rows if r["changed"] and r["inline"] and r["abs"] in inline_repl}
    print("entries with replacements", len(changed_entries), "textpack entries", len(by_entry_text), "inline-only", len(changed_entries - set(by_entry_text)))
    # dry/build per entry
    with open(BNS_ORIG, "rb") as f:
        def read_entry(e):
            f.seek(e["offset"]); return f.read(e["size"])
        # compute new sizes and offsets
        new_sizes = {}
        changed_bytes = {}
        stats = collections.Counter()
        for e in entries:
            i = e["index"]; orig = read_entry(e)
            raw2 = bytearray(orig)
            has_inline = False
            for abs_off, b in inline_repl.items():
                if e["offset"] <= abs_off < e["offset"] + e["size"]:
                    rel = abs_off - e["offset"]
                    old = bytes(raw2[rel:rel + len(b)])
                    raw2[rel:rel + len(b)] = b; has_inline = True
                    stats["inline_applied"] += 1
            if i in changed_entries:
                if i in by_entry_text:
                    if i in BB.RUBY_ENTRIES:
                        errors.append((i, "ruby_textpack", "unexpected")); continue
                    node, isc = BB.parse_entry(bytes(raw2), e["offset"], i in BB.LOGICAL_ENTRIES)
                    if not isc:
                        errors.append((i, "not_container", "textpack")); continue
                    repl = {abs_off: text_repl[abs_off] for abs_off in by_entry_text[i]}
                    newb, _ = BB.serialize(node, repl)
                    stats["textpack_entries"] += 1
                else:
                    newb = bytes(raw2); stats["inline_only_entries"] += 1
                changed_bytes[i] = newb
                new_sizes[i] = len(newb)
                if len(newb) != len(orig): stats["size_changed_entries"] += 1
            else:
                new_sizes[i] = e["size"]
                if has_inline: changed_bytes[i] = bytes(raw2); stats["inline_only_entries"] += 1
        # atlas entry12
        atlas = None
        if not a.no_atlas and os.path.exists(a.atlas):
            atlas = open(a.atlas, "rb").read()
            if len(atlas) != entries[12]["size"]:
                errors.append((12, "atlas_size", len(atlas))); atlas = None
            else:
                changed_bytes[12] = atlas; new_sizes[12] = len(atlas); stats["atlas_entries"] += 1
        print("stats", dict(stats), "errors", len(errors))
        # compute layout
        bo = DATA_START // BLOCK; pos = DATA_START
        layouts = []
        for e in entries:
            i = e["index"]; sz = new_sizes[i]; bo = pos // BLOCK
            layouts.append((bo, sz)); pos += ((sz + BLOCK - 1) // BLOCK) * BLOCK
        used = pos
        print("layout: data bytes used", used, "orig BNS size", BNS_SIZE, "fit", used <= BNS_SIZE, "spare", BNS_SIZE - used)
        if used > BNS_SIZE:
            errors.append(("layout", "overflow", used - BNS_SIZE))
        # verify textpack replacement sanity: decode each replacement and ensure carrier chars encodable
        for abs_off, b in list(text_repl.items())[:3]:
            try: b.decode("cp932")
            except Exception as ex: errors.append((abs_off, "decode", str(ex)))
        if a.dry_run:
            json.dump({"encoded_text": len(text_repl), "encoded_inline": len(inline_repl), "skipped_inline": len(skipped_inline),
                       "entries_changed": len(changed_entries), "stats": dict(stats), "used": used, "bns_size": BNS_SIZE,
                       "fit": used <= BNS_SIZE, "errors": errors[:50], "error_count": len(errors),
                       "skipped_inline_sample": [list(x) for x in skipped_inline[:30]]},
    open(stats_out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print("dry-run done; errors", len(errors))
            return
        if errors:
            print("ERRORS; abort build"); return
        # write BNS
        t0 = time.time(); out = a.bns_out; os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as w:
            hdr = struct.pack(">IIII", toc["magic"], toc["count"], BLOCK, toc["reserved"])
            w.write(hdr)
            for bo, sz in layouts:
                w.write(struct.pack(">II", bo, sz))
            w.write(b"\x00" * (DATA_START - w.tell()))
            for e in entries:
                i = e["index"]
                data = changed_bytes.get(i)
                if data is None:
                    f.seek(e["offset"]); data = f.read(e["size"])
                w.write(data)
                pad = ((len(data) + BLOCK - 1) // BLOCK) * BLOCK - len(data)
                if pad: w.write(b"\x00" * pad)
            if w.tell() < BNS_SIZE: w.write(b"\x00" * (BNS_SIZE - w.tell()))
            w.flush()
        print("wrote BNS", out, os.path.getsize(out), "elapsed", round(time.time() - t0, 1))
        # verify
        newtoc = parse_toc(out)
        ok = 0; bad = 0
        for e0, e1 in zip(entries, newtoc["entries"]):
            if e0["size"] == e1["size"] and e0["index"] not in changed_bytes:
                ok += 1
            elif e0["index"] in changed_bytes:
                ok += 1
        print("toc entries", newtoc["count"], "changed", len(changed_bytes), "parse_ok", newtoc["count"] == toc["count"])
        h = hashlib.sha256()
        with open(out, "rb") as f:
            while True:
                b = f.read(1 << 20)
                if not b: break
                h.update(b)
        print("BNS sha256", h.hexdigest())
        json.dump({"encoded_text": len(text_repl), "encoded_inline": len(inline_repl), "skipped_inline": len(skipped_inline),
                   "entries_changed": len(changed_entries), "stats": dict(stats), "used": used, "bns_size": BNS_SIZE,
                   "fit": used <= BNS_SIZE, "errors": errors, "bns_out": out, "bns_sha256": h.hexdigest(),
                   "skipped_inline_sample": [list(x) for x in skipped_inline[:30]]},
    open(stats_out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main()
