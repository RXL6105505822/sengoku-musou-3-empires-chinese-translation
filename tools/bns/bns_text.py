#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LINKDATA_PS3.BNS text resource inventory tool.

Validated against Sengoku Musou 3 Empires (PS3, Japan/Asia, 2011).

Container (all integers big-endian):
  header 0x10: u32 field0 (0x00019DAD), u32 count, u32 block(0x800), u32 reserved
  TOC at 0x10: count * {u32 block_offset, u32 size}; data offset = block_offset * block
  Data starts at 0x4000; entries are uncompressed and block(0x800)-aligned.

Nested text packs (recursive, offsets relative to the pack/segment start):
  u32 count; count * {u32 rel_offset, u32 size_field}; NUL-terminated cp932 strings
  first rel_offset == 4 + 8*count.
  For most packs size_field == byte_len(text)+1 (physical span, incl. NUL).
  For event scripts (1594..2001) and entry 8, size_field == byte_len(text)+1+#LF
  ("logical length": LF counted twice).  Extraction only relies on offsets/NUL.

Ruby (furigana) packs (entries 1466..1494):
  u32 count; 2*count u32 unknown values; then `count` NUL-terminated cp932 strings.
  Strings use `#reading#kanji#` inline ruby markup.

Usage:
  python bns_text.py extract <BNS> <outdir>   # full inventory + stats + charset
  python bns_text.py summary <outdir>
"""
import sys, os, struct, json, re, csv, collections, time

# ---------------------------------------------------------------- container
MAGIC = 0x00019DAD

def parse_toc(path):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        hdr = f.read(16)
        field0, count, block, reserved = struct.unpack(">IIII", hdr)
        raw = f.read(count * 8)
    ents = list(struct.iter_unpack(">II", raw))
    entries = []
    for i, (bo, sz) in enumerate(ents):
        off = bo * block
        entries.append({"index": i, "block_offset": bo, "offset": off, "size": sz,
                        "end": off + sz})
    return {"magic": field0, "count": count, "block": block, "reserved": reserved,
            "file_size": size, "entry_table_offset": 0x10,
            "entry_table_end": 0x10 + count * 8, "entries": entries}

# ---------------------------------------------------------------- text helpers
ALLOW_CTRL = set("\t\n\r\x0c\x10")

def is_text_bytes(b):
    if not b:
        return False
    try:
        t = b.decode("cp932")
    except UnicodeDecodeError:
        return False
    for ch in t:
        if ord(ch) < 0x20 and ch not in ALLOW_CTRL:
            return False
    jp = sum(1 for ch in t if "\u3000" <= ch <= "\u9fff" or "\uff00" <= ch <= "\uffef")
    return jp >= 1

def split_strings(data):
    """Return list of (text, byte_len) or None if not a text blob."""
    if len(data) < 1:
        return None
    parts = data.split(b"\x00")
    if parts and parts[-1] == b"":
        parts = parts[:-1]
    if not parts:
        return None
    out = []
    for s in parts:
        if s == b"":
            out.append(("", 0))
            continue
        if not is_text_bytes(s):
            return None
        out.append((s.decode("cp932"), len(s)))
    return out

def try_parse_container(seg):
    """Try parse [count][(off,size)*count]; return pairs or None."""
    n = len(seg)
    if n < 12:
        return None
    c = struct.unpack(">I", seg[:4])[0]
    if c < 1 or c > 5000 or 4 + 8 * c > n:
        return None
    pairs = [struct.unpack(">II", seg[4 + 8 * k:12 + 8 * k]) for k in range(c)]
    if pairs[0][0] != 4 + 8 * c:
        return None
    offs = [x[0] for x in pairs]
    if any(offs[k] > offs[k + 1] for k in range(c - 1)):
        return None
    if offs[-1] > n:
        return None
    for o, s in pairs:
        if o + s > n + 64:
            return None
        if o == n and s != 0:
            return None
    return pairs

def walk(seg, base, path=(), depth=0):
    """Recursively walk container; return list of text records."""
    pairs = try_parse_container(seg)
    if pairs is not None and depth < 8:
        out = []
        for k, (o, s) in enumerate(pairs):
            if s == 0:
                continue
            child = seg[o:min(o + s, len(seg))]
            if not child:
                continue
            out.extend(walk(child, base + o, path + (k,), depth + 1))
        return out
    # Leaf: a single NUL-terminated cp932 string.  NOTE: for "logical length"
    # packs (entry 8 / event scripts) the size field can extend a few bytes past
    # the NUL, so the leaf is always truncated at the first NUL.
    end = seg.find(b"\x00")
    raw = seg if end < 0 else seg[:end]
    if raw == b"":
        # empty string (NUL only; logical size is 1 for empty strings)
        if len(seg) == 1 and seg[0] == 0:
            return [{"abs": base, "len": 0, "text": "", "path": path}]
        return []
    if is_text_bytes(raw):
        return [{"abs": base, "len": len(raw), "text": raw.decode("cp932"), "path": path}]
    return []

# ruby packs 1466..1494
RUBY_RANGE = range(1466, 1495)

def parse_ruby(d, entry_off):
    if len(d) < 8:
        return None
    c = struct.unpack(">I", d[:4])[0]
    hdr = 4 + 8 * c
    if c < 1 or c > 500 or hdr > len(d):
        return None
    parts = d[hdr:].split(b"\x00")
    if parts and parts[-1] == b"":
        parts = parts[:-1]
    if len(parts) != c:
        return None
    if not all(is_text_bytes(x) for x in parts):
        return None
    out = []
    pos = hdr
    for x in parts:
        out.append({"abs": entry_off + pos, "len": len(x),
                    "text": x.decode("cp932"), "path": (0,)})
        pos += len(x) + 1
    return out

# ---------------------------------------------------------------- categories
def classify(entry_idx, item):
    """Return (category, sub) for an extracted string."""
    i = entry_idx
    p = item["path"]
    if p and p[0] == "inline":
        return inline_category(i), ""
    if i == 5:
        return "chapter_intro", f"chapter{p[0]}"
    if i == 8:
        return "character_quotes", f"char{p[0]}"
    if i == 9:
        return "character_bio", ""
    if i == 10:
        return "battlefield_lore", ""
    if i == 1045:
        if p and p[0] == 4:
            return "character_quotes_b", f"char{p[1]}"
        return "battle_system_messages", f"sec{p[0]}"
    if i == 1046:
        if p and p[0] == 0:
            return "voice_cue_table", "dummy_cue"
        return "voice_cue_table", "voice_map"
    if i == 1047:
        return "battle_situation_quotes", f"char{p[0]}"
    if i == 1048:
        return "character_banter", ""
    if 1050 <= i <= 1058 and i != 1055:
        return "mission_rule_messages", ""
    if i == 1055 or 1059 <= i <= 1314:
        return "stage_script", ""
    if 1315 <= i <= 1358:
        return "weapon_script", ""
    if 1359 <= i <= 1435:
        return "reward_script", ""
    if i in RUBY_RANGE:
        return "ruby_text", ""
    if 1594 <= i <= 2001:
        sub = "title" if (p and p[0] == 1) else "line"
        return "event_script", sub
    return "other", ""

SKIP_ENTRIES = set([0, 2, 12, 1461, 1463]) | set(range(13, 816))

# Entries 1050..1435 embed additional cp932 strings directly in their binary
# script bytecode (NUL-terminated, often preceded by control bytes such as
# \x0c\x0f, \x0c\x12, \x10).  They are NOT referenced by any {count,off,size}
# text pack; we extract them as "inline" occurrences.
INLINE_RANGE = range(1050, 1436)

def inline_category(entry_idx):
    if 1315 <= entry_idx <= 1358:
        return "weapon_names_inline"
    if 1359 <= entry_idx <= 1435:
        return "reward_items_inline"
    return "stage_rules_inline"

def find_inline_strings(d, entry_off, covered_abs, min_bytes=2):
    """Find cp932 runs not covered by text-pack strings (for inline-range entries)."""
    n = len(d)
    out = []
    i = 0
    while i < n:
        st = i
        while i < n:
            x = d[i]
            if x in (0x0a, 0x0d, 0x09):
                i += 1
                continue
            if 0x20 <= x < 0x7f:
                i += 1
                continue
            if 0x81 <= x <= 0x9f or 0xe0 <= x <= 0xef:
                if i + 1 < n and 0x40 <= d[i + 1] <= 0xfc and d[i + 1] != 0x7f:
                    i += 2
                    continue
                break
            if 0xa1 <= x <= 0xdf:
                i += 1
                continue
            break
        if i - st >= min_bytes:
            seg = d[st:i]
            try:
                t = seg.decode("cp932")
            except UnicodeDecodeError:
                t = None
            if t:
                # full-width Japanese only (ignore half-width katakana noise)
                jp = sum(1 for ch in t
                         if "\u3000" <= ch <= "\u30ff" or "\u4e00" <= ch <= "\u9fff"
                         or "\uff01" <= ch <= "\uff60" or "\uffe0" <= ch <= "\uffe6")
                abs_st = entry_off + st
                abs_en = entry_off + i
                overlapped = any(a <= abs_st < b or a < abs_en <= b for a, b in covered_abs)
                if jp >= 1 and not overlapped:
                    out.append({"abs": abs_st, "len": len(seg), "text": t,
                                "path": ("inline", len(out))})
        if i == st:
            i += 1
    return out

# ---------------------------------------------------------------- feature stats
RE_BRACKET = re.compile(r"\[[^\[\]]{1,8}\]")
RE_VOICE = re.compile(r"＠[0-9]+|＠DummyVoice")
RE_RUBY = re.compile(r"#[^#\n]{1,20}#")
RE_PCT = re.compile(r"%[sd]|\{[0-9]+\}")
CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

def features(t):
    br = RE_BRACKET.findall(t)
    vo = RE_VOICE.findall(t)
    rb = RE_RUBY.findall(t)
    pct = RE_PCT.findall(t)
    ctrl = CTRL_RE.findall(t)
    return {
        "n_bracket": len(br),
        "n_voice": len(vo),
        "n_ruby": len(rb),
        "n_pct": len(pct),
        "n_ctrl": len(ctrl),
        "n_nl": t.count("\n"),
        "n_cr": t.count("\r"),
        "n_fwspace": t.count("\u3000"),
        "n_hash": t.count("#"),
        "has_placeholder": bool(br or vo or rb or pct or ctrl),
        "has_ruby": bool(rb) or (t.count("#") >= 2),
        "has_voice": bool(vo),
        "has_ctrl": bool(ctrl),
        "has_bracket": bool(br),
    }

def char_class(ch):
    o = ord(ch)
    if ch == "\n" or ch == "\r" or ch == "\t":
        return "newline"
    if o < 0x20:
        return "control"
    if 0x3041 <= o <= 0x309f:
        return "hiragana"
    if 0x30a0 <= o <= 0x30ff:
        return "katakana"
    if 0x4e00 <= o <= 0x9fff:
        return "kanji"
    if 0x20 <= o < 0x7f:
        return "ascii"
    if 0xff01 <= o <= 0xff60 or 0xffe0 <= o <= 0xffe6:
        return "fullwidth"
    return "other"

# ---------------------------------------------------------------- extraction
def extract_all(bns_path, verbose=True):
    toc = parse_toc(bns_path)
    E = toc["entries"]
    recs = []
    f = open(bns_path, "rb")
    try:
        for i, e in enumerate(E):
            if i in SKIP_ENTRIES:
                continue
            f.seek(e["offset"])
            d = f.read(e["size"])
            if i in RUBY_RANGE:
                found = parse_ruby(d, e["offset"])
                if found is None:
                    if verbose:
                        print(f"[warn] ruby parse failed entry {i}", file=sys.stderr)
                    found = walk(d, e["offset"], ())
            else:
                found = walk(d, e["offset"], ())
            if i in INLINE_RANGE:
                covered = [(it["abs"], it["abs"] + it["len"] + 1) for it in found]
                found = found + find_inline_strings(d, e["offset"], covered)
            for it in found:
                cat, sub = classify(i, it)
                text = it["text"]
                ft = features(text)
                recs.append({
                    "entry": i,
                    "path": list(it["path"]),
                    "category": cat,
                    "sub": sub,
                    "abs_offset": it["abs"],
                    "rel_offset": it["abs"] - e["offset"],
                    "byte_len": it["len"],
                    "char_len": len(text),
                    "text": text,
                    **ft,
                })
    finally:
        f.close()
    return toc, recs

def summarize(recs):
    cats = collections.OrderedDict()
    for r in recs:
        c = cats.setdefault(r["category"], {
            "strings": 0, "nonempty": 0, "bytes": 0, "chars": 0,
            "unique": set(), "with_placeholder": 0, "clean": 0,
            "entries": set(), "has_voice": 0, "has_ctrl": 0, "has_ruby": 0,
            "has_bracket": 0, "multiline": 0,
        })
        c["strings"] += 1
        c["entries"].add(r["entry"])
        if r["text"]:
            c["nonempty"] += 1
            c["bytes"] += r["byte_len"]
            c["chars"] += r["char_len"]
            c["unique"].add(r["text"])
        if r["has_placeholder"]:
            c["with_placeholder"] += 1
        else:
            c["clean"] += 1
        if r["has_voice"]: c["has_voice"] += 1
        if r["has_ctrl"]: c["has_ctrl"] += 1
        if r["has_ruby"]: c["has_ruby"] += 1
        if r["has_bracket"]: c["has_bracket"] += 1
        if r["n_nl"]: c["multiline"] += 1
    out = collections.OrderedDict()
    for k, v in cats.items():
        out[k] = {
            "entries": sorted(v["entries"]),
            "entry_count": len(v["entries"]),
            "strings": v["strings"],
            "nonempty_strings": v["nonempty"],
            "unique_strings": len(v["unique"]),
            "bytes": v["bytes"],
            "chars": v["chars"],
            "with_placeholder": v["with_placeholder"],
            "clean_no_placeholder": v["clean"],
            "has_voice_tag": v["has_voice"],
            "has_ctrl_byte": v["has_ctrl"],
            "has_bracket_tag": v["has_bracket"],
            "has_ruby": v["has_ruby"],
            "multiline": v["multiline"],
        }
    return out

def write_outputs(recs, toc, outdir):
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(os.path.join(outdir, "samples"), exist_ok=True)
    # JSONL
    with open(os.path.join(outdir, "text_inventory.jsonl"), "w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    # CSV (string-level, text JSON-escaped)
    with open(os.path.join(outdir, "text_inventory.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "entry", "category", "sub", "path", "abs_offset", "rel_offset",
                    "byte_len", "char_len", "flags", "text"])
        for r in recs:
            flags = []
            if r["has_placeholder"]: flags.append("placeholder")
            if r["has_voice"]: flags.append("voice")
            if r["has_ctrl"]: flags.append("ctrl")
            if r["has_bracket"]: flags.append("bracket")
            if r["has_ruby"]: flags.append("ruby")
            if r["n_nl"]: flags.append("multiline")
            if r["text"] == "": flags.append("empty")
            rid = f"{r['entry']}:{'.'.join(map(str, r['path']))}"
            w.writerow([rid, r["entry"], r["category"], r["sub"],
                        ".".join(map(str, r["path"])), r["abs_offset"], r["rel_offset"],
                        r["byte_len"], r["char_len"], "|".join(flags),
                        json.dumps(r["text"], ensure_ascii=False)])
    # category summary
    summ = summarize(recs)
    with open(os.path.join(outdir, "category_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summ, f, ensure_ascii=False, indent=2)
    # overall stats
    total = len(recs)
    nonempty = [r for r in recs if r["text"]]
    texts = [r["text"] for r in nonempty]
    uniq = set(texts)
    total_chars = sum(r["char_len"] for r in nonempty)
    total_bytes = sum(r["byte_len"] for r in nonempty)
    ph = sum(1 for r in nonempty if r["has_placeholder"])
    clean = sum(1 for r in nonempty if not r["has_placeholder"])
    clean_noml = sum(1 for r in nonempty if not r["has_placeholder"] and not r["n_nl"] and not r["n_cr"])
    stats = {
        "toc": {k: v for k, v in toc.items() if k != "entries"},
        "strings_total": total,
        "strings_nonempty": len(nonempty),
        "unique_nonempty": len(uniq),
        "total_bytes_utf8_cp932": total_bytes,
        "total_chars": total_chars,
        "with_placeholder": ph,
        "without_placeholder": clean,
        "without_placeholder_and_no_newline": clean_noml,
        "categories": summ,
    }
    with open(os.path.join(outdir, "text_stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    # charset
    chars = collections.Counter()
    for t in texts:
        chars.update(t)
    byclass = collections.Counter()
    byclass_chars = collections.defaultdict(set)
    for ch, n in chars.items():
        c = char_class(ch)
        byclass[c] += n
        byclass_chars[c].add(ch)
    charset = {
        "total_chars": sum(chars.values()),
        "unique_chars": len(chars),
        "by_class_chars": dict(byclass),
        "by_class_unique": {k: len(v) for k, v in byclass_chars.items()},
        "control_chars": {hex(ord(k)): n for k, n in chars.items() if ord(k) < 0x20},
    }
    with open(os.path.join(outdir, "charset_stats.json"), "w", encoding="utf-8") as f:
        json.dump(charset, f, ensure_ascii=False, indent=2)
    with open(os.path.join(outdir, "charset_chars.tsv"), "w", encoding="utf-8", newline="") as f:
        f.write("char\tcodepoint\tclass\tcount\n")
        for ch, n in sorted(chars.items(), key=lambda x: (-x[1], x[0])):
            f.write(f"{ch}\tU+{ord(ch):04X}\t{char_class(ch)}\t{n}\n")
    for cls in ("kanji", "hiragana", "katakana", "ascii", "fullwidth", "other"):
        cs = sorted(byclass_chars.get(cls, set()))
        with open(os.path.join(outdir, f"charset_{cls}.txt"), "w", encoding="utf-8") as f:
            f.write("".join(cs))
    # samples
    bycat = collections.defaultdict(list)
    for r in nonempty:
        bycat[r["category"]].append(r)
    for cat, items in bycat.items():
        with open(os.path.join(outdir, "samples", f"{cat}.txt"), "w", encoding="utf-8") as f:
            f.write(f"# category: {cat}; nonempty strings: {len(items)}; unique: {len(set(x['text'] for x in items))}\n")
            f.write("# fields: entry path abs_offset byte_len | text (control chars shown as \\xNN)\n\n")
            shown = 0
            seen = set()
            for r in items:
                if r["text"] in seen:
                    continue
                seen.add(r["text"])
                t = r["text"].replace("\x0c", "\\x0c").replace("\x10", "\\x10").replace("\r", "\\r")
                f.write(f"[entry {r['entry']} path {'.'.join(map(str, r['path']))} abs {r['abs_offset']:#x} bytes {r['byte_len']}]\n")
                f.write(t + "\n\n")
                shown += 1
                if shown >= 25:
                    break
    return stats, charset

def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    cmd = sys.argv[1]
    if cmd == "extract":
        bns = sys.argv[2]
        outdir = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(bns), "bns_inventory")
        t0 = time.time()
        toc, recs = extract_all(bns)
        stats, charset = write_outputs(recs, toc, outdir)
        print(f"extracted {stats['strings_total']} strings ({stats['strings_nonempty']} non-empty) "
              f"from {len(set(r['entry'] for r in recs))} entries in {time.time()-t0:.1f}s")
        print("categories:")
        for k, v in stats["categories"].items():
            print(f"  {k:24s} entries={v['entry_count']:4d} strings={v['strings']:5d} "
                  f"nonempty={v['nonempty_strings']:5d} unique={v['unique_strings']:5d} "
                  f"chars={v['chars']:7d} placeholder={v['with_placeholder']:5d}")
        print("wrote", outdir)
        return 0
    if cmd == "summary":
        outdir = sys.argv[2]
        for name in ("text_stats.json", "category_summary.json", "charset_stats.json"):
            print("==", name)
            print(open(os.path.join(outdir, name), encoding="utf-8").read()[:4000])
        return 0
    print(__doc__)
    return 1

if __name__ == "__main__":
    sys.exit(main())
