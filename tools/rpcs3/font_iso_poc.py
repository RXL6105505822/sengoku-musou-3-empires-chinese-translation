#!/usr/bin/env python3
"""R2 P0-3 helper: write the 12-glyph carrier font atlas PoC (`entry12_poc.bin`)
back into BNS entry 12 inside a fresh ISO copy (in place, same size).

Facts (verified):
  * BNS embedded in the original ISO at ISO offset 0x187F3800 (410,990,592).
  * BNS entry 12: block-offset 0x217800 (=> BNS offset 0x217800, size 0x41006c = 4,259,948 B).
    => ISO offset = 0x187F3800 + 0x217800 = 0x18A0B000.
  * `work/font/poc/entry12_poc.bin` is exactly 4,259,948 B and equals the original entry 12
    except 5,814 bytes inside page3 (0x300000-0x400000 of the entry); PoC pages 0,1,2,4 are
    byte-identical to the original.
  * The original ISO is read-only; this script only writes a workspace copy.

Subcommands:
  prepare   copy original ISO -> work/test_iso/sm3e_font_poc.iso, inject entry12 PoC, verify
  verify    re-verify an existing copy against original ISO (full streaming diff)
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import struct
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ORIGINAL_ISO = r'<SM3E_FILES>/<path> Musou 3 - Empires (Japan Asia)\Sengoku Musou 3 - Empires (Japan, Asia).iso'
COPY_ISO = os.path.join(ROOT, 'work', 'test_iso', 'sm3e_font_poc.iso')
POC_BIN = os.path.join(ROOT, 'work', 'font', 'poc', 'entry12_poc.bin')
BNS_ISO_OFFSET = 0x187F3800
BNS_ENTRY12_OFFSET = 0x217800
BNS_ENTRY12_SIZE = 0x41006C
ISO_ENTRY12_OFFSET = BNS_ISO_OFFSET + BNS_ENTRY12_OFFSET
ORIGINAL_ISO_SHA256 = 'a209863462c1db79ffc378fe2d42307153ae7ab0341cf23ea7a57faaddc455b7'
ORIGINAL_BNS_ENTRY12_SHA256 = '4076807174afd2f319242212442cb1d1343f53c646c02024a579e1870a87370c'
POC_SHA256 = '6203f9497c96b369a5190bcf763636419668b2b6d0b38e0448b390e45e7a4d0c'
CHUNK = 16 * 1024 * 1024

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass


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


def copy_with_patch(src, dst, poc_bytes):
    """Stream-copy src -> dst and inject poc_bytes at ISO_ENTRY12_OFFSET."""
    total = os.path.getsize(src)
    h_src = hashlib.sha256()
    h_dst = hashlib.sha256()
    copied = 0
    patched = 0
    t0 = time.time()
    with open(src, 'rb') as fi, open(dst, 'wb') as fo:
        while True:
            b = fi.read(CHUNK)
            if not b:
                break
            h_src.update(b)
            start = copied
            end = copied + len(b)
            # patch window overlap
            p0 = max(start, ISO_ENTRY12_OFFSET)
            p1 = min(end, ISO_ENTRY12_OFFSET + len(poc_bytes))
            if p0 < p1:
                ba = bytearray(b)
                ba[p0 - start:p1 - start] = poc_bytes[p0 - ISO_ENTRY12_OFFSET:p1 - ISO_ENTRY12_OFFSET]
                patched += p1 - p0
                b = bytes(ba)
            h_dst.update(b)
            fo.write(b)
            copied += len(b)
            if copied % (512 * 1024 * 1024) < CHUNK:
                print(f'  copied {copied/1e9:.2f}/{total/1e9:.2f} GB ({time.time()-t0:.1f}s)', flush=True)
    return {
        'bytes_copied': copied, 'size_ok': copied == total,
        'src_sha256': h_src.hexdigest(), 'dst_sha256': h_dst.hexdigest(),
        'patched_bytes': patched, 'elapsed_s': round(time.time() - t0, 2),
    }


def stream_diff(a_path, b_path, b_start=0, b_end=None):
    """Compare two equal-size files; return diff count + positions (within optional range)."""
    total = os.path.getsize(a_path)
    assert os.path.getsize(b_path) == total
    diffs = []
    n = 0
    pos = 0
    t0 = time.time()
    with open(a_path, 'rb') as fa, open(b_path, 'rb') as fb:
        while True:
            ra = fa.read(CHUNK)
            rb = fb.read(CHUNK)
            if not ra and not rb:
                break
            if ra != rb:
                for i in range(min(len(ra), len(rb))):
                    if ra[i] != rb[i]:
                        n += 1
                        if len(diffs) < 64:
                            diffs.append({'iso_offset': pos + i, 'orig': f'{ra[i]:02x}', 'patched': f'{rb[i]:02x}'})
            pos += len(ra)
    return {'diff_bytes': n, 'first_diffs': diffs, 'elapsed_s': round(time.time() - t0, 2)}


def expected_entry12_diff():
    with open(os.path.join(ROOT, 'work', 'extracted', 'PS3_GAME', 'USRDIR', 'LINKDATA_PS3.BNS'), 'rb') as f:
        f.seek(BNS_ENTRY12_OFFSET)
        orig = f.read(BNS_ENTRY12_SIZE)
    poc = open(POC_BIN, 'rb').read()
    diffs = [i for i in range(BNS_ENTRY12_SIZE) if orig[i] != poc[i]]
    return {'orig_sha256': hashlib.sha256(orig).hexdigest(), 'poc_sha256': hashlib.sha256(poc).hexdigest(),
            'diff_count': len(diffs), 'diff_min': min(diffs), 'diff_max': max(diffs),
            'diff_in_page3': sum(1 for i in diffs if 0x300000 <= i < 0x400000)}


def verify_copy(tag='font_iso_verify', meta=None):
    entry = expected_entry12_diff()
    src_stat_before = os.stat(ORIGINAL_ISO)
    # 1) entry12 region in copy == poc
    copy_entry_sha = sha256_file(COPY_ISO, ISO_ENTRY12_OFFSET, BNS_ENTRY12_SIZE)
    copy_poc_sha = sha256_file(POC_BIN)
    # 2) full streaming diff
    diff = stream_diff(ORIGINAL_ISO, COPY_ISO)
    # 3) all diffs must be inside entry12 window and equal to expected entry12 diff
    diffs_ok = all(ISO_ENTRY12_OFFSET <= d['iso_offset'] < ISO_ENTRY12_OFFSET + BNS_ENTRY12_SIZE for d in diff['first_diffs'])
    src_stat_after = os.stat(ORIGINAL_ISO)
    out = {
        'tag': tag,
        'original_iso': ORIGINAL_ISO,
        'copy_iso': COPY_ISO,
        'iso_entry12_offset': hex(ISO_ENTRY12_OFFSET),
        'bns_iso_offset': hex(BNS_ISO_OFFSET),
        'bns_entry12_offset': hex(BNS_ENTRY12_OFFSET),
        'entry12_size': BNS_ENTRY12_SIZE,
        'expected_entry12': entry,
        'copy_entry12_sha256': copy_entry_sha,
        'copy_entry12_equals_poc': copy_entry_sha == copy_poc_sha,
        'copy_iso_sha256': sha256_file(COPY_ISO),
        'full_diff_vs_original': diff,
        'all_diffs_inside_entry12': diffs_ok,
        'diff_count_matches_expected': diff['diff_bytes'] == entry['diff_count'],
        'original_size': src_stat_before.st_size,
        'original_size_unchanged': src_stat_before.st_size == src_stat_after.st_size,
        'original_mtime_unchanged': src_stat_before.st_mtime_ns == src_stat_after.st_mtime_ns,
        'finished_at': dt.datetime.now().astimezone().isoformat(timespec='seconds'),
    }
    out['pass'] = bool(out['copy_entry12_equals_poc'] and out['diff_count_matches_expected'] and diffs_ok
                       and out['original_size_unchanged'] and out['original_mtime_unchanged'])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('prepare')
    p.add_argument('--tag', default='font_iso_poc')
    p.add_argument('--overwrite', action='store_true')
    p.add_argument('--outdir', default=os.path.join(ROOT, 'artifacts', 'logs'))
    p = sub.add_parser('verify')
    p.add_argument('--tag', default='font_iso_verify')
    p.add_argument('--outdir', default=os.path.join(ROOT, 'artifacts', 'logs'))
    args = ap.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    if args.cmd == 'prepare':
        if os.path.exists(COPY_ISO) and not args.overwrite:
            print(f'ERROR: {COPY_ISO} exists; pass --overwrite to rebuild', file=sys.stderr)
            return 2
        entry = expected_entry12_diff()
        print('expected entry12:', json.dumps(entry, ensure_ascii=False))
        assert entry['orig_sha256'] == ORIGINAL_BNS_ENTRY12_SHA256, 'original entry12 sha mismatch'
        assert entry['poc_sha256'] == POC_SHA256, 'poc sha mismatch'
        poc = open(POC_BIN, 'rb').read()
        assert len(poc) == BNS_ENTRY12_SIZE
        src_before = os.stat(ORIGINAL_ISO)
        print(f'copying {ORIGINAL_ISO} -> {COPY_ISO} (+entry12 poc) ...', flush=True)
        cp = copy_with_patch(ORIGINAL_ISO, COPY_ISO, poc)
        print('copy:', json.dumps(cp, ensure_ascii=False))
        src_after = os.stat(ORIGINAL_ISO)
        meta = {
            'tag': args.tag,
            'started_at': dt.datetime.now().astimezone().isoformat(timespec='seconds'),
            'original_iso': ORIGINAL_ISO,
            'copy_iso': COPY_ISO,
            'original_iso_sha256_known': ORIGINAL_ISO_SHA256,
            'copy_step': cp,
            'original_size': src_before.st_size,
            'original_size_unchanged': src_before.st_size == src_after.st_size,
            'original_mtime_unchanged': src_before.st_mtime_ns == src_after.st_mtime_ns,
            'source_sha256_matches_known': cp['src_sha256'] == ORIGINAL_ISO_SHA256,
            'expected_entry12': entry,
            'iso_entry12_offset': hex(ISO_ENTRY12_OFFSET),
            'poc_mapping': 'work/font/poc/poc_mapping.json',
        }
        ver = verify_copy(args.tag + '_verify', meta)
        meta['verify'] = ver
        meta['pass'] = bool(cp['size_ok'] and meta['source_sha256_matches_known'] and meta['original_size_unchanged']
                            and meta['original_mtime_unchanged'] and ver['pass'])
        meta['finished_at'] = dt.datetime.now().astimezone().isoformat(timespec='seconds')
        out_json = os.path.join(args.outdir, f'{args.tag}.json')
        with open(out_json, 'w', encoding='utf-8') as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        print('PASS' if meta['pass'] else 'FAIL', 'meta:', out_json)
        print(json.dumps({'diff_bytes': ver['full_diff_vs_original']['diff_bytes'],
                          'copy_iso_sha256': ver['copy_iso_sha256'],
                          'copy_entry12_equals_poc': ver['copy_entry12_equals_poc'],
                          'all_diffs_inside_entry12': ver['all_diffs_inside_entry12'],
                          'original_unchanged': ver['original_size_unchanged'] and ver['original_mtime_unchanged']},
                         ensure_ascii=False, indent=2))
        return 0 if meta['pass'] else 1
    else:
        ver = verify_copy(args.tag, None)
        out_json = os.path.join(args.outdir, f'{args.tag}.json')
        with open(out_json, 'w', encoding='utf-8') as f:
            json.dump(ver, f, ensure_ascii=False, indent=2)
        print('PASS' if ver['pass'] else 'FAIL', 'meta:', out_json)
        print(json.dumps({k: ver[k] for k in ('diff_count_matches_expected', 'all_diffs_inside_entry12',
                                              'copy_entry12_equals_poc', 'copy_iso_sha256')}, ensure_ascii=False, indent=2))
        return 0 if ver['pass'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
