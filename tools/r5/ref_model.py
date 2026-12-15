#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R5: reference-model analysis for EBOOT UI string relocation.

Answers:
  1. Every 4-byte occurrence (all byte offsets, aligned AND unaligned) of old UI
     string VAs (file_off + 0x10000) in EBOOT.elf; how many are inside T1..T6 vs
     elsewhere (other data tables / code).
  2. Interior pointers: 4-byte values into the pool range that do NOT point to a
     string start (e.g. suffix after PUA prefix, name-pair via base+offset).
  3. Non-VA representations: file-offset form (off), rodata-relative (off-0x5bedc0),
     and PPC code immediates (lis/addi/ori pairs) that build a pool VA.
  4. Unreferenced 156 strings: are they reachable via any of the above?
Writes work/r5/ref_model.json (+ prints summary).
"""
from __future__ import annotations
import collections, json, os, re, struct, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EBOOT = os.path.join(ROOT, 'work', 'extracted', 'PS3_GAME', 'USRDIR', 'EBOOT.elf')
INV = os.path.join(ROOT, 'work', 'ui', 'eboot_ui_inventory.jsonl')
OTHER = os.path.join(ROOT, 'work', 'ui', 'eboot_ui_pool_other.jsonl')
OUT = os.path.join(ROOT, 'work', 'r5', 'ref_model.json')

DELTA = 0x10000
POOL_START, POOL_END = 0x5FA430, 0x64A74B
RO_START, RO_END = 0x5BEDC0, 0x64FC98
TABLES = [
    ('T1_tutorial', 0x820EDC, 512),
    ('T2_main_ui', 0x8216F4, 8216),
    ('T3_scenario', 0x829A54, 452),
    ('T4_system', 0x82AD4C, 71),
    ('T5_names', 0x7C0738, 3953),
    ('T6_misc', 0x7C4574, 276),
]
# section-ish ranges (from ELF phdr): PH0 .text/.rodata 0..0x7b75e8, PH1 data 0x7c0000..0x82b0bc
SECT = [(0x0, 0x7B75E8, 'PH0'), (0x7C0000, 0x82B0BC, 'PH1_data'), (0x82B0BC, 0x82E218, 'rodata2')]


def sec_of(off):
    for a, b, n in SECT:
        if a <= off < b:
            return n
    return 'other'


def main():
    d = open(EBOOT, 'rb').read()
    n = len(d)
    rows = [json.loads(l) for l in open(INV, encoding='utf-8') if l.strip()]
    other = [json.loads(l) for l in open(OTHER, encoding='utf-8') if l.strip()]
    starts = {r['offset']: r for r in rows}
    # other pool starts: kanji table entries (stride 8), char tables, number table, ascii
    other_starts = {r['offset']: r for r in other}
    # all known data-start offsets in pool (main + other)
    all_starts = dict(other_starts)
    all_starts.update(starts)
    va_of = {o: o + DELTA for o in all_starts}
    start_by_va = {o + DELTA: o for o in all_starts}

    # table membership: data offset -> (table, index)
    tbl_pos = {}
    for name, addr, cnt in TABLES:
        for i in range(cnt):
            v = struct.unpack_from('>I', d, addr + i * 4)[0]
            tbl_pos.setdefault(addr + i * 4, []).append((name, i))
    # table data ranges
    tbl_ranges = [(addr, addr + cnt * 4, name) for name, addr, cnt in TABLES]

    def in_table(off):
        for a, b, nm in tbl_ranges:
            if a <= off < b:
                return nm
        return None

    # ---- 1) scan all byte offsets for 4-byte VA (BE) ----------------------
    # only values in pool-available range are interesting -> build byte pattern set?
    # 8.5M positions: direct loop is fine (~2-4 s).
    occ = collections.defaultdict(list)  # start file_off -> [pos]
    unaligned_occ = collections.defaultdict(list)
    val_lo, val_hi = POOL_START + DELTA, POOL_END + DELTA
    for i in range(0, n - 3):
        v = (d[i] << 24) | (d[i + 1] << 16) | (d[i + 2] << 8) | d[i + 3]
        if val_lo <= v < val_hi:
            fo = v - DELTA
            if fo in all_starts:
                occ[fo].append(i)
                if i % 4:
                    unaligned_occ[fo].append(i)

    # classify occurrences
    occ_classes = collections.Counter()
    other_positions = []   # aligned/unaligned occurrences outside T1..T6
    for fo, poss in occ.items():
        for p in poss:
            t = in_table(p)
            if t:
                occ_classes[t] += 1
            else:
                occ_classes['outside_tables'] += 1
                other_positions.append((p, fo, sec_of(p)))
    # table entries: all should map to known starts
    table_bad = []
    for name, addr, cnt in TABLES:
        for i in range(cnt):
            v = struct.unpack_from('>I', d, addr + i * 4)[0]
            if v - DELTA not in all_starts:
                table_bad.append((name, i, hex(addr + i * 4), hex(v)))
    # table entries pointing to 'other' pools (kanji/char/number/ascii)
    table_to_other = collections.Counter()
    for name, addr, cnt in TABLES:
        for i in range(cnt):
            v = struct.unpack_from('>I', d, addr + i * 4)[0]
            fo = v - DELTA
            if fo in other_starts and fo not in starts:
                table_to_other[(name, other_starts[fo]['subclass'])] += 1

    # ---- 2) interior pointers: 4-byte values in pool range not at start -----
    interior_all = []
    interior_aligned = []
    for i in range(0, n - 3, 4):
        v = struct.unpack_from('>I', d, i)[0]
        if val_lo <= v < val_hi:
            fo = v - DELTA
            if fo not in all_starts:
                interior_all.append((i, fo, sec_of(i)))
                interior_aligned.append((i, fo))

    # ---- 3) alternative encodings -----------------------------------------
    # file-offset form: u32 == fo for main rows (rare); rodata-relative form
    alt_hits = collections.Counter()
    alt_samples = collections.defaultdict(list)
    for i in range(0, n - 3, 4):
        v = struct.unpack_from('>I', d, i)[0]
        if v in starts and v != 0:
            alt_hits['file_offset'] += 1
            if len(alt_samples['file_offset']) < 10:
                alt_samples['file_offset'].append((hex(i), hex(v)))
        if v + RO_START in starts:
            alt_hits['rodata_relative'] += 1
            if len(alt_samples['rodata_relative']) < 10:
                alt_samples['rodata_relative'].append((hex(i), hex(v)))
    # ---- 4) code immediates: lis/addi/ori building pool VAs ----------------
    # PPC BE: lis  = 0x3C000000 | rD<<21 | imm ; addi = 0x38000000 | rD<<21 | rA<<16 | imm
    # ori = 0x60000000 | rS<<21 | rA<<16 | imm ; addis = 0x3C000000 (same as lis, rA=0)
    code_hi = []   # (pos, rd, imm) where imm in [0x5f,0x66] (hi16 of 0x5fxxxx..0x66xxxx)
    for i in range(0x10240, 0x5CC314 - 3, 4):
        w = struct.unpack_from('>I', d, i)[0]
        op = w >> 26
        if op == 15:  # addis / lis
            rd = (w >> 21) & 31
            ra = (w >> 16) & 31
            imm = w & 0xFFFF
            if ra == 0 and 0x5F00 <= imm <= 0x6600:
                code_hi.append((i, rd, imm))
    # plausible: hi16 = (va >> 16) for va in [0x5fa430+0x10000=0x60a430, 0x65a74b] -> 0x60..0x65
    cand_hi = [x for x in code_hi if 0x60 <= x[2] <= 0x65]
    # pair with a nearby addi/ori/load using same rD and low16 matching a known string VA low16
    lo16_map = collections.defaultdict(list)
    for o in all_starts:
        va = o + DELTA
        lo16_map[va & 0xFFFF].append(o)
    # also allow addis's sign-adjusted low: addi imm = va&0xffff signed; if hi bit of low set, addis hi = (va>>16)+1
    code_pairs = []
    for (pos, rd, hi) in cand_hi:
        # look ahead 1..12 instructions for an instruction using rD (as rA or rS) with imm matching low16
        for k in range(1, 13):
            p = pos + k * 4
            if p >= 0x5CC314:
                break
            w2 = struct.unpack_from('>I', d, p)[0]
            op2 = w2 >> 26
            imm2 = w2 & 0xFFFF
            r_used = []
            if op2 == 14:  # addi: rD = rA + imm
                r_used = [(w2 >> 16) & 31, (w2 >> 21) & 31]
            elif op2 == 24:  # ori: rA = rS | imm
                r_used = [(w2 >> 21) & 31, (w2 >> 16) & 31]
                # ori rA = rS | imm: rA in bits 16..20, rS in 21..25
            elif op2 in (32, 34, 40, 42):  # lwz/lbz/lhz/lha ... load from imm(rA)
                r_used = [(w2 >> 16) & 31]
            else:
                continue
            for m in lo16_map.get(imm2, []):
                va = m + DELTA
                hi_exp = (va >> 16) & 0xFFFF
                hi_exp_adj = ((va + 0x8000) >> 16) & 0xFFFF
                if hi == hi_exp or hi == hi_exp_adj:
                    code_pairs.append({'lis_pos': hex(pos), 'hi': hex(hi), 'use_pos': hex(p), 'op': op2,
                                       'lo16': hex(imm2), 'string_off': hex(m), 'string_va': hex(va),
                                       'region': sec_of(pos)})
                break
    # dedupe pairs
    seen = set()
    cps = []
    for x in code_pairs:
        key = (x['lis_pos'], x['use_pos'], x['string_off'])
        if key not in seen:
            seen.add(key)
            cps.append(x)

    # ---- 5) unreferenced strings: any reachability? ------------------------
    unref = [r for r in rows if r['ref_count'] == 0]
    unref_detail = []
    for r in unref:
        fo = r['offset']
        unref_detail.append({
            'id': r['id'], 'offset': hex(fo), 'class': r['class'], 'subclass': r['subclass'],
            'text': r['text'][:40],
            'occ_any': [hex(p) for p in occ.get(fo, [])],
            'code_pairs': [x for x in cps if x['string_off'] == hex(fo)],
            'alt_hits': {k: v for k, v in alt_samples.items() if any(int(h, 16) == fo for _, h in v)},
        })

    # ---- stats -------------------------------------------------------------
    stats = {
        'strings_main': len(rows),
        'strings_other': len(other),
        'occ_total_positions': sum(len(v) for v in occ.values()),
        'occ_strings_with_any_occ': len(occ),
        'occ_by_table': dict(occ_classes),
        'occ_unaligned_positions': sum(len(v) for v in unaligned_occ.values()),
        'occ_unaligned_strings': len(unaligned_occ),
        'unaligned_samples': [(hex(p), hex(fo), sec_of(p)) for fo, ps in list(unaligned_occ.items())[:20] for p in ps],
        'outside_table_occ': [(hex(p), hex(fo), sec) for p, fo, sec in other_positions[:80]],
        'table_bad': table_bad[:20],
        'table_to_other': {f'{a}:{b}': c for (a, b), c in table_to_other.items()},
        'interior_aligned_count': len(interior_aligned),
        'interior_aligned_samples': [(hex(p), hex(fo), sec_of(p)) for p, fo in interior_aligned[:60]],
        'interior_aligned_by_region': dict(collections.Counter(sec_of(p) for p, _ in interior_aligned)),
        'alt_hits': dict(alt_hits),
        'code_lis_candidates': len(cand_hi),
        'code_pairs': len(cps),
        'code_pairs_samples': cps[:40],
        'unref_count': len(unref),
        'unref_occ_any': sum(1 for x in unref_detail if x['occ_any']),
        'unref_code_pairs': sum(1 for x in unref_detail if x['code_pairs']),
        'unref_detail': unref_detail,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump({'stats': stats, 'code_pairs': cps, 'other_positions': other_positions,
                   'interior_aligned': interior_aligned, 'unaligned_occ': {hex(k): v for k, v in unaligned_occ.items()},
                   'table_bad': table_bad}, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in stats.items() if k not in ('unref_detail',)}, ensure_ascii=False, indent=1))
    print('unref by class:', collections.Counter((r['class'], r['subclass']) for r in unref))
    print('wrote', OUT)


if __name__ == '__main__':
    main()
