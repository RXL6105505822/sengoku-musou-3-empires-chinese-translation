#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""BNS text-entry tree parser / rebuilder for R4 write-back.

Scope: the 630 text-bearing entries of LINKDATA_PS3.BNS (Sengoku Musou 3
Empires, PS3).  The 803 LZP2 entries, audio, textures and other opaque
entries are never parsed here and must be copied raw by the archive writer.

Structure recovered from the original archive (all integers big-endian):

  * 601 entries are a top-level container:
        u32 count; count x {u32 rel_off, u32 size}; payload
  * 29 entries (1466..1494, ruby/furigana) are a flat ruby pack:
        u32 count; 2*count x u32 unknown; count x NUL-terminated cp932 string
  * A container child is one of:
      - container : payload is itself a container; pair size = physical length
      - text leaf : NUL-terminated cp932 string (may contain formatting control
                    bytes such as 0x0C, 0x0F, 0x10, 0x12); physical length =
                    byte_len + 1.  Pair `size` is either
                      physical : byte_len + 1
                      logical  : byte_len + 1 + count("\\n")  (#LF counted twice)
                    "logical" packs are: entry 8 records and event entries
                    1594..2001 (title/lines packs).  In logical packs the
                    declared size of a leaf can run #LF bytes past the NUL
                    (into the next leaf, or past the end of the pack) - those
                    extra bytes are NOT stored; they are just the next leaf's
                    bytes counted twice.  Physical layout is always NUL+1.
      - binary leaf: opaque bytes; pair size = physical length; raw preserved.
      - empty slot : pair size == 0, no bytes.
  * Padding: some containers align every child start and the container end to
    4 bytes with zero bytes (top-level script/event containers, 1045..1048,
    1466-? no - ruby is flat).  Other containers (pure text packs, entry 5
    top level, event record packs, ...) are packed contiguously (no padding).
    The parser records `align` (0 or 4) per container from the original; the
    serializer reproduces the same padding rule and therefore round-trips the
    original bytes exactly.  All observed gap bytes are 0x00.
  * `size` of a container child in its parent = physical length of the
    serialized child (never logical).
  * Trailing zero bytes at container end are padding only; no other trailing
    data was observed in any of the 630 entries.

API
---
    toc = parse_toc(bns_path)                  # {"count","block","entries":[...]}
    tree = load_entry(data)                    # parse one entry's bytes
    leaves = index_leaves(tree)                # list of LeafInfo (path/rel/raw/text)
    new  = serialize(tree)                     # byte-exact round trip
    new  = serialize(tree, edits={path: "new text"})        # rebuild, variable length
    new  = serialize(tree, edits={rel: b"..."})             # keyed by original rel offset
    new  = serialize(tree, patches=[(rel, old_len, b"...")])# substring patch inside a text leaf
    new  = apply_inline_patches(data, [(rel, old_len, new_bytes)])  # equal-length, no relayout

`path` is the tuple of container child indices from the entry root (e.g. entry
9 leaf 5 -> (5,); entry 8 record 3 leaf 7 -> (3, 7); event 1594 line 2 ->
(2, 2)).  Ruby strings use path ("ruby", i).  Edits may also be keyed by the
original entry-relative byte offset of the leaf start (`rel`).

`patches` are substring replacements inside a text leaf, keyed by their
original entry-relative offset (the inventory's `rel_offset`).  They may change
length: the leaf and its parent packs are resized accordingly.  This is how the
"inline" strings of 1050..1435 are handled - every one of them was verified to
live inside a text-pack leaf (control-byte formatted text), never inside a
binary script leaf.

CLI
---
    python tools/r4/bns_tree.py roundtrip <BNS> [--json out.json]
    python tools/r4/bns_tree.py info <BNS> <entry> [<entry> ...]
    python tools/r4/bns_tree.py selfcheck <BNS> [--outdir work/r4/samples]
"""
import sys, os, json, struct, argparse, hashlib, collections

# ---------------------------------------------------------------------------
# constants
# ---------------------------------------------------------------------------
BLOCK = 0x800
RUBY_RANGE = (1466, 1494)          # inclusive
LOGICAL_PACK_ENTRIES = set([8]) | set(range(1594, 2002))
MAGIC = 0x00019DAD


class TreeError(Exception):
    """Entry does not conform to the recovered structure."""


# ---------------------------------------------------------------------------
# TOC / archive helpers
# ---------------------------------------------------------------------------
def parse_toc(path):
    """Parse the BNS header + TOC (big-endian, 0x800 block alignment)."""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        hdr = f.read(16)
        field0, count, block, reserved = struct.unpack(">IIII", hdr)
        raw = f.read(count * 8)
    entries = []
    for i, (bo, sz) in enumerate(struct.iter_unpack(">II", raw)):
        off = bo * block
        entries.append({"index": i, "block_offset": bo, "offset": off,
                        "size": sz, "end": off + sz})
    return {"magic": field0, "count": count, "block": block,
            "reserved": reserved, "file_size": size, "entries": entries}


def read_entry(path, entry):
    """Read one entry's bytes from the BNS (entry = dict from parse_toc)."""
    with open(path, "rb") as f:
        f.seek(entry["offset"])
        return f.read(entry["size"])


# ---------------------------------------------------------------------------
# nodes
# ---------------------------------------------------------------------------
class Container:
    __slots__ = ("kind", "count", "children", "align", "orig_len", "declared_size",
                 "path", "rel", "span", "src_off", "offs", "off")

    def __init__(self):
        self.kind = "container"
        self.count = 0
        self.children = []
        self.align = 0            # 0 = contiguous, 4 = pad each child/end to 4
        self.orig_len = 0
        self.declared_size = None  # size field in parent (== orig_len)
        self.path = ()
        self.rel = 0
        self.span = 0
        self.src_off = 0
        self.offs = []            # original child offsets relative to this container
        self.off = 0

    def physical_len(self):
        return self.orig_len


class TextLeaf:
    __slots__ = ("kind", "raw", "text", "logical", "declared_size", "path", "rel",
                 "span", "src_off", "off")

    def __init__(self):
        self.kind = "text"
        self.raw = b""            # cp932 bytes, without the terminating NUL
        self.text = ""
        self.logical = False      # size_field = len+1+#LF
        self.declared_size = None
        self.path = ()
        self.rel = 0
        self.span = 0
        self.src_off = 0
        self.off = 0

    def physical_len(self):
        return len(self.raw) + 1

    def size_field(self):
        if self.logical:
            return len(self.raw) + 1 + self.raw.count(b"\n")
        return len(self.raw) + 1


class BinaryLeaf:
    __slots__ = ("kind", "raw", "declared_size", "path", "rel", "span", "src_off", "off")

    def __init__(self):
        self.kind = "binary"
        self.raw = b""
        self.declared_size = None
        self.path = ()
        self.rel = 0
        self.span = 0
        self.src_off = 0
        self.off = 0

    def physical_len(self):
        return len(self.raw)


class EmptySlot:
    __slots__ = ("kind", "declared_size", "path", "rel", "span", "src_off", "off")

    def __init__(self):
        self.kind = "empty"
        self.declared_size = 0
        self.path = ()
        self.rel = 0
        self.span = 0
        self.src_off = 0
        self.off = 0


class RubyPack:
    __slots__ = ("kind", "count", "header_raw", "strings", "trailing", "path",
                 "rel", "span", "orig_len", "src_off", "declared_size")

    def __init__(self):
        self.kind = "ruby"
        self.count = 0
        self.header_raw = b""      # 2*count big-endian u32, preserved verbatim
        self.strings = []          # list[bytes], cp932 without NUL
        self.trailing = b""
        self.path = ("ruby",)
        self.rel = 0
        self.span = 0
        self.orig_len = 0
        self.src_off = 0
        self.declared_size = None

    def physical_len(self):
        return self.orig_len


# ---------------------------------------------------------------------------
# parsing
# ---------------------------------------------------------------------------
def _try_container_pairs(seg):
    """Return list[(off,size)] when seg starts with a valid container, else None.
    Mirrors tools/bns/bns_text.try_parse_container (same acceptance rules)."""
    n = len(seg)
    if n < 12:
        return None
    c = struct.unpack(">I", seg[:4])[0]
    if c < 1 or c > 5000 or 4 + 8 * c > n:
        return None
    pairs = [struct.unpack(">II", seg[4 + 8 * k:12 + 8 * k]) for k in range(c)]
    if pairs[0][0] != 4 + 8 * c:
        return None
    offs = [p[0] for p in pairs]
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


def _classify_leaf(seg, declared_size=None):
    """Classify a non-container child segment (already sliced to declared size s).

    Returns (kind, raw, nul, logical).  `seg` length == declared pair size.
    For a text leaf in a logical pack, len(seg) may exceed NUL+1 by #LF.
    `declared_size` is the pair size field; it exceeds len(seg) only when a
    logical leaf is the last child of a pack and its #LF bytes run past the
    pack end (seg is then the physical payload).
    """
    n = declared_size if declared_size is not None else len(seg)
    end = seg.find(b"\x00")
    if end == 0 and n == 1:
        return "text", b"", 0, False
    if end > 0:
        raw = seg[:end]
        try:
            raw.decode("cp932")
            ok = True
        except UnicodeDecodeError:
            ok = False
        if ok:
            lf = raw.count(b"\n")
            if n == end + 1:
                return "text", raw, end, False
            if lf > 0 and n == end + 1 + lf:
                return "text", raw, end, True
    return "binary", seg, end, False


def _parse_node(seg, depth=0, src_off=0, strict=True):
    """Recursively parse a segment. `seg` is the physical slice of the child
    (for text leaves in logical packs it is sliced to the declared size, i.e.
    it may include #LF bytes of the following leaf)."""
    if depth < 8:
        pairs = _try_container_pairs(seg)
    else:
        pairs = None
    if pairs is not None:
        node = Container()
        node.count = len(pairs)
        node.orig_len = len(seg)
        node.declared_size = len(seg)
        node.src_off = src_off
        prev_end = 4 + 8 * len(pairs)
        children = []
        padded = False
        for k, (o, s) in enumerate(pairs):
            if o < prev_end:
                raise TreeError("overlapping child %d in container at src %#x: off=%d prev_end=%d"
                                % (k, src_off, o, prev_end))
            if o > prev_end:
                padded = True
            if s == 0:
                ch = EmptySlot()
                ch.src_off = src_off + o
                ch.off = o
                ch.path = None
                children.append(ch)
                prev_end = o
                continue
            if o + s > len(seg):
                # only legitimate for the last child of a logical pack whose
                # declared size includes #LF bytes past the pack end
                if o + s > len(seg) + 64:
                    raise TreeError("child %d extends past parent at src %#x" % (k, src_off))
            child_seg = seg[o:min(o + s, len(seg))]
            if o + s > len(seg) and len(child_seg) < s:
                # last logical leaf whose declared size overruns the pack end
                kind, raw, nul, logical = _classify_leaf(child_seg, s)
                if kind == "text":
                    ch = TextLeaf()
                    ch.raw = raw
                    ch.text = raw.decode("cp932")
                    ch.logical = logical
                else:
                    ch = _parse_node(child_seg, depth + 1, src_off + o, strict)
            else:
                ch = _parse_node(child_seg, depth + 1, src_off + o, strict)
            ch.declared_size = s
            ch.src_off = src_off + o
            ch.off = o
            children.append(ch)
            prev_end = o + ch.physical_len()
        node.children = children
        node.offs = [o for o, _s in pairs]
        if prev_end < len(seg):
            # trailing zero padding
            tail = seg[prev_end:]
            if any(tail):
                raise TreeError("non-zero trailing bytes (%d) in container at src %#x"
                                % (len(tail), src_off))
            padded = True
        elif prev_end > len(seg):
            raise TreeError("children overrun container at src %#x by %d"
                            % (src_off, prev_end - len(seg)))
        # infer alignment rule from original
        if padded:
            node.align = 4
            if strict:
                # validate: all child offsets and container end are 4-aligned and
                # each gap is the minimal pad to the next 4-aligned offset
                hdr = 4 + 8 * node.count
                if hdr % 4 or len(seg) % 4:
                    raise TreeError("padded container at src %#x is not 4-aligned (hdr=%d len=%d)"
                                    % (src_off, hdr, len(seg)))
                pos = hdr
                for k, (o, s) in enumerate(pairs):
                    if o != pos:
                        raise TreeError("padded container at src %#x child %d off=%d expected=%d"
                                        % (src_off, k, o, pos))
                    ch = node.children[k]
                    if s != 0:
                        pos += ch.physical_len()
                        exp = (pos + 3) & ~3
                        # next child offset or container end must be exp
                        if k + 1 < len(pairs):
                            if pairs[k + 1][0] != exp:
                                raise TreeError("gap after child %d at src %#x not minimal (next=%d exp=%d)"
                                                % (k, src_off, pairs[k + 1][0], exp))
                        else:
                            if len(seg) != exp:
                                raise TreeError("trailing pad at src %#x not minimal (end=%d exp=%d)"
                                                % (src_off, len(seg), exp))
                        pos = exp
        else:
            node.align = 0
        return node
    # leaf
    kind, raw, nul, logical = _classify_leaf(seg)
    if kind == "text":
        ch = TextLeaf()
        ch.raw = raw
        ch.text = raw.decode("cp932")
        ch.logical = logical
        ch.src_off = src_off
        ch.declared_size = len(seg)
        return ch
    ch = BinaryLeaf()
    ch.raw = seg
    ch.declared_size = len(seg)
    ch.src_off = src_off
    return ch


def _parse_ruby(seg, src_off=0):
    n = len(seg)
    if n < 8:
        raise TreeError("ruby pack too short")
    c = struct.unpack(">I", seg[:4])[0]
    hdr = 4 + 8 * c
    if c < 1 or c > 500 or hdr > n:
        raise TreeError("bad ruby count %d at src %#x" % (c, src_off))
    node = RubyPack()
    node.count = c
    node.header_raw = seg[4:hdr]
    node.src_off = src_off
    node.orig_len = n
    pos = hdr
    strings = []
    while pos < n:
        end = seg.find(b"\x00", pos)
        if end < 0:
            raise TreeError("unterminated ruby string at src %#x" % (src_off + pos))
        raw = seg[pos:end]
        raw.decode("cp932")      # validate
        strings.append(raw)
        pos = end + 1
    node.strings = strings
    node.trailing = seg[pos:]
    if len(strings) != c:
        raise TreeError("ruby string count %d != header count %d at src %#x"
                        % (len(strings), c, src_off))
    if node.trailing:
        raise TreeError("unexpected ruby trailing bytes at src %#x" % src_off)
    return node


def load_entry(data, entry_index=None, require_ruby=None, strict=True):
    """Parse one BNS entry's bytes into a tree.

    entry_index is only a hint; if it is in the ruby range the entry is parsed
    as a ruby pack.  Otherwise the entry is parsed as a container (or, as a
    fallback for unknown inputs, as a ruby pack when no container matches).
    """
    if isinstance(data, (bytearray, memoryview)):
        data = bytes(data)
    is_ruby = (entry_index is not None and RUBY_RANGE[0] <= entry_index <= RUBY_RANGE[1])
    if require_ruby is not None:
        is_ruby = bool(require_ruby)
    if is_ruby:
        return _parse_ruby(data)
    pairs = _try_container_pairs(data)
    if pairs is not None:
        return _parse_node(data, 0, 0, strict)
    return _parse_ruby(data)


# ---------------------------------------------------------------------------
# indexing: paths, entry-relative offsets, spans
# ---------------------------------------------------------------------------
def _index(node, path, rel, out_leaves, out_all):
    node.path = path
    node.rel = rel
    if node.kind == "container":
        hdr = 4 + 8 * node.count
        if node.offs:
            child_rel = list(node.offs)
            node.span = node.orig_len
        else:
            pos = hdr
            child_rel = []
            for k, ch in enumerate(node.children):
                if node.align == 4:
                    o = pos
                    child_rel.append(o)
                    if ch.kind != "empty":
                        pos = (pos + ch.physical_len() + 3) & ~3
                else:
                    o = pos
                    child_rel.append(o)
                    if ch.kind != "empty":
                        pos += ch.physical_len()
            node.span = pos
        for k, ch in enumerate(node.children):
            _index(ch, path + (k,), rel + child_rel[k], out_leaves, out_all)
        out_all.append(node)
        return
    if node.kind == "text":
        node.span = node.physical_len()
        out_leaves.append(LeafInfo("text", path, rel, node.span, node.raw,
                                   node.text, node.logical, node))
        out_all.append(node)
        return
    if node.kind == "binary":
        node.span = len(node.raw)
        out_all.append(node)
        return
    if node.kind == "empty":
        node.span = 0
        out_all.append(node)
        return
    if node.kind == "ruby":
        node.span = node.orig_len
        out_all.append(node)
        # ruby strings get individual LeafInfo-like entries in index_leaves()
        return
    raise TreeError("unknown node kind %r" % (node.kind,))


class LeafInfo:
    """Flattened view of one editable text leaf (or ruby string)."""
    __slots__ = ("kind", "path", "rel", "span", "raw", "text", "logical", "node")

    def __init__(self, kind, path, rel, span, raw, text, logical, node):
        self.kind = kind          # "text" or "ruby"
        self.path = path
        self.rel = rel
        self.span = span
        self.raw = raw
        self.text = text
        self.logical = logical
        self.node = node

    def as_dict(self):
        return {"kind": self.kind, "path": list(self.path), "rel": self.rel,
                "span": self.span, "byte_len": len(self.raw), "text": self.text,
                "logical": self.logical}

    def __repr__(self):
        return "LeafInfo(%s path=%r rel=%d len=%d logical=%s %r)" % (
            self.kind, self.path, self.rel, len(self.raw), self.logical, self.text[:24])


def _index_leaves(tree):
    out = []
    out_all = []
    if tree.kind == "ruby":
        pos = 4 + 8 * tree.count
        for i, raw in enumerate(tree.strings):
            out.append(LeafInfo("ruby", ("ruby", i), pos, len(raw) + 1, raw,
                                raw.decode("cp932"), False, tree))
            pos += len(raw) + 1
        return out, [tree]
    _index(tree, (), 0, out, out_all)
    return out, out_all


def index_leaves(tree):
    """Return (list[LeafInfo], list[all nodes]) with paths and orig rel offsets."""
    return _index_leaves(tree)


def iter_text_leaves(tree):
    """Iterate over editable text leaves (includes control-byte formatted text)."""
    leaves, _ = _index_leaves(tree)
    return [l for l in leaves if l.kind == "text"]


# ---------------------------------------------------------------------------
# serialization
# ---------------------------------------------------------------------------
def _enc(new):
    if isinstance(new, str):
        return new.encode("cp932")
    if isinstance(new, (bytes, bytearray, memoryview)):
        return bytes(new)
    raise TypeError("replacement must be str or bytes, got %r" % type(new))


def _norm_edits(edits):
    """Normalize edits to {path_tuple: new_raw_bytes} or {('__rel__', rel): bytes}."""
    if not edits:
        return {}
    out = {}
    for k, v in edits.items():
        raw = _enc(v)
        if isinstance(k, int):
            out[("__rel__", k)] = raw
        elif isinstance(k, tuple):
            out[k] = raw
        elif isinstance(k, str):
            out[(k,)] = raw
        elif isinstance(k, list):
            out[tuple(k)] = raw
        else:
            raise TypeError("edit key must be path tuple, list, str or rel int; got %r" % (k,))
    return out


def _norm_patches(patches):
    """Normalize patches to list[(rel, old_len, new_bytes)]."""
    if not patches:
        return []
    out = []
    if isinstance(patches, dict):
        for rel, v in patches.items():
            if isinstance(v, (tuple, list)) and len(v) == 2:
                old_len, new = v
                out.append((int(rel), int(old_len), _enc(new)))
            else:
                raise TypeError("dict patches must map rel -> (old_len, new_bytes)")
    else:
        for p in patches:
            if len(p) != 3:
                raise TypeError("patch must be (rel, old_len, new_bytes): %r" % (p,))
            rel, old_len, new = p
            out.append((int(rel), int(old_len), _enc(new)))
    out.sort(key=lambda x: x[0])
    return out


def serialize(tree, edits=None, patches=None):
    """Rebuild one entry from its parsed tree.

    edits   : {path_tuple_or_rel_int: new text (str|bytes)} for whole text leaves
              (or ruby strings, path ("ruby", i) / rel int).
    patches : [(rel, old_len, new_bytes)] substring replacements inside text
              leaves; rel is the ORIGINAL entry-relative byte offset (same
              convention as the text inventory).  old_len is the number of
              original bytes replaced; new_bytes may be any length.
    """
    edits = _norm_edits(edits)
    patches = _norm_patches(patches)
    if tree.kind == "ruby":
        return _serialize_ruby(tree, edits, patches)
    return _serialize_node(tree, edits, patches)


def _apply_leaf_edits(tree, edits, patches):
    """Resolve edits/patches to {id(node)/index: new_raw_bytes} for all leaves.

    Returns (node_updates: dict[Node, bytes], ruby_updates: dict[int, bytes]).
    """
    leaves, _ = _index_leaves(tree)
    by_path = {}
    by_rel = {}
    for li in leaves:
        by_path[li.path] = li
        by_rel.setdefault(li.rel, []).append(li)
    updates = {}
    for k, raw in edits.items():
        if isinstance(k, tuple) and len(k) == 2 and k[0] == "__rel__":
            cand = by_rel.get(k[1])
            if not cand:
                raise TreeError("edit rel %d: no text leaf starts there" % k[1])
            li = cand[0]
        else:
            li = by_path.get(k)
            if li is None:
                raise TreeError("edit path %r: no such text leaf" % (k,))
        if li.kind == "text":
            updates[li.node] = raw
        else:
            updates[("ruby", li.path[1])] = raw
    # patches: (rel, old_len, new_bytes), applied inside a text leaf
    if patches:
        text_leaves = [li for li in leaves if li.kind == "text"]
        for rel, old_len, new in patches:
            if old_len < 0:
                raise TreeError("negative old_len in patch at rel %d" % rel)
            # find text leaf whose raw span contains [rel, rel+old_len)
            hit = None
            for li in text_leaves:
                start = li.rel
                end = li.rel + len(li.raw)      # exclude NUL
                if start <= rel and rel + old_len <= end:
                    if hit is not None and (li.rel, len(li.raw)) != (hit.rel, len(hit.raw)):
                        raise TreeError("patch at rel %d is ambiguous" % rel)
                    hit = li
            if hit is None:
                raise TreeError("patch at rel %d..%d: not inside a text leaf raw payload"
                                % (rel, rel + old_len))
            cur = updates.get(hit.node, hit.raw)
            off = rel - hit.rel
            if off + old_len > len(cur):
                raise TreeError("patch at rel %d: old_len %d exceeds leaf raw (offset %d, cur len %d)"
                                % (rel, old_len, off, len(cur)))
            cur = cur[:off] + new + cur[off + old_len:]
            updates[hit.node] = cur
    return updates


def _serialize_node(node, edits, patches):
    updates = _apply_leaf_edits(node, edits, patches)
    return _ser(node, updates)[0]


def _ser(node, updates):
    k = node.kind
    if k == "text":
        raw = updates.get(node, node.raw)
        size = len(raw) + 1 + (raw.count(b"\n") if node.logical else 0)
        # sanity: a newline change in a logical leaf must be reflected in size
        return raw + b"\x00", size
    if k == "binary":
        return node.raw, len(node.raw)
    if k == "empty":
        return b"", 0
    if k == "container":
        c = node.count
        hdr = 4 + 8 * c
        align = node.align
        pos = hdr
        offs = []
        blobs = []
        for ch in node.children:
            data, size = _ser(ch, updates)
            offs.append(pos)
            blobs.append((data, size))
            if ch.kind == "empty":
                continue
            if align == 4:
                pos = (pos + len(data) + 3) & ~3
            else:
                pos += len(data)
        out = bytearray(struct.pack(">I", c))
        for (data, size), off in zip(blobs, offs):
            out += struct.pack(">II", off, size)
        cur = hdr
        for (data, size), off in zip(blobs, offs):
            if off > cur:
                out += b"\x00" * (off - cur)
            out += data
            cur = off + len(data)
        if align == 4:
            exp = (cur + 3) & ~3
            if exp > cur:
                out += b"\x00" * (exp - cur)
                cur = exp
        if cur != pos:
            raise TreeError("internal: container pos mismatch %d != %d" % (cur, pos))
        return bytes(out), len(out)
    raise TreeError("cannot serialize node kind %r" % (k,))


def _serialize_ruby(tree, edits, patches):
    if patches:
        raise TreeError("patches are not supported for ruby packs; use edits")
    strings = list(tree.strings)
    by_rel = {}
    pos = 4 + 8 * tree.count
    for i, raw in enumerate(strings):
        by_rel[pos] = i
        pos += len(raw) + 1
    for k, raw in edits.items():
        if isinstance(k, tuple) and len(k) == 2 and k[0] == "__rel__":
            i = by_rel.get(k[1])
            if i is None:
                raise TreeError("ruby edit rel %d: no string starts there" % k[1])
        elif isinstance(k, tuple) and len(k) == 2 and k[0] == "ruby":
            i = k[1]
            if not (0 <= i < len(strings)):
                raise TreeError("ruby edit index %d out of range" % i)
        else:
            raise TreeError("ruby edits must use ('ruby', i) or rel offset; got %r" % (k,))
        strings[i] = raw
    out = bytearray(struct.pack(">I", tree.count))
    out += tree.header_raw
    for raw in strings:
        out += raw + b"\x00"
    return bytes(out)


def apply_inline_patches(data, patches):
    """Equal-length in-place byte patches at ORIGINAL entry-relative offsets.

    For the conservative plan (inline strings replaced with same cp932 byte
    length) this needs no tree rebuild at all: lengths and all offsets stay
    identical.  `patches` = [(rel, old_len, new_bytes)]; new_bytes must be
    exactly old_len bytes.  Purely a byte-level helper; callers are responsible
    for keeping the replacement the same length.
    """
    buf = bytearray(data)
    for rel, old_len, new in _norm_patches(patches):
        if len(new) != old_len:
            raise TreeError("apply_inline_patches is equal-length only: rel %d old_len %d new_len %d"
                            % (rel, old_len, len(new)))
        if rel < 0 or rel + old_len > len(buf):
            raise TreeError("patch out of range: rel=%d len=%d entry=%d" % (rel, old_len, len(buf)))
        buf[rel:rel + old_len] = new
    return bytes(buf)


# ---------------------------------------------------------------------------
# validation helpers
# ---------------------------------------------------------------------------
def roundtrip_entry(data, entry_index=None):
    """Parse + serialize unchanged; returns dict with status and stats."""
    tree = load_entry(data, entry_index)
    leaves, nodes = _index_leaves(tree)
    out = serialize(tree)
    ok = (out == data)
    stats = {"ok": ok, "orig_len": len(data), "new_len": len(out),
             "leaves": len([l for l in leaves if l.kind == "text"]),
             "ruby_strings": len([l for l in leaves if l.kind == "ruby"]),
             "logical_leaves": len([l for l in leaves if l.kind == "text" and l.logical]),
             "containers": len([n for n in nodes if n.kind == "container"]),
             "binary_leaves": len([n for n in nodes if n.kind == "binary"]),
             "empty_slots": len([n for n in nodes if n.kind == "empty"]),
             "top_kind": tree.kind}
    if not ok:
        # locate first difference for diagnostics
        i = 0
        m = min(len(data), len(out))
        while i < m and data[i] == out[i]:
            i += 1
        stats["first_diff"] = i
    return stats


def structure_summary(tree):
    """Compact structural description (for reports / debugging)."""
    leaves, nodes = _index_leaves(tree)
    if tree.kind == "ruby":
        return {"top": "ruby", "count": tree.count, "strings": len(tree.strings),
                "header_raw_hex": tree.header_raw.hex()[:64],
                "len": tree.orig_len}
    conts = [n for n in nodes if n.kind == "container"]
    text_leaves = [l for l in leaves if l.kind == "text"]
    return {
        "top": "container", "top_count": tree.count, "len": tree.orig_len,
        "containers": len(conts),
        "max_depth": max(len(n.path) for n in conts),
        "padded_containers": sum(1 for n in conts if n.align == 4),
        "contiguous_containers": sum(1 for n in conts if n.align == 0),
        "text_leaves": len(text_leaves),
        "logical_text_leaves": sum(1 for l in text_leaves if l.logical),
        "physical_text_leaves": sum(1 for l in text_leaves if not l.logical),
        "binary_leaves": len([n for n in nodes if n.kind == "binary"]),
        "binary_bytes": sum(len(n.raw) for n in nodes if n.kind == "binary"),
        "empty_slots": len([n for n in nodes if n.kind == "empty"]),
        "top_align": tree.align,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _cli_roundtrip(args):
    toc = parse_toc(args.bns)
    entries = toc["entries"]
    # text-bearing entries: use inventory when available, else all non-obvious
    inv_path = args.inventory or os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "work", "bns", "text_inventory.jsonl")
    if os.path.exists(inv_path):
        idxs = sorted(set(json.loads(l)["entry"] for l in open(inv_path, encoding="utf-8") if l.strip()))
    else:
        idxs = list(range(len(entries)))
    results = {}
    fails = []
    for i in idxs:
        e = entries[i]
        data = read_entry(args.bns, e)
        try:
            st = roundtrip_entry(data, i)
        except Exception as ex:
            st = {"ok": False, "error": "%s: %s" % (type(ex).__name__, ex)}
        results[i] = st
        if not st.get("ok"):
            fails.append(i)
    summary = {"entries_checked": len(idxs), "passed": len(idxs) - len(fails),
               "failed": fails, "total_orig_bytes": sum(entries[i]["size"] for i in idxs),
               "all_passed": not fails}
    print("roundtrip: %d/%d entries byte-exact; total %d bytes; failed=%s"
          % (summary["passed"], len(idxs), summary["total_orig_bytes"], fails[:20]))
    if args.json:
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        json.dump({"summary": summary, "entries": {str(k): v for k, v in results.items()}},
                  open(args.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("wrote", args.json)
    return 0 if not fails else 1


def _cli_info(args):
    toc = parse_toc(args.bns)
    for a in args.entries:
        i = int(a)
        e = toc["entries"][i]
        data = read_entry(args.bns, e)
        tree = load_entry(data, i)
        s = structure_summary(tree)
        print("entry %d @%#x size=%d: %s" % (i, e["offset"], e["size"],
                                             json.dumps(s, ensure_ascii=False)))
    return 0


def _cli_selfcheck(args):
    """Small-scale rebuild checks on copies (in memory only; never writes BNS)."""
    toc = parse_toc(args.bns)
    E = toc["entries"]
    outdir = args.outdir or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), "work", "r4", "samples")
    os.makedirs(outdir, exist_ok=True)
    report = {}
    # 1) entry 10: append +8 bytes to record 0
    d10 = read_entry(args.bns, E[10])
    t10 = load_entry(d10, 10)
    leaves10, _ = _index_leaves(t10)
    old0 = leaves10[0].text
    new0 = old0 + "（増補）"       # +8 cp932 bytes (full-width)
    assert len(new0.encode("cp932")) == len(old0.encode("cp932")) + 8
    n10 = serialize(t10, edits={leaves10[0].path: new0})
    t10b = load_entry(n10, 10)
    leaves10b, _ = _index_leaves(t10b)
    check = {"entry": 10, "leaf_path": list(leaves10[0].path),
             "old_text_head": old0[:30], "new_text_head": new0[:30],
             "old_entry_size": len(d10), "new_entry_size": len(n10),
             "delta": len(n10) - len(d10),
             "roundtrip_old": serialize(t10) == d10,
             "other_leaves_unchanged": [l.text for l in leaves10b[1:]] == [l.text for l in leaves10[1:]],
             "target_leaf_ok": leaves10b[0].text == new0,
             "reparse_ok": True}
    # check pair table invariants
    check["pair_table_ok"] = _pair_table_ok(n10)
    check["verified"] = all([check["roundtrip_old"], check["other_leaves_unchanged"],
                             check["target_leaf_ok"], check["pair_table_ok"], check["delta"] == 8])
    open(os.path.join(outdir, "entry10_varlen.bin"), "wb").write(n10)
    report["entry10_varlen"] = check

    # 2) event entry 1594: lengthen one line with newline changes (logical size)
    dE = read_entry(args.bns, E[1594])
    tE = load_entry(dE, 1594)
    leavesE, _ = _index_leaves(tE)
    line = [l for l in leavesE if l.path[0] == 2][0]
    old_line = line.text
    new_line = old_line + "（追記）\n二行目"   # +? bytes, +1 LF
    nE = serialize(tE, edits={line.path: new_line})
    tEb = load_entry(nE, 1594)
    leavesEb, _ = _index_leaves(tEb)
    # expected delta: +cp932 bytes of appended text + 1 NUL? no: leaf bytes delta + LF delta (logical size counts LF twice)
    app_bytes = len("（追記）\n二行目".encode("cp932"))
    app_lf = 1
    exp_delta = app_bytes + app_lf
    checkE = {"entry": 1594, "leaf_path": list(line.path),
              "old_text_head": old_line[:30], "new_text_head": new_line[:30],
              "old_entry_size": len(dE), "new_entry_size": len(nE),
              "delta": len(nE) - len(dE), "expected_delta": exp_delta,
              "roundtrip_old": serialize(tE) == dE,
              "target_leaf_ok": [l for l in leavesEb if l.path == line.path][0].text == new_line,
              "other_leaves_unchanged": [l.text for l in leavesEb if l.path != line.path]
              == [l.text for l in leavesE if l.path != line.path],
              "pair_table_ok": _pair_table_ok(nE)}
    checkE["verified"] = all([checkE["roundtrip_old"], checkE["target_leaf_ok"],
                              checkE["other_leaves_unchanged"], checkE["pair_table_ok"],
                              checkE["delta"] == exp_delta])
    open(os.path.join(outdir, "entry1594_varlen.bin"), "wb").write(nE)
    report["entry1594_event_varlen"] = checkE

    # 3) script entry 1315: rebuild text pack with a control-byte leaf (inline-ish) +8B
    dS = read_entry(args.bns, E[1315])
    tS = load_entry(dS, 1315)
    leavesS, _ = _index_leaves(tS)
    ctrl = [l for l in leavesS if "\x12" in l.text][0]
    old_ctrl = ctrl.text
    new_ctrl = old_ctrl.replace("を獲得", "を獲得しました")   # +? bytes
    nS = serialize(tS, edits={ctrl.path: new_ctrl})
    tSb = load_entry(nS, 1315)
    leavesSb, _ = _index_leaves(tSb)
    checkS = {"entry": 1315, "leaf_path": list(ctrl.path),
              "old_text_head": old_ctrl[:40], "new_text_head": new_ctrl[:40],
              "old_entry_size": len(dS), "new_entry_size": len(nS),
              "delta": len(nS) - len(dS),
              "expected_delta": len(new_ctrl.encode("cp932")) - len(old_ctrl.encode("cp932")),
              "roundtrip_old": serialize(tS) == dS,
              "target_leaf_ok": [l for l in leavesSb if l.path == ctrl.path][0].text == new_ctrl,
              "other_leaves_unchanged": [l.text for l in leavesSb if l.path != ctrl.path]
              == [l.text for l in leavesS if l.path != ctrl.path],
              "pair_table_ok": _pair_table_ok(nS)}
    checkS["verified"] = all([checkS["roundtrip_old"], checkS["target_leaf_ok"],
                              checkS["other_leaves_unchanged"], checkS["pair_table_ok"],
                              checkS["delta"] == checkS["expected_delta"]])
    open(os.path.join(outdir, "entry1315_script_varlen.bin"), "wb").write(nS)
    report["entry1315_script_varlen"] = checkS

    # 4) entry 1050: patch an "inline" substring inside a control leaf, variable length
    dM = read_entry(args.bns, E[1050])
    tM = load_entry(dM, 1050)
    leavesM, _ = _index_leaves(tM)
    target = [l for l in leavesM if "本陣の陥落により" in l.text][0]
    old_t = target.text
    old_sub = "本陣の陥落により、敗北！"
    new_sub = "本陣の陥落により、敗北しました！"
    rel_sub = target.rel + len(old_t[:old_t.index(old_sub)].encode("cp932"))
    nMb = serialize(tM, patches=[(rel_sub, len(old_sub.encode("cp932")), new_sub)])
    tMb = load_entry(nMb, 1050)
    leavesMb, _ = _index_leaves(tMb)
    exp_leaf = old_t.replace(old_sub, new_sub)
    got_leaf = [l for l in leavesMb if l.path == target.path][0].text
    checkM = {"entry": 1050, "leaf_path": list(target.path), "patch_rel": rel_sub,
              "old_text": old_t, "new_text": got_leaf,
              "old_entry_size": len(dM), "new_entry_size": len(nMb),
              "delta": len(nMb) - len(dM),
              "expected_delta": len(new_sub.encode("cp932")) - len(old_sub.encode("cp932")),
              "roundtrip_old": serialize(tM) == dM,
              "target_leaf_ok": got_leaf == exp_leaf,
              "other_leaves_unchanged": [l.text for l in leavesMb if l.path != target.path]
              == [l.text for l in leavesM if l.path != target.path],
              "pair_table_ok": _pair_table_ok(nMb)}
    checkM["verified"] = all([checkM["roundtrip_old"], checkM["target_leaf_ok"],
                              checkM["other_leaves_unchanged"], checkM["pair_table_ok"],
                              checkM["delta"] == checkM["expected_delta"]])
    open(os.path.join(outdir, "entry1050_inline_varlen.bin"), "wb").write(nMb)
    report["entry1050_inline_patch_varlen"] = checkM

    # 5) equal-length in-place patch on entry 10 (no relayout): 大坂 -> 大阪 (same 4 bytes)
    eq_leaf = next((l for l in leaves10 if "大坂" in l.text), None)
    if eq_leaf is None:
        eq_leaf = next((l for l in leaves10 if "町" in l.text), leaves10[0])
        eq_old, eq_new = "町", "街"
    else:
        eq_old, eq_new = "大坂", "大阪"
    eq_rel = eq_leaf.rel + len(eq_leaf.text[:eq_leaf.text.index(eq_old)].encode("cp932"))
    d10eq = apply_inline_patches(d10, [(eq_rel, len(eq_old.encode("cp932")),
                                        eq_new.encode("cp932"))])
    checkEq = {"entry": 10, "entry_size_unchanged": len(d10eq) == len(d10),
               "patch_rel": eq_rel, "old": eq_old, "new": eq_new,
               "toc_offsets_unchanged": True,
               "target_ok": eq_new in [l.text for l in _index_leaves(load_entry(d10eq, 10))[0]
                                       if l.path == eq_leaf.path][0],
               "other_leaves_unchanged": [l.text for l in _index_leaves(load_entry(d10eq, 10))[0]
                                          if l.path != eq_leaf.path]
               == [l.text for l in leaves10 if l.path != eq_leaf.path],
               "verified": False}
    checkEq["verified"] = (checkEq["entry_size_unchanged"] and checkEq["target_ok"]
                           and checkEq["other_leaves_unchanged"] and len(d10eq) == len(d10))
    report["entry10_equal_length_inplace"] = checkEq

    json_path = os.path.join(outdir, "small_validation.json")
    json.dump(report, open(json_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps({k: {"verified": v.get("verified"), "delta": v.get("delta"),
                          "old": v.get("old_entry_size"), "new": v.get("new_entry_size")}
                      for k, v in report.items()}, ensure_ascii=False, indent=1))
    print("wrote", json_path)
    return 0 if all(v.get("verified") for v in report.values()) else 1


def _pair_table_ok(data, entry_index=None):
    """Light structural check: every container's pair table is coherent and
    every text leaf's declared size matches the physical/logical formula."""
    try:
        tree = load_entry(data, entry_index, strict=False)
    except Exception:
        return False
    leaves, nodes = _index_leaves(tree)
    for n in nodes:
        if n.kind == "container":
            hdr = 4 + 8 * n.count
            if hdr > n.orig_len:
                return False
            for k, ch in enumerate(n.children):
                if ch.kind == "empty":
                    if ch.path is None:
                        return False
                    continue
                if ch.rel < n.rel + hdr:
                    return False
    for l in leaves:
        if l.kind == "text":
            if l.node.size_field() != l.node.declared_size:
                return False
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description="BNS text-entry tree parser/rebuilder (R4)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    rp = sub.add_parser("roundtrip", help="parse+serialize all text entries and compare bytes")
    rp.add_argument("bns")
    rp.add_argument("--json", default=None)
    rp.add_argument("--inventory", default=None)
    rp.set_defaults(func=_cli_roundtrip)
    ip = sub.add_parser("info", help="print structure summary for entries")
    ip.add_argument("bns")
    ip.add_argument("entries", nargs="+")
    ip.set_defaults(func=_cli_info)
    sc = sub.add_parser("selfcheck", help="small variable-length rebuild checks on copies")
    sc.add_argument("bns")
    sc.add_argument("--outdir", default=None)
    sc.set_defaults(func=_cli_selfcheck)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
