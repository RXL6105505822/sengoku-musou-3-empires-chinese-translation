#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R5 P0-2: EBOOT UI full localization writer (run-wise repack / in-place
hybrid, reference update, fake-SELF rebuild, ISO injection).

Reference model (see work/r5/ref_model.py, analysis/r5_eboot_ui_report.md):
  * EBOOT.elf: VA = file_off + 0x10000.
  * UI pool: file 0x5fa430 .. 0x64a750.  Main strings (7,974 inventory rows)
    are interleaved with fixed data (kanji table 0x5fcf10-0x603438, char
    tables, number table 209..511, ASCII resource strings, binary blobs).
    We only repack *main-string runs* (27 contiguous runs); all non-main
    bytes keep their original offsets.
  * ALL references to main strings are aligned 4-byte VA pointers in PH1 data
    (0x7c0000-0x82b0bc): T1..T6 (13,480 entries) + 45 entries in small tables.
    No code immediate / base+index references exist (verified: 88 `lis`
    candidates, 1 `addis r9,r24,0x62` is a constant-hash idiom, 2,318
    unaligned VA hits are instruction-crossing coincidences, 4 interior hits
    are u16-table coincidences).
  * Empty strings: T2 377 + T4 2 + T5 40 point to NUL positions; relocated to
    the fixed empty slot at 0x5fd140 (VA 0x60d140, kanji table 0x5fd140 is an
    all-zero 8-byte slot and is never modified).

Per-run layout:
  * If every row's new bytes fit in its original slot (old bytes+pad), the run
    is PRESERVED in place (no offset change, no pointer update).
  * Otherwise the run is PACKED: rows in original order from run start, 8-byte
    aligned if it fits, else 4/2/1; all pointers to its rows are updated.
  * Untranslated rows keep original bytes.  Reading rows keep original bytes.

Subcommands:
  build       apply --strings (default work/r5/ui_new_strings.jsonl) -> ELF + report
  selftest    identity roundtrip + subset replacement + force-pack tests
  fakeself    build E1 debug/fake SELF from original EBOOT.BIN + given ELF
  inject      write fake SELF into base ISO's EBOOT.BIN slot (copy base if needed)
  verify-iso  full streaming diff vs base ISO + region checks
  verify-elf  static verification of a built ELF against strings/inventory
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import os
import re
import struct
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EBOOT_ELF = os.path.join(ROOT, 'work', 'extracted', 'PS3_GAME', 'USRDIR', 'EBOOT.elf')
EBOOT_BIN = os.path.join(ROOT, 'work', 'extracted', 'PS3_GAME', 'USRDIR', 'EBOOT.BIN')
INV = os.path.join(ROOT, 'work', 'ui', 'eboot_ui_inventory.jsonl')
OTHER = os.path.join(ROOT, 'work', 'ui', 'eboot_ui_pool_other.jsonl')
DEFAULT_STRINGS = os.path.join(ROOT, 'work', 'r5', 'ui_new_strings.jsonl')
DEFAULT_STRINGS_FINAL = os.path.join(ROOT, 'work', 'r5', 'ui_new_strings_final.jsonl')
OUT_ELF = os.path.join(ROOT, 'work', 'r5', 'EBOOT_ui_full.elf')
OUT_BIN = os.path.join(ROOT, 'work', 'r5', 'EBOOT_ui_full.BIN')
OUT_REPORT = os.path.join(ROOT, 'work', 'r5', 'eboot_ui_apply_report.json')
OUT_OFFSETS = os.path.join(ROOT, 'work', 'r5', 'ui_new_offsets.jsonl')

DELTA = 0x10000
POOL_START = 0x5FA430
POOL_BOUNDARY = 0x64A750          # first byte after the pool (post-pool ASCII/keys)
PH1_LO, PH1_HI = 0x7C0000, 0x82B0BC
EMPTY_OFF = 0x5FD140              # fixed empty slot in kanji table
ELF_SIZE = 8577560
BIN_SIZE = 8579992
ORIG_ELF_SHA256 = '20df4af49aee89e06a7ca1568857beff9182eed201d8168f00a960c80a64a637'
ORIG_BIN_SHA256 = '85771649ad8bfb0119198adc9fc127c169738bfed189a7e6192bbdd4079335d1'
ISO_EBOOT_OFFSET = 0x17FC4800
FONT_CODE_TABLE_OFF = 0x7F7770
FONT_CODE_TABLE_COUNT = 3734

TABLES = [
    ('T1_tutorial', 0x820EDC, 512),
    ('T2_main_ui', 0x8216F4, 8216),
    ('T3_scenario', 0x829A54, 452),
    ('T4_system', 0x82AD4C, 71),
    ('T5_names', 0x7C0738, 3953),
    ('T6_misc', 0x7C4574, 276),
]
# Fixed non-main targets referenced by T5/T6 that are not in pool_other.jsonl
EXTRA_FIXED = {0x632790, 0x632798, 0x6327A0, 0x6327A8, 0x6327B0,   # T5 ASCII single chars ! ? , . )
               0x636880, 0x6372D8, 0x6372F0, 0x637310}              # T6 ASCII debug strings

# ---- fake SELF constants (verified in R3; see tools/rpcs3/eboot_self_poc.py)
SE_FLAGS_OFF = 8
SE_FLAGS_DEBUG = 0x8013
SEG_EXT_OFF = 0x290
SEG_EXT_SIZE = 0x20
PHNUM = 8
EHDR_OFF = 0x90
PHDR_OFF = 0xD0
PHDR_SIZE = 0x38
SHDR_OFF_SELF = 0x82E418
PAYLOAD = [(0, 0x7B75E8, 0x980), (0x7C0000, 0x6B0BC, 0x7C0980)]
GAPS = [(0x7B75E8, 0x8A18, 0x7B7F68), (0x82B0BC, 0x29DC, 0x82BA3C)]
CHUNK = 16 * 1024 * 1024

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(path, offset=0, size=None):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        f.seek(offset)
        left = size
        while True:
            want = CHUNK if left is None else min(CHUNK, left)
            if want <= 0:
                break
            b = f.read(want)
            if not b:
                break
            h.update(b)
            if left is not None:
                left -= len(b)
    return h.hexdigest()


def align_up(x, a):
    return (x + a - 1) & ~(a - 1)


def load_font_codes(d):
    """EBOOT glyph lookup table: 3,734 sorted BE u16 cp932 codes at 0x7F7770.
    Returns (set_of_codes, char -> first_code_in_table, code -> char)."""
    codes = [struct.unpack_from('>H', d, FONT_CODE_TABLE_OFF + 2 * i)[0] for i in range(FONT_CODE_TABLE_COUNT)]
    cset = set(codes)
    char_to_code = {}
    code_to_char = {}
    for c in codes:
        try:
            ch = bytes([c >> 8, c & 0xFF]).decode('cp932')
        except UnicodeDecodeError:
            continue
        code_to_char[c] = ch
        if ch not in char_to_code:
            char_to_code[ch] = c
    return cset, char_to_code, code_to_char


def normalize_new_bytes(nb, font_codes, font_char_to_code):
    """Make every non-PUA cp932 pair use a code present in the EBOOT glyph
    table.  Known case: 誾 original/font code is 0xFBA7, Python canonical
    encode gives 0xEE8B (not in table).  PUA icon bytes are passed through.
    Returns (normalized_bytes, fixes, missing)."""
    out = bytearray()
    fixes = []
    missing = []
    i = 0
    n = len(nb)
    while i < n:
        b = nb[i]
        if b < 0x80:
            out.append(b)
            i += 1
            continue
        if (0x81 <= b <= 0x9F or 0xE0 <= b <= 0xFC) and i + 1 < n:
            pair = bytes(nb[i:i + 2])
            try:
                ch = pair.decode('cp932')
            except UnicodeDecodeError:
                out += pair
                i += 2
                continue
            code = (b << 8) | nb[i + 1]
            if 0xE000 <= ord(ch) <= 0xF8FF:
                out += pair  # PUA icon / pass-through
                i += 2
                continue
            if code in font_codes:
                out += pair
                i += 2
                continue
            alt = font_char_to_code.get(ch)
            if alt is not None:
                out += bytes([alt >> 8, alt & 0xFF])
                fixes.append((ch, hex(code), hex(alt)))
                i += 2
                continue
            out += pair
            missing.append((ch, hex(code)))
            i += 2
            continue
        out.append(b)
        i += 1
    return bytes(out), fixes, missing


# --------------------------------------------------------------------------
# inventory / layout
# --------------------------------------------------------------------------
def load_inventory():
    rows = [json.loads(l) for l in open(INV, encoding='utf-8') if l.strip()]
    other = [json.loads(l) for l in open(OTHER, encoding='utf-8') if l.strip()]
    rows.sort(key=lambda r: r['offset'])
    return rows, other


def build_runs(d, rows):
    """Split main strings into contiguous runs bounded by non-main chunks."""
    main = {r['offset']: r for r in rows}
    chunks = []
    s = POOL_START
    for i in range(POOL_START, POOL_BOUNDARY):
        if d[i] == 0:
            if i > s:
                chunks.append((s, i))
            s = i + 1
    if s < POOL_BOUNDARY:
        chunks.append((s, POOL_BOUNDARY))
    chunk_starts = {s for s, _ in chunks}
    boundary_extra = [r for r in rows if r['offset'] not in chunk_starts]
    runs = []
    cur = None
    for s, e in chunks:
        if s in main:
            if cur is None:
                cur = {'start': s, 'offs': []}
            cur['offs'].append(s)
        else:
            if cur is not None:
                cur['end'] = s
                runs.append(cur)
                cur = None
    if cur is not None:
        cur['end'] = POOL_BOUNDARY
        runs.append(cur)
    for r in runs:
        for i, o in enumerate(r['offs']):
            r.setdefault('slots', {})[o] = (r['offs'][i + 1] if i + 1 < len(r['offs']) else r['end']) - o
    return runs, boundary_extra


def load_strings(path, rows, d, allow_missing=False, identity=False):
    """Return {id: bytes}, validation stats.  New bytes are normalized against
    the EBOOT glyph table (non-PUA pairs must use a code present there)."""
    inv = {r['id']: r for r in rows}
    font_codes, font_char_to_code, _ = load_font_codes(d)
    out = {}
    stats = {'file': path, 'rows': 0, 'bad': [], 'old_encoding_reencoded': [],
             'normalize_fixes': [], 'normalize_missing': [], 'normalize_rows': 0}
    if identity:
        return None, {'file': None, 'rows': 0, 'mode': 'identity', 'bad': []}
    for line in open(path, encoding='utf-8'):
        if not line.strip():
            continue
        x = json.loads(line)
        stats['rows'] += 1
        rid = x['id']
        r = inv.get(rid)
        if r is None:
            stats['bad'].append((rid, 'unknown_id'))
            continue
        off = r['offset']
        if 'offset' in x and x['offset'] != off:
            stats['bad'].append((rid, 'offset_mismatch'))
        nb = bytes.fromhex(x['new_bytes_hex'])
        if len(nb) != x.get('new_bytes_len', len(nb)):
            stats['bad'].append((rid, 'len_field_mismatch'))
        if b'\x00' in nb:
            stats['bad'].append((rid, 'nul_in_new_bytes'))
        old = d[off:off + r['bytes']]
        if 'old_bytes_hex' in x:
            ob = bytes.fromhex(x['old_bytes_hex'])
            if ob != old:
                # allow re-encoded old hex if it decodes to the same text
                try:
                    if ob.decode('cp932') == r['text']:
                        stats['old_encoding_reencoded'].append(rid)
                    else:
                        stats['bad'].append((rid, 'old_bytes_mismatch'))
                except UnicodeDecodeError:
                    stats['bad'].append((rid, 'old_bytes_mismatch'))
        try:
            dec = nb.decode('cp932')
        except UnicodeDecodeError:
            stats['bad'].append((rid, 'cp932_decode_fail'))
            dec = None
        nb2, fixes, missing = normalize_new_bytes(nb, font_codes, font_char_to_code)
        if fixes:
            if nb2.decode('cp932') != dec:
                stats['bad'].append((rid, 'normalize_changed_text'))
            stats['normalize_rows'] += 1
            stats['normalize_fixes'].append({'id': rid, 'fixes': fixes})
        if missing:
            stats['normalize_missing'].append({'id': rid, 'missing': missing})
        nb = nb2
        out[rid] = {'bytes': nb, 'offset': off, 'text': x.get('new_text'), 'decoded': dec,
                    'old_text': r['text'], 'class': r['class'], 'subclass': r['subclass']}
    missing = [r['id'] for r in rows if r['translatable'] and r['id'] not in out]
    stats['missing_translatable'] = len(missing)
    stats['missing_sample'] = missing[:10]
    if missing and not allow_missing:
        raise SystemExit(f'ERROR: {len(missing)} translatable rows missing from {path}: {missing[:5]}')
    for rid in out:
        if not inv[rid]['translatable']:
            stats['bad'].append((rid, 'untranslatable_row_in_strings'))
    if stats['bad']:
        raise SystemExit(f'ERROR: {len(stats["bad"])} bad string rows: {stats["bad"][:10]}')
    stats['bytes_total'] = sum(len(v['bytes']) for v in out.values())
    return out, stats


def plan_layout(d, rows, strings, identity=False, force_pack=False):
    """Choose per-run layout.  strings: {id: {bytes:...}} or None (identity)."""
    runs, boundary_extra = build_runs(d, rows)
    main = {r['offset']: r for r in rows}
    for r in runs:
        rows_in = [main[o] for o in r['offs']]
        overflow = []
        for rw in rows_in:
            nb = strings[rw['id']]['bytes'] if (strings and rw['id'] in strings) else d[rw['offset']:rw['offset'] + rw['bytes']]
            slot = r['slots'][rw['offset']]
            if len(nb) + 1 > slot:
                overflow.append(rw['offset'])
        r['overflow'] = overflow
        if identity or not overflow and not force_pack:
            r['mode'] = 'preserve'
            r['align'] = None
            r['newsize'] = None
            r['new_offs'] = {o: o for o in r['offs']}
        else:
            r['mode'] = 'pack'
            chosen = None
            for A in (8, 4, 2, 1):
                pos = r['start']
                new_offs = {}
                for rw in rows_in:
                    nb = strings[rw['id']]['bytes'] if (strings and rw['id'] in strings) else d[rw['offset']:rw['offset'] + rw['bytes']]
                    pos = align_up(pos, A)
                    new_offs[rw['offset']] = pos
                    pos += len(nb) + 1
                if pos <= r['end']:
                    chosen = (A, new_offs, pos - r['start'])
                    break
            if chosen is None:
                raise SystemExit(f'ERROR: run {r["start"]:#x}-{r["end"]:#x} cannot fit even unaligned')
            r['align'] = chosen[0]
            r['new_offs'] = chosen[1]
            r['newsize'] = chosen[2]
    return runs, boundary_extra


def table_membership():
    tbl = []
    for name, addr, cnt in TABLES:
        for i in range(cnt):
            tbl.append((addr + i * 4, name, i))
    by_pos = {p: (name, i) for p, name, i in tbl}
    return by_pos


def resolve_targets(d, rows, other, runs):
    """Find all T1..T6 targets that are neither main row / other row / extra fixed
    / empty NUL positions.  Returns (empty_offsets, fixed_extra_offsets, unknown)."""
    main = {r['offset'] for r in rows}
    oth = {r['offset'] for r in other}
    empty = collections.Counter()
    fixed_extra = collections.Counter()
    unknown = collections.Counter()
    run_regions = [(r['start'], r['end']) for r in runs]

    def in_run(fo):
        return any(s <= fo < e for s, e in run_regions)

    for name, addr, cnt in TABLES:
        for i in range(cnt):
            v = struct.unpack_from('>I', d, addr + i * 4)[0]
            fo = v - DELTA
            if fo in main or fo in oth or fo in EXTRA_FIXED:
                continue
            if 0 <= fo < len(d) - 1 and d[fo] == 0:
                empty[fo] += 1
            elif 0 <= fo < len(d) - 1 and not in_run(fo):
                # non-empty non-main chunk between runs (e.g. "ＶＳ", "＋%d", "－－") -> fixed
                fixed_extra[fo] += 1
            else:
                unknown[(name, fo)] += 1
    return empty, fixed_extra, unknown


def build_elf(elf_path=EBOOT_ELF, strings_path=DEFAULT_STRINGS, out_elf=None,
              identity=False, force_pack=False, allow_missing=False,
              offsets_out=None, quiet=False):
    t0 = time.time()
    d = open(elf_path, 'rb').read()
    if len(d) != ELF_SIZE:
        raise SystemExit(f'ERROR: ELF size {len(d)} != {ELF_SIZE}')
    rows, other = load_inventory()
    strings, sstats = load_strings(strings_path, rows, d, allow_missing=allow_missing, identity=identity)
    runs, boundary_extra = plan_layout(d, rows, strings, identity=identity, force_pack=force_pack)
    main = {r['offset']: r for r in rows}
    empty, fixed_extra, unknown_targets = resolve_targets(d, rows, other, runs)
    if unknown_targets:
        raise SystemExit(f'ERROR: unknown table targets: {list(unknown_targets.items())[:10]}')
    if boundary_extra and not all(r['offset'] == 0x62D9F0 for r in boundary_extra):
        raise SystemExit(f'ERROR: unexpected boundary extras: {[hex(r["offset"]) for r in boundary_extra]}')

    # ---- build old->new offset mapping -----------------------------------
    mapping = {}
    for r in runs:
        for o in r['offs']:
            mapping[o] = r['new_offs'][o]
    empty_remap = {}
    if not identity:
        for eo in empty:
            if eo != EMPTY_OFF:
                empty_remap[eo] = EMPTY_OFF
                mapping[eo] = EMPTY_OFF

    # snapshot all aligned references to mapped old offsets (scan whole file)
    known_va_pos = {addr + i * 4 for _, addr, cnt in TABLES for i in range(cnt)}
    all_starts_old = ({r['offset'] for r in rows} | {r['offset'] for r in other} | EXTRA_FIXED
                      | set(fixed_extra) | set(empty) | {r['offset'] for r in boundary_extra})
    ref_old = []          # (pos, old_fo, section)
    ref_by_region = collections.Counter()
    file_ref_old = []     # (pos, old_file_offset) -- offset-form tables (0x7de7xx-0x7e2xxx, 0x7efxxx)
    file_ref_amb = []
    for p in range(0, len(d) - 3, 4):
        v = struct.unpack_from('>I', d, p)[0]
        fo = v - DELTA
        if fo in mapping:
            sec = 'PH1' if PH1_LO <= p < PH1_HI else ('PH0' if p < 0x7B75E8 else 'other')
            ref_old.append((p, fo, sec))
            ref_by_region[sec] += 1
            continue
        # file-offset-form references: value == old file offset of a mapped row
        if p in known_va_pos:
            continue
        if v in mapping:
            if (v - DELTA) in all_starts_old:
                file_ref_amb.append((p, v))
            else:
                file_ref_old.append((p, v))
    if any(sec != 'PH1' for _, _, sec in ref_old):
        bad = [(hex(p), hex(fo), sec) for p, fo, sec in ref_old if sec != 'PH1'][:20]
        raise SystemExit(f'ERROR: refs outside PH1 found: {bad}')
    if file_ref_amb:
        raise SystemExit(f'ERROR: ambiguous VA/file-offset refs: {[(hex(p), hex(v)) for p, v in file_ref_amb[:10]]}')
    if any(not (PH1_LO <= p < PH1_HI) for p, _ in file_ref_old):
        bad = [(hex(p), hex(v)) for p, v in file_ref_old if not (PH1_LO <= p < PH1_HI)][:10]
        raise SystemExit(f'ERROR: file-offset refs outside PH1: {bad}')

    # ---- write new ELF ----------------------------------------------------
    out = bytearray(d)
    changed_regions = []
    for r in runs:
        rows_in = [main[o] for o in r['offs']]
        # zero the run region, then write strings
        for i in range(r['start'], r['end']):
            out[i] = 0
        for rw in rows_in:
            o = rw['offset']
            nb = strings[rw['id']]['bytes'] if (strings and rw['id'] in strings) else d[o:o + rw['bytes']]
            no = r['new_offs'][o]
            out[no:no + len(nb)] = nb
            out[no + len(nb)] = 0
        changed_regions.append((r['start'], r['end'], r['mode'], r['align'], r['newsize']))

    # ---- update references ------------------------------------------------
    updates = 0
    for p, old_fo, sec in ref_old:
        new_fo = mapping[old_fo]
        if new_fo != old_fo:
            struct.pack_into('>I', out, p, new_fo + DELTA)
            updates += 1
    file_updates = 0
    for p, old_v in file_ref_old:
        new_v = mapping[old_v]
        if new_v != old_v:
            struct.pack_into('>I', out, p, new_v)
            file_updates += 1

    out = bytes(out)

    # ---- verification -----------------------------------------------------
    ver = {}
    ver['elf_size_ok'] = len(out) == ELF_SIZE
    ver['header_unchanged'] = out[:0x200] == d[:0x200]
    ver['shdrs_unchanged'] = out[0x82DA98:0x82E218] == d[0x82DA98:0x82E218]
    # diff map
    diff_positions = []
    for i in range(len(d)):
        if out[i] != d[i]:
            diff_positions.append(i)
    allowed = bytearray(len(d))
    for r in runs:
        for i in range(r['start'], r['end']):
            allowed[i] = 1
    for p, _, _ in ref_old:
        for k in range(4):
            allowed[p + k] = 1
    for p, _ in file_ref_old:
        for k in range(4):
            allowed[p + k] = 1
    diff_outside = [i for i in diff_positions if not allowed[i]]
    ver['changed_bytes'] = len(diff_positions)
    ver['changed_outside_allowed'] = len(diff_outside)
    ver['changed_outside_sample'] = [hex(x) for x in diff_outside[:20]]
    # post-pool / non-run pool bytes unchanged
    ver['post_pool_unchanged'] = out[POOL_BOUNDARY:PH1_LO] == d[POOL_BOUNDARY:PH1_LO]
    ver['ph1_tail_unchanged'] = out[PH1_HI:] == d[PH1_HI:]
    non_run_pool_diff = [i for i in diff_positions if POOL_START <= i < POOL_BOUNDARY
                         and not any(r['start'] <= i < r['end'] for r in runs)]
    ver['non_run_pool_changed'] = len(non_run_pool_diff)
    ver['code_changed'] = sum(1 for i in diff_positions if i < 0x5BEDC0)

    # table target catalog
    main_new = {r['new_offs'][o]: main[o] for r in runs for o in r['offs']}
    fixed_ok = ({r['offset'] for r in other} | EXTRA_FIXED | set(fixed_extra) | {EMPTY_OFF}
                | {r['offset'] for r in boundary_extra})
    if identity:
        fixed_ok |= set(empty)   # empty gap targets stay valid when nothing is moved
    tbl_counts = collections.Counter()
    tbl_bad = []
    old_tbl_values = {}
    for name, addr, cnt in TABLES:
        for i in range(cnt):
            old_v = struct.unpack_from('>I', d, addr + i * 4)[0]
            new_v = struct.unpack_from('>I', out, addr + i * 4)[0]
            old_fo = old_v - DELTA
            new_fo = new_v - DELTA
            exp = mapping.get(old_fo, old_fo)
            if new_fo != exp:
                tbl_bad.append((name, i, hex(old_fo), hex(new_fo), hex(exp)))
                continue
            if new_fo in main_new:
                tbl_counts[name + ':main'] += 1
            elif new_fo in fixed_ok:
                tbl_counts[name + ':fixed'] += 1
            else:
                tbl_bad.append((name, i, hex(old_fo), hex(new_fo), 'invalid_target'))
    ver['table_bad'] = tbl_bad[:20]
    ver['table_counts'] = dict(tbl_counts)

    # content check: every main row at its new offset
    content_bad = []
    translated_rows = 0
    untranslated_rows = 0
    for r in runs:
        for o in r['offs']:
            rw = main[o]
            no = r['new_offs'][o]
            if strings and rw['id'] in strings:
                exp = strings[rw['id']]['bytes']
                translated_rows += 1
            else:
                exp = d[o:o + rw['bytes']]
                untranslated_rows += 1
            got = out[no:no + len(exp)]
            term = out[no + len(exp)]
            if got != exp or term != 0:
                content_bad.append((rw['id'], hex(o), hex(no), len(exp), term))
                continue
            # slot must be fully zero-padded up to next new string start (or run end)
            # (checked implicitly: region was zeroed before writing)
    ver['content_bad'] = content_bad[:20]
    ver['translated_rows'] = translated_rows
    ver['untranslated_rows'] = untranslated_rows
    # reading rows intact: bytes equal original and T5 refs map to same reading text
    reading_rows = [r for r in rows if r['class'] == 'reading']
    reading_bad = []
    for rr in reading_rows:
        # find new offset
        no = None
        for r in runs:
            if rr['offset'] in r['new_offs']:
                no = r['new_offs'][rr['offset']]
                break
        if no is None:
            if out[rr['offset']:rr['offset'] + rr['bytes'] + 1] != d[rr['offset']:rr['offset'] + rr['bytes'] + 1]:
                reading_bad.append((rr['id'], 'fixed_row_changed'))
            continue
        if out[no:no + rr['bytes'] + 1] != d[rr['offset']:rr['offset'] + rr['bytes'] + 1]:
            reading_bad.append((rr['id'], hex(no)))
    ver['reading_rows'] = len(reading_rows)
    ver['reading_bad'] = reading_bad[:20]
    # T5 pairing check: old target text == new target text for each T5 entry
    t5_bad = []
    for i in range(TABLES[4][2]):
        p = TABLES[4][1] + i * 4
        ov = struct.unpack_from('>I', d, p)[0]
        nv = struct.unpack_from('>I', out, p)[0]
        ofo = ov - DELTA
        nfo = nv - DELTA
        if ofo in main:
            ot = main[ofo]['text']
            nr = main_new.get(nfo)
            if nr is None or nr['text'] != ot:
                t5_bad.append((i, hex(ofo), hex(nfo)))
        elif ofo in empty:
            if nfo != EMPTY_OFF and not (identity and nfo == ofo):
                t5_bad.append((i, 'empty->', hex(nfo)))
        else:
            if nfo != ofo:
                t5_bad.append((i, 'fixed_moved', hex(ofo), hex(nfo)))
    ver['t5_pair_bad'] = t5_bad[:20]
    # refs verification: snapshot positions now equal mapping
    ref_bad = []
    for p, old_fo, sec in ref_old:
        nv = struct.unpack_from('>I', out, p)[0]
        if nv != mapping[old_fo] + DELTA:
            ref_bad.append((hex(p), hex(old_fo), hex(nv)))
    ver['ref_bad'] = ref_bad[:20]
    ver['refs_total'] = len(ref_old)
    ver['refs_updated'] = updates
    ver['refs_by_region'] = dict(ref_by_region)
    # file-offset-form refs verification
    fref_bad = []
    for p, old_v in file_ref_old:
        nv = struct.unpack_from('>I', out, p)[0]
        if nv != mapping[old_v]:
            fref_bad.append((hex(p), hex(old_v), hex(nv)))
    ver['file_refs_total'] = len(file_ref_old)
    ver['file_refs_updated'] = file_updates
    ver['file_ref_bad'] = fref_bad[:20]
    ver['file_refs_by_bin'] = dict(collections.Counter(p >> 12 for p, _ in file_ref_old))
    ver['file_refs_target_classes'] = dict(collections.Counter(
        (main[v]['class'] + '/' + main[v]['subclass']) for _, v in file_ref_old if v in main))
    ver['file_refs_target_moved'] = sum(1 for _, v in file_ref_old if mapping[v] != v)
    ver['refs_by_source'] = {
        'main_rows': sum(1 for _, fo, _ in ref_old if fo in main and fo not in empty),
        'empty_remap': sum(1 for _, fo, _ in ref_old if fo in empty_remap),
        'empty_already_0x5fd140': sum(1 for _, fo, _ in ref_old if fo == EMPTY_OFF),
        'self_or_preserved': sum(1 for _, fo, _ in ref_old if fo in mapping and mapping[fo] == fo and fo not in empty_remap and fo != EMPTY_OFF),
    }
    # count updates by table / outside
    by_pos = table_membership()
    up_by = collections.Counter()
    for p, old_fo, sec in ref_old:
        if mapping[old_fo] != old_fo:
            m = by_pos.get(p)
            up_by[m[0] if m else 'outside_tables'] += 1
    ver['updates_by_table'] = dict(up_by)

    # run summary
    run_summary = []
    for r in runs:
        old_bytes = sum(main[o]['bytes'] + 1 for o in r['offs'])
        new_bytes = sum((len(strings[main[o]['id']]['bytes']) if strings and main[o]['id'] in strings else main[o]['bytes']) + 1 for o in r['offs'])
        run_summary.append({'start': hex(r['start']), 'end': hex(r['end']), 'region_size': r['end'] - r['start'],
                            'rows': len(r['offs']), 'mode': r['mode'], 'align': r['align'],
                            'overflow_rows': len(r['overflow']), 'new_size': r['newsize'],
                            'old_raw': old_bytes, 'new_raw': new_bytes})
    ver['runs'] = run_summary
    ver['packed_runs'] = sum(1 for r in runs if r['mode'] == 'pack')
    ver['preserved_runs'] = sum(1 for r in runs if r['mode'] == 'preserve')
    ver['empty_targets'] = {hex(k): v for k, v in sorted(empty.items())}
    ver['empty_remap'] = {hex(k): hex(v) for k, v in empty_remap.items()}
    ver['empty_remap_refs'] = sum(1 for _, fo, _ in ref_old if fo in empty_remap)
    ver['fixed_extra_targets'] = {hex(k): v for k, v in sorted(fixed_extra.items())}
    # changed bytes within runs / refs
    ver['changed_in_runs'] = sum(1 for i in diff_positions if any(r['start'] <= i < r['end'] for r in runs))
    ver['changed_in_refs'] = sum(1 for i in diff_positions
                                 if any(p <= i < p + 4 for p, _, _ in ref_old)
                                 or any(p <= i < p + 4 for p, _ in file_ref_old))
    ver['new_main_raw'] = sum((len(strings[main[o]['id']]['bytes']) if strings and main[o]['id'] in strings else main[o]['bytes']) + 1 for r in runs for o in r['offs']) + sum(r['bytes'] + 1 for r in boundary_extra)
    ver['old_main_raw'] = sum(r['bytes'] + 1 for r in rows)
    ok = (ver['elf_size_ok'] and ver['header_unchanged'] and ver['shdrs_unchanged']
          and ver['changed_outside_allowed'] == 0 and ver['post_pool_unchanged']
          and ver['ph1_tail_unchanged']
          and ver['non_run_pool_changed'] == 0 and ver['code_changed'] == 0
          and not ver['table_bad'] and not ver['content_bad'] and not ver['reading_bad']
          and not ver['t5_pair_bad'] and not ver['ref_bad'] and not ver['file_ref_bad'])
    ver['ok'] = ok

    report = {
        'generated_at': dt.datetime.now().astimezone().isoformat(timespec='seconds'),
        'mode': 'identity' if identity else ('full' if strings else 'repack'),
        'force_pack': force_pack,
        'identity': identity,
        'input_elf': elf_path,
        'input_elf_sha256': sha256_bytes(d),
        'strings': sstats,
        'out_elf': out_elf,
        'out_elf_sha256': sha256_bytes(out),
        'out_elf_size': len(out),
        'total_changed_bytes': len(diff_positions),
        'translated_rows': translated_rows,
        'untranslated_rows': untranslated_rows,
        'total_main_rows': len(rows),
        'new_main_raw': ver['new_main_raw'],
        'old_main_raw': ver['old_main_raw'],
        'main_raw_delta': ver['new_main_raw'] - ver['old_main_raw'],
        'verify': ver,
        'elapsed_s': round(time.time() - t0, 2),
    }
    if out_elf:
        with open(out_elf, 'wb') as f:
            f.write(out)
    # per-row offsets map
    if offsets_out:
        with open(offsets_out, 'w', encoding='utf-8', newline='\n') as f:
            for r in runs:
                for o in r['offs']:
                    rw = main[o]
                    no = r['new_offs'][o]
                    nb = strings[rw['id']]['bytes'] if (strings and rw['id'] in strings) else d[o:o + rw['bytes']]
                    f.write(json.dumps({
                        'id': rw['id'], 'old_offset': o, 'old_va': o + DELTA,
                        'new_offset': no, 'new_va': no + DELTA,
                        'run_start': r['start'], 'run_mode': r['mode'], 'align': r['align'],
                        'old_bytes': rw['bytes'], 'new_bytes': len(nb),
                        'translated': bool(strings and rw['id'] in strings),
                        'class': rw['class'], 'subclass': rw['subclass'],
                        'old_text': rw['text'], 'new_text': strings[rw['id']]['text'] if (strings and rw['id'] in strings) else rw['text'],
                    }, ensure_ascii=False) + '\n')
    if not quiet:
        print(json.dumps({k: report[k] for k in ('mode', 'out_elf', 'out_elf_sha256', 'total_changed_bytes',
                                                 'translated_rows', 'untranslated_rows', 'new_main_raw',
                                                 'old_main_raw', 'main_raw_delta', 'elapsed_s')}, ensure_ascii=False, indent=1))
        print('verify ok:', ver['ok'], '| packed runs:', ver['packed_runs'], 'preserved runs:', ver['preserved_runs'],
              '| refs total:', ver['refs_total'], 'updated:', ver['refs_updated'],
              '| file refs:', ver['file_refs_total'], 'updated:', ver['file_refs_updated'],
              '| tables:', json.dumps(ver['table_counts']), '| updates:', json.dumps(ver['updates_by_table']))
        if not ver['ok']:
            for k in ('table_bad', 'content_bad', 'reading_bad', 't5_pair_bad', 'ref_bad', 'file_ref_bad', 'changed_outside_sample'):
                if ver.get(k):
                    print('  BAD', k, ver[k][:5])
    return out, report


# --------------------------------------------------------------------------
# fake SELF (E1) + ISO
# --------------------------------------------------------------------------
def build_fakeself(elf_path, out_bin, bin_path=EBOOT_BIN, report_path=None):
    orig = open(bin_path, 'rb').read()
    elf = open(elf_path, 'rb').read()
    if len(orig) != BIN_SIZE:
        raise SystemExit(f'ERROR: original EBOOT.BIN size {len(orig)} != {BIN_SIZE}')
    if len(elf) != ELF_SIZE:
        raise SystemExit(f'ERROR: ELF size {len(elf)} != {ELF_SIZE}')
    if sha256_bytes(orig) != ORIG_BIN_SHA256:
        raise SystemExit('ERROR: original EBOOT.BIN sha mismatch (container changed?)')
    out = bytearray(orig)
    struct.pack_into('>H', out, SE_FLAGS_OFF, SE_FLAGS_DEBUG)
    segs = []
    for i in range(PHNUM):
        o = SEG_EXT_OFF + i * SEG_EXT_SIZE
        off, size, comp, unk, enc = struct.unpack_from('>QQIIQ', orig, o)
        segs.append({'idx': i, 'offset': hex(off), 'size': hex(size), 'compression': comp, 'encryption': enc})
    for i in range(PHNUM):
        o = SEG_EXT_OFF + i * SEG_EXT_SIZE
        if i < len(PAYLOAD):
            _, size, off = PAYLOAD[i]
            struct.pack_into('>QQIIQ', out, o, off, size, 1, 0, 1)
        else:
            struct.pack_into('>QQIIQ', out, o, 0, 0, 1, 0, 0)
    for elf_off, size, self_off in PAYLOAD:
        out[self_off:self_off + size] = elf[elf_off:elf_off + size]
    for elf_off, size, self_off in GAPS:
        out[self_off:self_off + size] = elf[elf_off:elf_off + size]
    out = bytes(out)

    # simulate RPCS3 debug-SELF MakeElf byte-for-byte
    rec = bytearray(ELF_SIZE)
    rec[0:0x40] = out[EHDR_OFF:EHDR_OFF + 0x40]
    phdrs = [out[PHDR_OFF + i * PHDR_SIZE:PHDR_OFF + (i + 1) * PHDR_SIZE] for i in range(PHNUM)]
    p_off = [struct.unpack_from('>Q', ph, 8)[0] for ph in phdrs]
    p_fsz = [struct.unpack_from('>Q', ph, 32)[0] for ph in phdrs]
    meta = []
    for i in range(PHNUM):
        o = SEG_EXT_OFF + i * SEG_EXT_SIZE
        off, size = struct.unpack_from('>QQ', out, o)
        if size == 0 or off < struct.unpack_from('>Q', out, 16)[0]:
            continue
        meta.append((i, off, size))
    for i, off, size in meta:
        if size != p_fsz[i]:
            raise SystemExit(f'ERROR: seg size mismatch at {i}')
        rec[p_off[i]:p_off[i] + size] = out[off:off + size]
    eshoff = struct.unpack_from('>Q', out, EHDR_OFF + 40)[0]
    eshnum = struct.unpack_from('>H', out, EHDR_OFF + 60)[0]
    eshentsize = struct.unpack_from('>H', out, EHDR_OFF + 58)[0]
    sh_size = eshnum * eshentsize
    rec[eshoff:eshoff + sh_size] = out[SHDR_OFF_SELF:SHDR_OFF_SELF + sh_size]
    regions = [(p_off[i], p_off[i] + p_fsz[i], off + size) for i, off, size in meta]
    regions.append((eshoff, eshoff + sh_size, SHDR_OFF_SELF + sh_size))
    regions.sort()
    elf_cursor, self_cursor = 0, 0x980
    for r in regions:
        if elf_cursor < r[0]:
            gap = r[0] - elf_cursor
            rec[elf_cursor:elf_cursor + gap] = out[self_cursor:self_cursor + gap]
        elf_cursor, self_cursor = r[1], r[2]
    for i, ph in enumerate(phdrs):
        rec[0x40 + i * PHDR_SIZE:0x40 + (i + 1) * PHDR_SIZE] = ph
    rec = bytes(rec)
    match = rec == elf
    res = {
        'elf': elf_path, 'elf_sha256': sha256_bytes(elf),
        'fake_self': out_bin, 'fake_self_size': len(out), 'fake_self_sha256': sha256_bytes(out),
        'simulated_makeelf_matches_elf': match, 'pass': bool(match and len(out) == BIN_SIZE),
    }
    with open(out_bin, 'wb') as f:
        f.write(out)
    if report_path:
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
    return res


def inject_iso(base_iso, out_iso, image_path, report_path=None, full_diff=True):
    img = open(image_path, 'rb').read()
    if len(img) != BIN_SIZE:
        raise SystemExit(f'ERROR: image size {len(img)} != {BIN_SIZE}')
    base_region = sha256_file(base_iso, ISO_EBOOT_OFFSET, BIN_SIZE)
    if os.path.abspath(base_iso) == os.path.abspath(out_iso):
        raise SystemExit('ERROR: base and out ISO must differ')
    copy_stats = None
    if not os.path.exists(out_iso):
        t0 = time.time()
        h = hashlib.sha256()
        with open(base_iso, 'rb') as fi, open(out_iso, 'wb') as fo:
            while True:
                b = fi.read(CHUNK)
                if not b:
                    break
                h.update(b)
                fo.write(b)
        copy_stats = {'copied': True, 'elapsed_s': round(time.time() - t0, 2), 'src_sha256': h.hexdigest()}
        if h.hexdigest() != sha256_file(base_iso):
            raise SystemExit('ERROR: base ISO changed while copying')
    else:
        copy_stats = {'copied': False}
    out_size = os.path.getsize(out_iso)
    if out_size != os.path.getsize(base_iso):
        raise SystemExit(f'ERROR: ISO size mismatch {out_size}')
    with open(out_iso, 'r+b') as f:
        f.seek(ISO_EBOOT_OFFSET)
        f.write(img)
        f.flush()
        os.fsync(f.fileno())
    region_after = sha256_file(out_iso, ISO_EBOOT_OFFSET, BIN_SIZE)
    res = {
        'base_iso': base_iso, 'base_iso_sha256': sha256_file(base_iso),
        'base_region_sha256': base_region,
        'out_iso': out_iso, 'out_iso_size': out_size,
        'iso_offset': hex(ISO_EBOOT_OFFSET), 'iso_region_size': BIN_SIZE,
        'image': image_path, 'image_sha256': sha256_bytes(img),
        'region_sha256_after': region_after,
        'region_matches_image': region_after == sha256_bytes(img),
        'copy': copy_stats,
    }
    if full_diff:
        res['full_diff_vs_base'] = diff_two_isos(base_iso, out_iso)
    if report_path:
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
    return res


def diff_two_isos(a, b):
    t0 = time.time()
    n = 0
    first = []
    pos = 0
    with open(a, 'rb') as fa, open(b, 'rb') as fb:
        while True:
            ra = fa.read(CHUNK)
            rb = fb.read(CHUNK)
            if not ra and not rb:
                break
            if ra != rb:
                for i in range(min(len(ra), len(rb))):
                    if ra[i] != rb[i]:
                        n += 1
                        if len(first) < 16:
                            first.append(pos + i)
            pos += len(ra)
    return {'diff_bytes': n, 'first_diff_offsets': [hex(x) for x in first],
            'all_inside_eboot_region': all(ISO_EBOOT_OFFSET <= x < ISO_EBOOT_OFFSET + BIN_SIZE for x in first),
            'elapsed_s': round(time.time() - t0, 2)}


def verify_iso(base_iso, iso_path, image_path):
    res = {'base_iso': base_iso, 'iso': iso_path, 'region_sha256': sha256_file(iso_path, ISO_EBOOT_OFFSET, BIN_SIZE)}
    if image_path:
        res['image_sha256'] = sha256_file(image_path)
        res['region_matches_image'] = res['region_sha256'] == res['image_sha256']
    res['full_diff_vs_base'] = diff_two_isos(base_iso, iso_path)
    res['iso_sha256'] = sha256_file(iso_path)
    return res


# --------------------------------------------------------------------------
# selftest
# --------------------------------------------------------------------------
def selftest():
    d = open(EBOOT_ELF, 'rb').read()
    rows, other = load_inventory()
    res = {}
    # 1) identity roundtrip: must be byte-identical
    out, rep = build_elf(identity=True, quiet=True)
    res['identity_byte_identical'] = (out == d)
    res['identity_changed_bytes'] = rep['total_changed_bytes']
    res['identity_ok'] = rep['verify']['ok']
    # 2) subset replacement: 16 rows; some overflow own slots in several runs
    strings, _ = load_strings(DEFAULT_STRINGS, rows, d)
    pick = []
    # rows whose new bytes overflow their slot (from current strings), spread across runs/classes
    runs, _ = build_runs(d, rows)
    main = {r['offset']: r for r in rows}
    over_by_run = {}
    for r in runs:
        for o in r['offs']:
            rw = main[o]
            nb = strings[rw['id']]['bytes'] if rw['id'] in strings else d[o:o + rw['bytes']]
            if len(nb) + 1 > r['slots'][o]:
                over_by_run.setdefault(r['start'], []).append(rw['id'])
    for st, ids in over_by_run.items():
        pick += ids[:2]
    pick = list(dict.fromkeys(pick))[:20]
    # add a few fitting rows from preserved + packed runs, a reading pair and PUA
    inv = {r['id']: r for r in rows}
    for want_sub in ('reading', 'button_guide', 'tutorial_message', 'person_name'):
        for r in rows:
            if r['subclass'] == want_sub and r['translatable'] and r['id'] in strings and r['id'] not in pick:
                pick.append(r['id'])
                break
    for r in rows:
        if r['translatable'] and r['id'] in strings and any(0xE000 <= ord(c) <= 0xF8FF for c in r['text']):
            pick.append(r['id'])
            break
    pick = list(dict.fromkeys(pick))
    sub_path = os.path.join(ROOT, 'work', 'r5', '_selftest_subset.jsonl')
    with open(sub_path, 'w', encoding='utf-8', newline='\n') as f:
        for rid in pick:
            r = inv[rid]
            nb = strings[rid]['bytes']
            f.write(json.dumps({'id': rid, 'offset': r['offset'], 'new_text': strings[rid]['text'],
                                'new_bytes_hex': nb.hex(), 'new_bytes_len': len(nb),
                                'old_bytes_hex': d[r['offset']:r['offset'] + r['bytes']].hex()}, ensure_ascii=False) + '\n')
    out2, rep2 = build_elf(strings_path=sub_path, allow_missing=True, quiet=True)
    res['subset'] = {
        'selected': len(pick), 'runs_packed': rep2['verify']['packed_runs'],
        'runs_preserved': rep2['verify']['preserved_runs'],
        'ok': rep2['verify']['ok'], 'translated_rows': rep2['translated_rows'],
        'changed_bytes': rep2['total_changed_bytes'], 'refs_updated': rep2['verify']['refs_updated'],
        'file_refs_total': rep2['verify']['file_refs_total'],
        'file_refs_updated': rep2['verify']['file_refs_updated'],
        'empty_remap_refs': rep2['verify']['empty_remap_refs'],
        'tables_ok': not rep2['verify']['table_bad'],
        'select_sample': pick[:8],
    }
    # 3) force-pack: all runs packed (full reference update path), current strings
    out3, rep3 = build_elf(strings_path=DEFAULT_STRINGS, force_pack=True, quiet=True)
    res['force_pack'] = {'ok': rep3['verify']['ok'], 'packed_runs': rep3['verify']['packed_runs'],
                         'preserved_runs': rep3['verify']['preserved_runs'],
                         'refs_updated': rep3['verify']['refs_updated'],
                         'file_refs_total': rep3['verify']['file_refs_total'],
                         'file_refs_updated': rep3['verify']['file_refs_updated'],
                         'changed_bytes': rep3['total_changed_bytes'],
                         'tables_ok': not rep3['verify']['table_bad']}
    # 4) identity force-pack?  (expected to move a few extra-pad rows; check refs stay consistent)
    res['pass'] = bool(res['identity_byte_identical'] and res['identity_ok'] and res['subset']['ok'] and res['force_pack']['ok'])
    return res


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def default_strings():
    return DEFAULT_STRINGS_FINAL if os.path.exists(DEFAULT_STRINGS_FINAL) else DEFAULT_STRINGS


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build')
    b.add_argument('--strings', default=None, help='strings jsonl (default: final if exists else current)')
    b.add_argument('--out-elf', default=OUT_ELF)
    b.add_argument('--offsets-out', default=OUT_OFFSETS)
    b.add_argument('--report', default=OUT_REPORT)
    b.add_argument('--identity', action='store_true')
    b.add_argument('--force-pack', action='store_true')
    b.add_argument('--allow-missing', action='store_true')
    b.add_argument('--no-report', action='store_true')
    b.add_argument('--quiet', action='store_true')
    s = sub.add_parser('selftest')
    s.add_argument('--report', default=os.path.join(ROOT, 'work', 'r5', 'selftest_report.json'))
    f = sub.add_parser('fakeself')
    f.add_argument('--elf', default=OUT_ELF)
    f.add_argument('--out', default=OUT_BIN)
    f.add_argument('--report', default=os.path.join(ROOT, 'work', 'r5', 'fakeself_report.json'))
    i = sub.add_parser('inject')
    i.add_argument('--base', required=True)
    i.add_argument('--out', required=True)
    i.add_argument('--image', default=OUT_BIN)
    i.add_argument('--report', default=os.path.join(ROOT, 'work', 'r5', 'iso_inject_report.json'))
    i.add_argument('--no-diff', action='store_true')
    v = sub.add_parser('verify-iso')
    v.add_argument('--base', required=True)
    v.add_argument('--iso', required=True)
    v.add_argument('--image', default=OUT_BIN)
    v.add_argument('--report', default='')
    a = ap.parse_args()
    if a.cmd == 'build':
        strings = a.strings or default_strings()
        out, rep = build_elf(strings_path=strings, out_elf=a.out_elf, identity=a.identity,
                             force_pack=a.force_pack, allow_missing=a.allow_missing,
                             offsets_out=a.offsets_out, quiet=a.quiet)
        if not a.no_report:
            rep['out_offsets'] = a.offsets_out
            with open(a.report, 'w', encoding='utf-8') as f:
                json.dump(rep, f, ensure_ascii=False, indent=2)
            if not a.quiet:
                print('wrote', a.report)
        return 0 if rep['verify']['ok'] else 1
    if a.cmd == 'selftest':
        res = selftest()
        with open(a.report, 'w', encoding='utf-8') as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        print('PASS' if res['pass'] else 'FAIL', a.report)
        return 0 if res['pass'] else 1
    if a.cmd == 'fakeself':
        res = build_fakeself(a.elf, a.out, report_path=a.report)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        print('PASS' if res['pass'] else 'FAIL')
        return 0 if res['pass'] else 1
    if a.cmd == 'inject':
        res = inject_iso(a.base, a.out, a.image, report_path=a.report, full_diff=not a.no_diff)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res['region_matches_image'] else 1
    if a.cmd == 'verify-iso':
        res = verify_iso(a.base, a.iso, a.image)
        if a.report:
            with open(a.report, 'w', encoding='utf-8') as f:
                json.dump(res, f, ensure_ascii=False, indent=2)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        ok = res.get('region_matches_image', True) and res['full_diff_vs_base']['all_inside_eboot_region']
        return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
