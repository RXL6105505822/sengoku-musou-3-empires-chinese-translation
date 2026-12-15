#!/usr/bin/env python3
"""Locate LINKDATA_PS3.BNS inside the Sengoku Musou 3 Empires ISO, build a
workspace ISO copy with the 6-byte eqlen PoC patch, and verify byte-exactness.

Proof chain:
  * ISO -> embedded BNS offset: scan for the BNS header + validate the 2002-entry
    big-endian TOC (0x800 alignment; first/last entries) + SHA-256 of the BNS
    region equals the known original BNS hash.
  * Copy original ISO -> work/test_iso/sm3e_bns_eqlen.iso (source hash checked
    against the known original ISO SHA-256 during the copy).
  * Patch only the 6-byte window 91 E5 8D E2 8F E9 -> 91 E5 8D E3 8F E9 at the
    ACTUAL PoC location (BNS 0x2109B0 = 2165168; ISO 0x18A041B0).
    NOTE: the task text / archive_structure.md cite 0x210950, but that offset
    holds 90 ED 82 A2 82 CD ("戦いは"), not 91 E5 8D E2 8F E9.  The real PoC
    (work/bns/repack_poc.json patch_abs_offset=2165168 and a byte-level diff of
    original BNS vs eqlen_poc) patches at 0x2109B0 and differs in exactly one
    byte: BNS 0x2109B3 E2 -> E3 (ISO 0x18A041B3).  This tool records both
    offsets and derives the expected ISO diff from the BNS-vs-PoC diff.
  * Post-check: stream both ISO files, stream-compare every byte, require the
    ISO diff set to equal the BNS-vs-PoC diff set mapped into the ISO; hash the
    full patched ISO, the original & patched BNS regions, and compare with the
    known original BNS hash / the eqlen_poc file hash.

Reads the original ISO read-only; all writes stay in the workspace.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import struct
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ORIGINAL_ISO = r'<SM3E_FILES>/<path> Musou 3 - Empires (Japan Asia)\Sengoku Musou 3 - Empires (Japan, Asia).iso'
ORIGINAL_ISO_SHA256 = 'a209863462c1db79ffc378fe2d42307153ae7ab0341cf23ea7a57faaddc455b7'
ORIGINAL_ISO_SIZE = 7892107264
ORIGINAL_BNS = os.path.join(ROOT, 'work', 'extracted', 'PS3_GAME', 'USRDIR', 'LINKDATA_PS3.BNS')
ORIGINAL_BNS_SHA256 = 'ea5255667234399b4f403a39b5f2f8c166f30a1c7e616cb4e58584566aec4730'
EQLEN_POC = os.path.join(ROOT, 'work', 'bns', 'repack', 'LINKDATA_PS3.BNS.eqlen_poc')
COPY_DEFAULT = os.path.join(ROOT, 'work', 'test_iso', 'sm3e_bns_eqlen.iso')
LOGDIR_DEFAULT = os.path.join(ROOT, 'artifacts', 'logs')

BNS_SIZE = 2611531776  # 0x9BA8D000
BNS_HEADER = bytes.fromhex('00019dad000007d200000800')  # 00 01 9D AD | count=2002 | block=0x800
TOC_OFFSET = 0x10
TOC_COUNT = 2002
TOC_BLOCK = 0x800
TOC_FIRST = (8, 0x11EF0)          # block 8 -> 0x4000, size 0x11EF0
TOC_LAST = (0x9BA8B000 // 0x800, 0x1948)

# Offset stated in the task text / archive_structure.md (holds "戦いは", NOT 大坂城).
TASK_STATED_REL_OFFSET = 0x210950
# Actual eqlen PoC offset: 0x2109B0 == 2165168 (repack_poc.json patch_abs_offset).
PATCH_REL_OFFSET = 0x2109B0
PATCH_OLD = bytes.fromhex('91e58de28fe9')  # 大坂城
PATCH_NEW = bytes.fromhex('91e58de38fe9')  # 大阪城
ENTRY10_START = 0x210800
ENTRY10_END = ENTRY10_START + 10234

CHUNK = 8 << 20

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec='seconds')


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(CHUNK)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def read_at(path: str, off: int, length: int) -> bytes:
    with open(path, 'rb') as f:
        f.seek(off)
        return f.read(length)


def validate_bns_toc(iso_path: str, off: int) -> dict:
    """Validate the embedded BNS header + 2002-entry TOC at ISO offset `off`."""
    with open(iso_path, 'rb') as f:
        f.seek(off)
        head = f.read(0x4000)
    res = {'offset': off, 'offset_hex': hex(off), 'ok': False, 'errors': []}
    if len(head) < 0x4000:
        res['errors'].append(f'short read at candidate: {len(head)} bytes')
        return res
    if head[:12] != BNS_HEADER:
        res['errors'].append('header mismatch')
        return res
    magic, count, block = struct.unpack('>III', head[:12])
    res['header_hex'] = head[:12].hex()
    res['header_u32'] = [hex(magic), count, block]
    if count != TOC_COUNT:
        res['errors'].append(f'TOC count {count} != {TOC_COUNT}')
    if block != TOC_BLOCK:
        res['errors'].append(f'block size {block:#x} != {TOC_BLOCK:#x}')
    if any(head[12:0x10]):
        res['errors'].append('header reserved bytes 0x0c..0x10 not zero')
    entries = []
    prev_start = -1
    prev_end = -1
    contiguous_blocks = True
    for i in range(TOC_COUNT):
        b, sz = struct.unpack('>II', head[TOC_OFFSET + i * 8:TOC_OFFSET + (i + 1) * 8])
        start = b * block
        entries.append((b, sz, start))
        if i == 0 and (b, sz) != TOC_FIRST:
            res['errors'].append(f'first TOC entry {(b, hex(sz))} != {TOC_FIRST}')
        if i == TOC_COUNT - 1 and (b, sz) != TOC_LAST:
            res['errors'].append(f'last TOC entry {(b, hex(sz))} != {TOC_LAST}')
        if start < 0x4000:
            res['errors'].append(f'entry {i} start {start:#x} < data area 0x4000')
        if i > 0:
            if start <= prev_start:
                res['errors'].append(f'entry {i} start not increasing')
            if start < prev_end:
                res['errors'].append(f'entry {i} overlaps previous (start {start:#x} < prev_end {prev_end:#x})')
            if b != entries[i - 1][0] + ((entries[i - 1][1] + block - 1) // block):
                contiguous_blocks = False
        if sz == 0:
            res['errors'].append(f'entry {i} size 0')
        if start + sz > BNS_SIZE:
            res['errors'].append(f'entry {i} end {start + sz:#x} beyond BNS size {BNS_SIZE:#x}')
        prev_start = start
        prev_end = start + sz
    toc_end = TOC_OFFSET + TOC_COUNT * 8
    if any(head[toc_end:0x4000]):
        res['errors'].append('TOC padding 0x3EA0..0x4000 not zero')
    res.update({
        'toc_count': count,
        'toc_block_size': block,
        'toc_first': {'block': entries[0][0], 'offset_hex': hex(entries[0][2]), 'size_hex': hex(entries[0][1])},
        'toc_last': {'block': entries[-1][0], 'offset_hex': hex(entries[-1][2]), 'size_hex': hex(entries[-1][1])},
        'toc_last_end_hex': hex(entries[-1][2] + entries[-1][1]),
        'toc_contiguous_0x800_blocks': contiguous_blocks,
        'toc_overlaps': 0,
        'toc_coverage_bytes': sum(e[1] for e in entries),
        'data_start_hex': hex(entries[0][2]),
        'aligned_0x800': off % 0x800 == 0,
        'aligned_0x8000': off % 0x8000 == 0,
        'bns_size': BNS_SIZE,
        'bns_end': off + BNS_SIZE,
        'bns_end_hex': hex(off + BNS_SIZE),
    })
    res['ok'] = len(res['errors']) == 0
    return res


def find_bns(iso_path: str, verbose: bool = True) -> dict:
    """Scan the ISO for the BNS header; return validated candidates."""
    t0 = time.time()
    iso_size = os.path.getsize(iso_path)
    hits = []
    pos = 0
    bytes_read = 0
    tail = b''
    with open(iso_path, 'rb') as f:
        while True:
            b = f.read(CHUNK)
            if not b:
                break
            data = tail + b
            base = pos - len(tail)
            i = 0
            while True:
                j = data.find(BNS_HEADER, i)
                if j < 0:
                    break
                off = base + j
                if off + 0x4000 <= iso_size:
                    v = validate_bns_toc(iso_path, off)
                    hits.append(v)
                    if verbose:
                        print(f'  header hit at {off:#x} -> toc_ok={v["ok"]} errors={v["errors"][:2]}', flush=True)
                i = j + 1
            tail = data[-(len(BNS_HEADER) - 1):] if len(data) >= len(BNS_HEADER) - 1 else data
            pos += len(b)
            bytes_read += len(b)
            if len(hits) == 1 and hits[0]['ok']:
                break  # validated; no need to scan the rest
    return {
        'iso': iso_path,
        'iso_size': iso_size,
        'scan_bytes_read': bytes_read,
        'scan_elapsed_s': round(time.time() - t0, 2),
        'candidates': hits,
    }


def copy_iso(src: str, dst: str, expected_size: int) -> dict:
    """Copy src -> dst with a temp file; hash source while copying."""
    t0 = time.time()
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + '.partial'
    if os.path.exists(tmp):
        os.remove(tmp)
    h = hashlib.sha256()
    n = 0
    last_report = 0
    with open(src, 'rb') as fi, open(tmp, 'wb') as fo:
        while True:
            b = fi.read(CHUNK)
            if not b:
                break
            fo.write(b)
            h.update(b)
            n += len(b)
            if n - last_report >= (1 << 30):
                last_report = n
                print(f'  copy: {n / (1 << 30):.1f} GiB ...', flush=True)
        fo.flush()
        os.fsync(fo.fileno())
    os.replace(tmp, dst)
    return {
        'src': src, 'dst': dst, 'bytes': n, 'expected_size': expected_size,
        'size_ok': n == expected_size,
        'source_sha256': h.hexdigest(),
        'dest_size': os.path.getsize(dst),
        'elapsed_s': round(time.time() - t0, 2),
    }


def apply_patch(path: str, abs_off: int, old: bytes, new: bytes) -> dict:
    with open(path, 'r+b') as f:
        f.seek(abs_off)
        before = f.read(len(old))
        if before != old:
            raise RuntimeError(f'pre-patch bytes at {abs_off:#x} are {before.hex()}, expected {old.hex()}')
        f.seek(abs_off)
        f.write(new)
        f.flush()
        os.fsync(f.fileno())
        f.seek(abs_off)
        after = f.read(len(new))
    return {'abs_offset': abs_off, 'abs_offset_hex': hex(abs_off), 'before_hex': before.hex(),
            'after_hex': after.hex(), 'ok': after == new}


def diff_bns_and_poc(orig_bns: str, poc: str) -> dict:
    """Stream-compare original BNS vs eqlen_poc: hashes + every differing byte."""
    t0 = time.time()
    h_orig = hashlib.sha256()
    h_poc = hashlib.sha256()
    diffs = []
    pos = 0
    with open(orig_bns, 'rb') as fa, open(poc, 'rb') as fb:
        while True:
            a = fa.read(CHUNK)
            b = fb.read(CHUNK)
            if not a and not b:
                break
            if len(a) != len(b):
                raise RuntimeError(f'BNS size mismatch at {pos:#x}: {len(a)} vs {len(b)}')
            h_orig.update(a)
            h_poc.update(b)
            if a != b:
                for i in range(len(a)):
                    if a[i] != b[i]:
                        diffs.append({'rel_offset': pos + i, 'rel_offset_hex': hex(pos + i),
                                      'orig_hex': f'{a[i]:02x}', 'poc_hex': f'{b[i]:02x}'})
            pos += len(b)
    return {
        'bytes_compared': pos,
        'orig_bns_sha256': h_orig.hexdigest(),
        'eqlen_poc_sha256': h_poc.hexdigest(),
        'diff_byte_count': len(diffs),
        'diff_bytes': diffs,
        'elapsed_s': round(time.time() - t0, 2),
    }


def dual_stream_verify(original: str, patched: str, bns_off: int, bns_size: int) -> dict:
    """Stream-compare original vs patched ISO; collect every differing byte.

    Also computes: full SHA-256 of patched ISO, SHA-256 of the BNS region in
    both files (used to prove the embedded region equals the known original BNS
    hash and the eqlen_poc hash).
    """
    t0 = time.time()
    h_patched = hashlib.sha256()
    h_orig_region = hashlib.sha256()
    h_patch_region = hashlib.sha256()
    diffs = []
    pos = 0
    last_report = 0
    with open(original, 'rb') as fa, open(patched, 'rb') as fb:
        while True:
            a = fa.read(CHUNK)
            b = fb.read(CHUNK)
            if not a and not b:
                break
            if len(a) != len(b):
                raise RuntimeError(f'size mismatch at {pos:#x}: {len(a)} vs {len(b)}')
            h_patched.update(b)
            lo = max(pos, bns_off)
            hi = min(pos + len(b), bns_off + bns_size)
            if hi > lo:
                h_orig_region.update(a[lo - pos:hi - pos])
                h_patch_region.update(b[lo - pos:hi - pos])
            if a != b:
                for i in range(len(a)):
                    if a[i] != b[i]:
                        diffs.append({'offset': pos + i, 'offset_hex': hex(pos + i),
                                      'orig_hex': f'{a[i]:02x}', 'patched_hex': f'{b[i]:02x}'})
            pos += len(b)
            if pos - last_report >= (1 << 30):
                last_report = pos
                print(f'  compare: {pos / (1 << 30):.1f} GiB ...', flush=True)
    return {
        'bytes_compared': pos,
        'patched_iso_sha256': h_patched.hexdigest(),
        'orig_bns_region_sha256': h_orig_region.hexdigest(),
        'patched_bns_region_sha256': h_patch_region.hexdigest(),
        'diff_byte_count': len(diffs),
        'diff_bytes': diffs,
        'elapsed_s': round(time.time() - t0, 2),
    }


def expected_iso_diffs_from_bns_diff(bns_off: int, rel_off: int, bns_diffs: list[dict]) -> list[dict]:
    """Map BNS-vs-PoC differing bytes into ISO offsets (relative to the 6-byte window)."""
    out = []
    for d in bns_diffs:
        idx = d['rel_offset'] - rel_off
        out.append({'offset': bns_off + d['rel_offset'],
                    'offset_hex': hex(bns_off + d['rel_offset']),
                    'orig_hex': d['orig_hex'], 'patched_hex': d['poc_hex'],
                    'window_index': idx})
    return out


def check_bns_vs_poc(meta: dict, bns_off: int, rel_off: int, poc_meta: dict) -> bool:
    """Validate BNS-vs-PoC diff lies inside the 6-byte window and matches the expected window."""
    bns_diffs = poc_meta['diff_bytes']
    window_ok = True
    in_window = all(rel_off <= d['rel_offset'] < rel_off + len(PATCH_OLD) for d in bns_diffs)
    if not in_window or not bns_diffs:
        window_ok = False
    if in_window:
        for d in bns_diffs:
            idx = d['rel_offset'] - rel_off
            if d['orig_hex'] != f'{PATCH_OLD[idx]:02x}' or d['poc_hex'] != f'{PATCH_NEW[idx]:02x}':
                window_ok = False
    expected = expected_iso_diffs_from_bns_diff(bns_off, rel_off, bns_diffs)
    meta['bns_vs_poc'] = {
        'diff_byte_count': len(bns_diffs),
        'diff_bytes': bns_diffs,
        'all_diffs_inside_6byte_window': in_window,
        'window_start_rel_offset': rel_off,
        'window_start_rel_offset_hex': hex(rel_off),
        'window_start_iso_offset': bns_off + rel_off,
        'window_start_iso_offset_hex': hex(bns_off + rel_off),
        'window_old_hex': PATCH_OLD.hex(),
        'window_new_hex': PATCH_NEW.hex(),
        'window_ok': window_ok,
        'expected_iso_diffs': expected,
    }
    return window_ok


def emit(meta: dict, outdir: str, tag: str) -> str:
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, f'{tag}.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    return path


def task_offset_check(iso: str, bns_off: int, rel_off: int) -> dict:
    """Compare the task-stated offset 0x210950 with the actual PoC offset."""
    tbytes = read_at(iso, bns_off + TASK_STATED_REL_OFFSET, len(PATCH_OLD))
    abytes = read_at(iso, bns_off + rel_off, len(PATCH_OLD))
    return {
        'task_stated_rel_offset': TASK_STATED_REL_OFFSET,
        'task_stated_rel_offset_hex': hex(TASK_STATED_REL_OFFSET),
        'task_stated_iso_offset': bns_off + TASK_STATED_REL_OFFSET,
        'task_stated_iso_offset_hex': hex(bns_off + TASK_STATED_REL_OFFSET),
        'bytes_at_task_stated_offset_hex': tbytes.hex(),
        'bytes_at_task_stated_offset_cp932': tbytes.decode('cp932', 'replace'),
        'task_stated_offset_matches_old_window': tbytes == PATCH_OLD,
        'actual_rel_offset': rel_off,
        'actual_rel_offset_hex': hex(rel_off),
        'actual_iso_offset': bns_off + rel_off,
        'actual_iso_offset_hex': hex(bns_off + rel_off),
        'bytes_at_actual_offset_hex': abytes.hex(),
        'bytes_at_actual_offset_cp932': abytes.decode('cp932', 'replace'),
        'actual_offset_matches_old_window': abytes == PATCH_OLD,
        'note': ('Task text / archive_structure.md cite BNS 0x210950, but that offset holds '
                 '90 ED 82 A2 82 CD ("戦いは"); the real eqlen PoC (repack_poc.json '
                 'patch_abs_offset=2165168 and BNS-vs-eqlen_poc byte diff) patches BNS 0x2109B0.'
                 if rel_off == PATCH_REL_OFFSET else 'using caller-supplied --patch-rel-offset'),
    }


def cmd_locate(args) -> int:
    iso = os.path.abspath(args.iso)
    print(f'[locate] ISO: {iso} ({os.path.getsize(iso)} bytes)')
    scan = find_bns(iso)
    ok_cands = [c for c in scan['candidates'] if c['ok']]
    meta = {'stage': 'locate', 'generated_at': now_iso(), **scan}
    if not ok_cands:
        print('[locate] FAILED: no valid embedded BNS header/TOC found')
        emit(meta, args.outdir, args.tag)
        return 1
    cand = ok_cands[0]
    off = cand['offset']
    print(f'[locate] BNS candidate offset = {off} ({off:#x}), {cand["toc_count"]} TOC entries, '
          f'first={cand["toc_first"]}, last={cand["toc_last"]}')
    print(f'[locate] scanning read {scan["scan_bytes_read"] / (1 << 30):.2f} GiB in {scan["scan_elapsed_s"]}s')
    t0 = time.time()
    region_sha = hashlib.sha256()
    with open(iso, 'rb') as f:
        f.seek(off)
        left = BNS_SIZE
        while left > 0:
            b = f.read(min(CHUNK, left))
            if not b:
                break
            region_sha.update(b)
            left -= len(b)
    region_sha = region_sha.hexdigest()
    meta['bns_region_sha256'] = region_sha
    meta['bns_region_hash_elapsed_s'] = round(time.time() - t0, 2)
    meta['bns_region_matches_original_bns'] = region_sha == ORIGINAL_BNS_SHA256
    meta['bns_offset'] = off
    meta['bns_offset_hex'] = hex(off)
    meta['patch_rel_offset_hex'] = hex(PATCH_REL_OFFSET)
    meta['patch_iso_offset_hex'] = hex(off + PATCH_REL_OFFSET)
    meta['task_offset_check'] = task_offset_check(iso, off, PATCH_REL_OFFSET)
    print(f'[locate] BNS region SHA-256 = {region_sha}')
    print(f'[locate]   matches expected original BNS hash: {meta["bns_region_matches_original_bns"]}')
    tc = meta['task_offset_check']
    print(f'[locate] task-stated offset {tc["task_stated_rel_offset_hex"]} -> bytes {tc["bytes_at_task_stated_offset_hex"]} '
          f'({tc["bytes_at_task_stated_offset_cp932"]!r}); matches old window: {tc["task_stated_offset_matches_old_window"]}')
    print(f'[locate] actual PoC offset  {tc["actual_rel_offset_hex"]} -> bytes {tc["bytes_at_actual_offset_hex"]} '
          f'({tc["bytes_at_actual_offset_cp932"]!r}); matches old window: {tc["actual_offset_matches_old_window"]}')
    print(f'[locate] actual patch ISO offset = {tc["actual_iso_offset_hex"]} (BNS {PATCH_REL_OFFSET:#x})')
    if not meta['bns_region_matches_original_bns']:
        print('[locate] FAILED: embedded BNS region hash mismatch')
        emit(meta, args.outdir, args.tag)
        return 1
    meta['ok'] = True
    path = emit(meta, args.outdir, args.tag)
    print(f'[locate] metadata: {path}')
    return 0


def cmd_prepare(args) -> int:
    iso = os.path.abspath(args.iso)
    copy = os.path.abspath(args.copy)
    poc = os.path.abspath(args.eqlen_poc)
    rel_off = args.patch_rel_offset
    meta = {'stage': 'prepare', 'generated_at': now_iso(), 'iso': iso,
            'iso_size': os.path.getsize(iso), 'copy_path': copy, 'eqlen_poc': poc,
            'expected': {'iso_sha256': ORIGINAL_ISO_SHA256, 'bns_sha256': ORIGINAL_BNS_SHA256,
                         'bns_size': BNS_SIZE, 'patch_rel_offset': hex(PATCH_REL_OFFSET),
                         'task_stated_rel_offset': hex(TASK_STATED_REL_OFFSET),
                         'patch_old': PATCH_OLD.hex(), 'patch_new': PATCH_NEW.hex()}}
    orig_stat0 = os.stat(iso)
    print(f'[prepare] ISO: {iso} ({meta["iso_size"]} bytes)')

    # 1) locate
    print('[prepare] stage 1/5: locate embedded BNS + validate TOC')
    scan = find_bns(iso)
    ok_cands = [c for c in scan['candidates'] if c['ok']]
    meta['locate'] = scan
    if not ok_cands:
        print('[prepare] FAILED: no valid embedded BNS')
        emit(meta, args.outdir, args.tag)
        return 1
    cand = ok_cands[0]
    bns_off = cand['offset']
    patch_iso_off = bns_off + rel_off
    meta['bns_offset'] = bns_off
    meta['bns_offset_hex'] = hex(bns_off)
    meta['patch_rel_offset'] = rel_off
    meta['patch_rel_offset_hex'] = hex(rel_off)
    meta['patch_iso_offset'] = patch_iso_off
    meta['patch_iso_offset_hex'] = hex(patch_iso_off)
    meta['task_offset_check'] = task_offset_check(iso, bns_off, rel_off)
    tc = meta['task_offset_check']
    print(f'[prepare]   BNS offset={bns_off} ({bns_off:#x}); patch window ISO offset={patch_iso_off:#x} '
          f'(BNS {rel_off:#x})')
    print(f'[prepare]   task-stated BNS offset {tc["task_stated_rel_offset_hex"]} holds '
          f'{tc["bytes_at_task_stated_offset_hex"]} ({tc["bytes_at_task_stated_offset_cp932"]!r}) '
          f'-> matches old window: {tc["task_stated_offset_matches_old_window"]}')
    if not tc['actual_offset_matches_old_window']:
        print(f'[prepare] FAILED: bytes at actual offset {rel_off:#x} are '
              f'{tc["bytes_at_actual_offset_hex"]}, expected {PATCH_OLD.hex()}')
        emit(meta, args.outdir, args.tag)
        return 1

    # 2) copy (or reuse verified existing copy)
    print('[prepare] stage 2/5: copy ISO -> workspace')
    if os.path.exists(copy):
        if not args.overwrite:
            existing = os.path.getsize(copy)
            if existing == meta['iso_size']:
                h = sha256_file(copy)
                if h == ORIGINAL_ISO_SHA256:
                    meta['copy'] = {'reused': True, 'dst': copy, 'bytes': existing,
                                    'dest_sha256': h, 'size_ok': True, 'source_sha256': ORIGINAL_ISO_SHA256}
                    print(f'[prepare]   reusing pristine existing copy ({existing} bytes, sha256 matches original)')
                else:
                    print(f'[prepare]   existing copy differs from original ISO ({h}); pass --overwrite to rebuild')
                    emit(meta, args.outdir, args.tag)
                    return 1
            else:
                print(f'[prepare]   existing copy has wrong size ({existing}); pass --overwrite to rebuild')
                emit(meta, args.outdir, args.tag)
                return 1
        else:
            os.remove(copy)
    if 'copy' not in meta:
        cp = copy_iso(iso, copy, meta['iso_size'])
        cp['reused'] = False
        cp['source_hash_matches_expected'] = cp['source_sha256'] == ORIGINAL_ISO_SHA256
        meta['copy'] = cp
        print(f'[prepare]   copied {cp["bytes"]} bytes in {cp["elapsed_s"]}s; src sha256={cp["source_sha256"]}')
        print(f'[prepare]   source hash matches expected original ISO: {cp["source_hash_matches_expected"]}')
        if not cp['size_ok'] or not cp['source_hash_matches_expected']:
            print('[prepare] FAILED: copy/source verification failed')
            emit(meta, args.outdir, args.tag)
            return 1

    # 3) pre-patch checks: old bytes in copy; original BNS vs eqlen_poc byte diff
    print('[prepare] stage 3/5: pre-patch checks (old bytes, original BNS vs eqlen_poc byte diff)')
    pre = read_at(copy, patch_iso_off, len(PATCH_OLD))
    meta['pre_patch_bytes_at_target'] = pre.hex()
    print(f'[prepare]   copy bytes at {patch_iso_off:#x} = {pre.hex()} (expect {PATCH_OLD.hex()})')
    if pre != PATCH_OLD:
        print('[prepare] FAILED: unexpected bytes at patch offset in copy')
        emit(meta, args.outdir, args.tag)
        return 1
    if not os.path.isfile(poc):
        print(f'[prepare] FAILED: eqlen_poc not found: {poc}')
        emit(meta, args.outdir, args.tag)
        return 1
    if not os.path.isfile(ORIGINAL_BNS):
        print(f'[prepare] FAILED: original BNS not found: {ORIGINAL_BNS}')
        emit(meta, args.outdir, args.tag)
        return 1
    print(f'[prepare]   diffing original BNS vs eqlen_poc ({BNS_SIZE} bytes each) ...')
    dp = diff_bns_and_poc(ORIGINAL_BNS, poc)
    meta['bns_vs_poc'] = dp
    meta['original_bns'] = {'path': ORIGINAL_BNS, 'size': os.path.getsize(ORIGINAL_BNS),
                            'sha256': dp['orig_bns_sha256'],
                            'matches_expected': dp['orig_bns_sha256'] == ORIGINAL_BNS_SHA256}
    meta['eqlen_poc'] = {'path': poc, 'size': os.path.getsize(poc), 'sha256': dp['eqlen_poc_sha256'],
                         'size_matches_bns': os.path.getsize(poc) == BNS_SIZE}
    print(f'[prepare]   original BNS sha256={dp["orig_bns_sha256"]} matches={meta["original_bns"]["matches_expected"]}')
    print(f'[prepare]   eqlen_poc sha256={dp["eqlen_poc_sha256"]} size={os.path.getsize(poc)}')
    print(f'[prepare]   BNS vs PoC differing bytes: {dp["diff_byte_count"]} -> {dp["diff_bytes"]} ({dp["elapsed_s"]}s)')
    window_ok = check_bns_vs_poc(meta, bns_off, rel_off, dp)
    meta['bns_vs_poc'].update({'all_diffs_inside_6byte_window': meta['bns_vs_poc']['all_diffs_inside_6byte_window'],
                               'window_ok': window_ok})
    if not meta['original_bns']['matches_expected'] or not meta['eqlen_poc']['size_matches_bns']:
        print('[prepare] FAILED: original BNS hash or eqlen_poc size mismatch')
        emit(meta, args.outdir, args.tag)
        return 1
    if not window_ok:
        print('[prepare] FAILED: BNS-vs-eqlen_poc diff does not match the expected 6-byte window')
        emit(meta, args.outdir, args.tag)
        return 1

    # 4) apply the 6-byte window patch to the copy
    print('[prepare] stage 4/5: apply 6-byte eqlen window patch to ISO copy')
    patch = apply_patch(copy, patch_iso_off, PATCH_OLD, PATCH_NEW)
    meta['patch'] = patch
    print(f'[prepare]   patch at {patch_iso_off:#x}: {patch["before_hex"]} -> {patch["after_hex"]} ok={patch["ok"]}')
    if not patch['ok']:
        print('[prepare] FAILED: patch read-back mismatch')
        emit(meta, args.outdir, args.tag)
        return 1

    # 5) post-patch full verification: stream compare + hashes
    print('[prepare] stage 5/5: full ISO stream compare + hashes (reads ~15.8 GiB)')
    dv = dual_stream_verify(iso, copy, bns_off, BNS_SIZE)
    meta['verify'] = dv
    dv['orig_region_matches_original_bns'] = dv['orig_bns_region_sha256'] == ORIGINAL_BNS_SHA256
    dv['patched_region_matches_eqlen_poc'] = dv['patched_bns_region_sha256'] == dp['eqlen_poc_sha256']
    expected_iso_diffs = meta['bns_vs_poc']['expected_iso_diffs']
    actual_norm = [{'offset': d['offset'], 'offset_hex': d['offset_hex'],
                    'orig_hex': d['orig_hex'], 'patched_hex': d['patched_hex']} for d in dv['diff_bytes']]
    expected_norm = [{'offset': d['offset'], 'offset_hex': d['offset_hex'],
                      'orig_hex': d['orig_hex'], 'patched_hex': d['patched_hex']} for d in expected_iso_diffs]
    dv['expected_iso_diff_bytes'] = expected_norm
    dv['diff_matches_expected'] = actual_norm == expected_norm
    print(f'[prepare]   bytes compared: {dv["bytes_compared"]} in {dv["elapsed_s"]}s')
    print(f'[prepare]   patched ISO full sha256: {dv["patched_iso_sha256"]}')
    print(f'[prepare]   original BNS region sha256: {dv["orig_bns_region_sha256"]} '
          f'== expected: {dv["orig_region_matches_original_bns"]}')
    print(f'[prepare]   patched BNS region sha256: {dv["patched_bns_region_sha256"]} '
          f'== eqlen_poc: {dv["patched_region_matches_eqlen_poc"]}')
    print(f'[prepare]   differing bytes (ISO vs original): {dv["diff_byte_count"]} -> {dv["diff_bytes"]}')
    print(f'[prepare]   matches BNS-vs-PoC diff mapped to ISO: {dv["diff_matches_expected"]}')

    orig_stat1 = os.stat(iso)
    meta['original_iso_untouched'] = {
        'size_before': orig_stat0.st_size, 'size_after': orig_stat1.st_size,
        'mtime_before': orig_stat0.st_mtime, 'mtime_after': orig_stat1.st_mtime,
        'size_unchanged': orig_stat0.st_size == orig_stat1.st_size,
        'mtime_unchanged': orig_stat0.st_mtime == orig_stat1.st_mtime,
    }
    ok = (patch['ok'] and dv['diff_matches_expected']
          and dv['orig_region_matches_original_bns'] and dv['patched_region_matches_eqlen_poc']
          and meta['original_iso_untouched']['size_unchanged'] and meta['original_iso_untouched']['mtime_unchanged'])
    meta['ok'] = ok
    meta['finished_at'] = now_iso()
    path = emit(meta, args.outdir, args.tag)
    print(f'[prepare] metadata: {path}')
    print(f'[prepare] RESULT: {"PASS" if ok else "FAIL"}')
    return 0 if ok else 1


def cmd_verify(args) -> int:
    iso = os.path.abspath(args.iso)
    copy = os.path.abspath(args.copy)
    poc = os.path.abspath(args.eqlen_poc)
    rel_off = args.patch_rel_offset
    print(f'[verify] ISO={iso} copy={copy}')
    scan = find_bns(iso)
    ok_cands = [c for c in scan['candidates'] if c['ok']]
    if not ok_cands:
        print('[verify] FAILED: no valid embedded BNS in original ISO')
        return 1
    bns_off = ok_cands[0]['offset']
    patch_iso_off = bns_off + rel_off
    print(f'[verify] BNS offset={bns_off} ({bns_off:#x}); patch window ISO offset={patch_iso_off:#x}')
    if not os.path.isfile(copy):
        print('[verify] FAILED: copy not found')
        return 1
    meta = {'stage': 'verify', 'generated_at': now_iso(), 'iso': iso, 'copy': copy,
            'bns_offset': bns_off, 'bns_offset_hex': hex(bns_off),
            'patch_rel_offset': rel_off, 'patch_rel_offset_hex': hex(rel_off),
            'patch_iso_offset': patch_iso_off, 'patch_iso_offset_hex': hex(patch_iso_off)}
    meta['task_offset_check'] = task_offset_check(iso, bns_off, rel_off)
    if not os.path.isfile(poc):
        print(f'[verify] FAILED: eqlen_poc not found: {poc}')
        return 1
    dp = diff_bns_and_poc(ORIGINAL_BNS, poc)
    meta['bns_vs_poc'] = dp
    meta['original_bns'] = {'path': ORIGINAL_BNS, 'size': os.path.getsize(ORIGINAL_BNS),
                            'sha256': dp['orig_bns_sha256'],
                            'matches_expected': dp['orig_bns_sha256'] == ORIGINAL_BNS_SHA256}
    meta['eqlen_poc'] = {'path': poc, 'size': os.path.getsize(poc), 'sha256': dp['eqlen_poc_sha256'],
                         'size_matches_bns': os.path.getsize(poc) == BNS_SIZE}
    window_ok = check_bns_vs_poc(meta, bns_off, rel_off, dp)
    dv = dual_stream_verify(iso, copy, bns_off, BNS_SIZE)
    meta['verify'] = dv
    dv['orig_region_matches_original_bns'] = dv['orig_bns_region_sha256'] == ORIGINAL_BNS_SHA256
    dv['patched_region_matches_eqlen_poc'] = dv['patched_bns_region_sha256'] == dp['eqlen_poc_sha256']
    expected_norm = [{'offset': d['offset'], 'offset_hex': d['offset_hex'],
                      'orig_hex': d['orig_hex'], 'patched_hex': d['patched_hex']}
                     for d in meta['bns_vs_poc']['expected_iso_diffs']]
    actual_norm = [{'offset': d['offset'], 'offset_hex': d['offset_hex'],
                    'orig_hex': d['orig_hex'], 'patched_hex': d['patched_hex']} for d in dv['diff_bytes']]
    dv['expected_iso_diff_bytes'] = expected_norm
    dv['diff_matches_expected'] = actual_norm == expected_norm
    meta['ok'] = (window_ok and meta['original_bns']['matches_expected'] and meta['eqlen_poc']['size_matches_bns']
                  and dv['diff_matches_expected'] and dv['orig_region_matches_original_bns']
                  and dv['patched_region_matches_eqlen_poc'])
    path = emit(meta, args.outdir, args.tag)
    print(f'[verify] patched ISO sha256={dv["patched_iso_sha256"]}')
    print(f'[verify] diff bytes={dv["diff_byte_count"]} -> {dv["diff_bytes"]} match_expected={dv["diff_matches_expected"]}')
    print(f'[verify] metadata: {path}')
    print(f'[verify] RESULT: {"PASS" if meta["ok"] else "FAIL"}')
    return 0 if meta['ok'] else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)

    p_loc = sub.add_parser('locate', help='locate and validate embedded BNS in the ISO')
    p_loc.add_argument('--iso', default=ORIGINAL_ISO)
    p_loc.add_argument('--outdir', default=LOGDIR_DEFAULT)
    p_loc.add_argument('--tag', default='bns_iso_locate')
    p_loc.set_defaults(func=cmd_locate)

    p_prep = sub.add_parser('prepare', help='copy ISO, apply 6-byte eqlen window patch, verify')
    p_prep.add_argument('--iso', default=ORIGINAL_ISO)
    p_prep.add_argument('--copy', default=COPY_DEFAULT)
    p_prep.add_argument('--eqlen-poc', default=EQLEN_POC)
    p_prep.add_argument('--patch-rel-offset', type=lambda s: int(s, 0), default=PATCH_REL_OFFSET,
                        help='BNS-relative start of the 6-byte window (default 0x2109B0 = actual PoC offset)')
    p_prep.add_argument('--outdir', default=LOGDIR_DEFAULT)
    p_prep.add_argument('--tag', default='bns_iso_poc')
    p_prep.add_argument('--overwrite', action='store_true', help='rebuild an existing copy')
    p_prep.set_defaults(func=cmd_prepare)

    p_ver = sub.add_parser('verify', help='re-verify an existing patched copy')
    p_ver.add_argument('--iso', default=ORIGINAL_ISO)
    p_ver.add_argument('--copy', default=COPY_DEFAULT)
    p_ver.add_argument('--eqlen-poc', default=EQLEN_POC)
    p_ver.add_argument('--patch-rel-offset', type=lambda s: int(s, 0), default=PATCH_REL_OFFSET)
    p_ver.add_argument('--outdir', default=LOGDIR_DEFAULT)
    p_ver.add_argument('--tag', default='bns_iso_poc_verify')
    p_ver.set_defaults(func=cmd_verify)

    args = ap.parse_args()
    return args.func(args)


if __name__ == '__main__':
    raise SystemExit(main())
