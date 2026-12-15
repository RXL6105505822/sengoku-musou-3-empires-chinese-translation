"""BNS (LINKDATA_PS3.BNS) container parser - common library.

Format (PS3 big-endian), validated against Sengoku Musou 3 Empires (BLJM60961?):
  header 0x10 bytes:
    u32 field0   = 0x00019DAD (105901) - semantics unknown (magic/version/count)
    u32 count    = number of TOC entries (2002)
    u32 block    = block/alignment unit (0x800)
    u32 reserved = 0
  TOC at 0x10: count entries of (u32 block_offset, u32 size)
    data offset = block_offset * block
  Data starts at 0x4000 (= entry[0].block_offset*block); gaps are zero/alignment padding.
"""
import struct, os, json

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
        entries.append({"index": i, "block_offset": bo, "offset": off, "size": sz, "end": off + sz})
    return {"magic": field0, "count": count, "block": block, "reserved": reserved,
            "file_size": size, "entry_table_offset": 0x10, "entry_table_end": 0x10 + count * 8,
            "entries": entries}

def read_entry(path, e):
    with open(path, "rb") as f:
        f.seek(e["offset"])
        return f.read(e["size"])

if __name__ == "__main__":
    import sys
    p = sys.argv[1]
    toc = parse_toc(p)
    print(f"magic={toc['magic']:#x} count={toc['count']} block={toc['block']:#x} entries={len(toc['entries'])} first={toc['entries'][0]} last={toc['entries'][-1]}")
