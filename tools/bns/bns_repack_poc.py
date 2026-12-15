#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Repack / modification PoC for LINKDATA_PS3.BNS (Sengoku Musou 3 Empires PS3).

Two experiments, both on a COPY (the original BNS/ISO is never modified):

  A. equal-length in-place edit
     entry 10 (battlefield lore, 28 strings) rec0: "大坂城" -> "大阪城"
     (same cp932 byte length: 6 bytes).  Only those 6 bytes change; TOC and all
     offsets stay untouched.

  B. variable-length edit + full archive re-layout
     entry 10 rec0 gets 8 extra bytes ("（増補）").  The text pack, the entry and
     every following entry offset are rebuilt; the 2002-entry TOC is regenerated
     (data re-aligned to 0x800), gaps/stale duplicates are dropped.

Outputs under <outdir>/repack/ and <outdir>/repack_poc.json.
"""
import sys, os, struct, json, hashlib, shutil, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bns_text as B

BLOCK = 0x800
ENTRY = 10          # battlefield lore text pack
OLD = "大坂城"
NEW = "大阪城"
APPEND = "（増補）"
COPY_CHUNK = 8 * 1024 * 1024


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(COPY_CHUNK)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def parse_flat_text_pack(d):
    c = struct.unpack(">I", d[:4])[0]
    pairs = [struct.unpack(">II", d[4 + 8 * k:12 + 8 * k]) for k in range(c)]
    if pairs[0][0] != 4 + 8 * c:
        raise ValueError("not a flat text pack")
    strings = []
    for o, s in pairs:
        end = d.find(b"\x00", o)
        if end < 0:
            end = len(d)
        strings.append(bytes(d[o:end]))
    return pairs, strings


def rebuild_flat_text_pack(strings):
    c = len(strings)
    cur = 4 + 8 * c
    offs = []
    for s in strings:
        offs.append(cur)
        cur += len(s) + 1
    out = bytearray(struct.pack(">I", c))
    for o, s in zip(offs, strings):
        out += struct.pack(">II", o, len(s) + 1)
    for s in strings:
        out += s + b"\x00"
    return bytes(out)


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    bns = sys.argv[1]
    outdir = sys.argv[2]
    repdir = os.path.join(outdir, "repack")
    os.makedirs(repdir, exist_ok=True)
    t0 = time.time()
    orig_sha = sha256_file(bns)
    toc = B.parse_toc(bns)
    E = toc["entries"]
    f = open(bns, "rb")
    e = E[ENTRY]
    f.seek(e["offset"])
    d10 = f.read(e["size"])
    f.close()
    pairs, strings = parse_flat_text_pack(d10)
    if OLD.encode("cp932") not in strings[0]:
        raise SystemExit("target phrase not found in entry 10 rec0")
    report = {"original_bns": bns, "original_sha256": orig_sha,
              "original_size": os.path.getsize(bns), "entry": ENTRY,
              "entry_offset": e["offset"], "entry_size": e["size"]}

    # ---------------- A. equal-length in-place patch copy ----------------
    old_b = OLD.encode("cp932")
    new_b = NEW.encode("cp932")
    assert len(old_b) == len(new_b) == 6
    pos_in_text = strings[0].index(old_b)
    abs_patch = e["offset"] + pairs[0][0] + pos_in_text
    out_a = os.path.join(repdir, "LINKDATA_PS3.BNS.eqlen_poc")
    with open(bns, "rb") as fin, open(out_a, "wb") as fout:
        remaining = abs_patch
        while remaining > 0:
            b = fin.read(min(COPY_CHUNK, remaining))
            if not b:
                raise SystemExit("unexpected EOF")
            fout.write(b)
            remaining -= len(b)
        old_at = fin.read(len(old_b))
        assert old_at == old_b, "patch site mismatch"
        fout.write(new_b)
        shutil.copyfileobj(fin, fout, COPY_CHUNK)
    toc_a = B.parse_toc(out_a)
    f = open(out_a, "rb")
    f.seek(E[ENTRY]["offset"]); d10a = f.read(E[ENTRY]["size"])
    f.close()
    _, strings_a = parse_flat_text_pack(d10a)
    rel_patch = pairs[0][0] + pos_in_text
    ok_a = (toc_a["count"] == toc["count"]
            and [(x["offset"], x["size"]) for x in toc_a["entries"]] == [(x["offset"], x["size"]) for x in E]
            and NEW.encode("cp932") in strings_a[0]
            and strings_a[1:] == strings[1:]
            and len(d10a) == len(d10)
            and d10a[:rel_patch] == d10[:rel_patch]
            and d10a[rel_patch + len(old_b):] == d10[rel_patch + len(old_b):]
            and d10a[rel_patch:rel_patch + len(old_b)] == new_b)
    report["A_equal_length"] = {
        "description": f"entry {ENTRY} rec0: {OLD} -> {NEW} (in-place, same 6 cp932 bytes)",
        "patch_abs_offset": abs_patch,
        "patch_hex_old": old_b.hex(), "patch_hex_new": new_b.hex(),
        "output": out_a, "output_size": os.path.getsize(out_a),
        "toc_unchanged": [(x["offset"], x["size"]) for x in toc_a["entries"]] == [(x["offset"], x["size"]) for x in E],
        "verified": bool(ok_a),
        "notes": "only 6 bytes differ; no TOC/offset change; safest patch form (may also be done in-place on a copy).",
    }
    print("A equal-length:", "OK" if ok_a else "FAIL", "->", out_a)

    # ---------------- B. variable-length edit + full re-layout ----------------
    strings_b = list(strings)
    strings_b[0] = strings[0] + APPEND.encode("cp932")
    new_d10 = rebuild_flat_text_pack(strings_b)
    _, check = parse_flat_text_pack(new_d10)
    assert check[0] == strings_b[0] and check[1:] == strings[1:]
    count = toc["count"]
    data_start = ((0x10 + 8 * count + BLOCK - 1) // BLOCK) * BLOCK
    offsets = []
    cur = data_start
    for i, x in enumerate(E):
        offsets.append(cur)
        ln = len(new_d10) if i == ENTRY else x["size"]
        cur += ((ln + BLOCK - 1) // BLOCK) * BLOCK
    new_size = cur
    out_b = os.path.join(repdir, "LINKDATA_PS3.BNS.varlen_poc")
    with open(bns, "rb") as fin, open(out_b, "wb") as fout:
        fout.write(struct.pack(">IIII", toc["magic"], count, BLOCK, toc["reserved"]))
        toc_buf = bytearray()
        for i, x in enumerate(E):
            ln = len(new_d10) if i == ENTRY else x["size"]
            toc_buf += struct.pack(">II", offsets[i] // BLOCK, ln)
        fout.write(toc_buf)
        fout.write(b"\x00" * (data_start - 0x10 - len(toc_buf)))
        for i, x in enumerate(E):
            assert fout.tell() == offsets[i], (i, fout.tell(), offsets[i])
            if i == ENTRY:
                fout.write(new_d10)
                pad = ((len(new_d10) + BLOCK - 1) // BLOCK) * BLOCK - len(new_d10)
            else:
                fin.seek(x["offset"])
                left = x["size"]
                while left > 0:
                    b = fin.read(min(COPY_CHUNK, left))
                    if not b:
                        raise SystemExit("unexpected EOF")
                    fout.write(b)
                    left -= len(b)
                pad = ((x["size"] + BLOCK - 1) // BLOCK) * BLOCK - x["size"]
            if pad:
                fout.write(b"\x00" * pad)
        assert fout.tell() == new_size, (fout.tell(), new_size)
    toc_b = B.parse_toc(out_b)
    assert toc_b["count"] == count
    mism = []
    with open(bns, "rb") as fo, open(out_b, "rb") as fn:
        for i, (xo, xn) in enumerate(zip(E, toc_b["entries"])):
            fo.seek(xo["offset"]); do = fo.read(xo["size"])
            fn.seek(xn["offset"]); dn = fn.read(xn["size"])
            if i == ENTRY:
                if dn != new_d10:
                    mism.append(i)
            else:
                if do != dn or xo["size"] != xn["size"]:
                    mism.append(i)
    e10b = toc_b["entries"][ENTRY]
    f = open(out_b, "rb"); f.seek(e10b["offset"]); d10b = f.read(e10b["size"]); f.close()
    _, strings_b2 = parse_flat_text_pack(d10b)
    ok_b = (not mism and strings_b2[0] == strings[0] + APPEND.encode("cp932")
            and strings_b2[1:] == strings[1:]
            and e10b["size"] == len(new_d10))
    # run the full extractor on original vs rebuilt archive and diff all strings
    t_orig, recs_o = B.extract_all(bns, verbose=False)
    toc_x, recs_x = B.extract_all(out_b, verbose=False)
    cats_x = B.summarize(recs_x)
    cats_o = B.summarize(recs_o)
    diff = []
    if len(recs_x) == len(recs_o):
        for a, b in zip(recs_o, recs_x):
            if a["entry"] == ENTRY and a["path"] == [0]:
                continue
            if a["text"] != b["text"] or a["category"] != b["category"]:
                diff.append((a["entry"], a["path"], a["text"][:20], b["text"][:20]))
    else:
        diff = [("count", len(recs_o), len(recs_x))]
    ok_b2 = (not diff and cats_x["event_script"]["strings"] == cats_o["event_script"]["strings"])
    report["B_variable_length_full_relayout"] = {
        "description": f"entry {ENTRY} rec0 += '{APPEND}' (+8 cp932 bytes); entry rebuilt, archive re-laid out (0x800 alignment), 2002-entry TOC regenerated",
        "new_entry_size": len(new_d10), "old_entry_size": e["size"],
        "new_entry_offset": e10b["offset"], "old_entry_offset": e["offset"],
        "new_archive_size": new_size, "old_archive_size": os.path.getsize(bns),
        "output": out_b,
        "entry_hashes_identical_except_target": not mism,
        "extracted_strings_identical_except_target": not diff,
        "extractor_diff": diff[:5],
        "verified": bool(ok_b and ok_b2),
        "notes": "all 2002 entries re-laid out; stale gap/tail duplicate data is dropped. Game-side compatibility must be tested in RPCS3; any hidden absolute offsets not in the TOC would break.",
    }
    print("B variable-length relayout:", "OK" if (ok_b and ok_b2) else "FAIL", "->", out_b)
    print(f"   entry10: {e['offset']:#x}/{e['size']:#x} -> {e10b['offset']:#x}/{e10b['size']:#x}; archive {os.path.getsize(bns):#x} -> {new_size:#x}")
    print(f"   extraction on rebuilt archive: {len(recs_x)} strings; diff={len(diff)}; elapsed={time.time()-t0:.1f}s")
    report["original_sha256_after"] = sha256_file(bns)
    report["original_untouched"] = report["original_sha256_after"] == orig_sha
    with open(os.path.join(outdir, "repack_poc.json"), "w", encoding="utf-8") as fp:
        json.dump(report, fp, ensure_ascii=False, indent=2)
    print("original untouched:", report["original_untouched"], "| wrote", os.path.join(outdir, "repack_poc.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
