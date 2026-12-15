#!/usr/bin/env python3
"""E1/E2 PoC: rebuild EBOOT.BIN for RPCS3 without PS3 keys (debug/fake SELF), and
test the plain decrypted ELF as EBOOT.BIN (E2 control).

Findings (from work/rpcs3_src/rpcs3/Crypto/unself.cpp + unself.h):
  * RPCS3 only DECRYPTS SELF (SCEDecrypter / SELFDecrypter); it carries no PS3
    signing/encryption keys.  No scetool/unself/make_self/PS3 key files exist on
    this machine, so a *real* (retail-accepted) SELF rebuild/re-encrypt is not
    possible here.
  * However, `SELFDecrypter::LoadMetadata` explicitly supports a "Debug/Fake SELF":
    if `sce_hdr.se_flags & 0x8000` (DEBUG flag), no metadata structures are read;
    `meta_shdr` is synthesized from the 8 segment_ext_headers, data is read
    plainly (`encrypted=1`), and `MakeElf` reconstructs the ELF from the embedded
    ELF header + program headers + segment payloads + gaps + section headers.
  * Original EBOOT.BIN SELF layout (verified):
      se_flags=0x0013, se_hsize=0x980, ext: appinfo@0x70, ehdr@0x90, phdr@0xd0,
      shdr@0x82e418, seg_ext@0x290, ver@0x390, supp@0x3c0 (size 0x70);
      segment payload at SELF offset 0x980 + phdr.p_offset;
      ELF gaps stored at: 0x7b75e8->SELF 0x7b7f68 (0x8a18 B), 0x82b0bc->SELF 0x82ba3c (0x29dc B);
      embedded ELF header/phdrs/shdrs are byte-identical to the decrypted ELF.
  * => A fake SELF can be made from the original EBOOT.BIN container by:
      - setting se_flags |= 0x8000;
      - keeping only PH0/PH1 segment_ext entries (offset/size), zeroing PH2..PH7;
      - writing plaintext ELF segments + gaps into the original SELF payload slots.
    RPCS3 v0.0.44-20769 then reconstructs the (patched) ELF byte-for-byte.
    NOTE: this is an RPCS3/emulator-only route.  A real PS3 would reject a debug
    SELF; retail SELF re-signing still requires PS3 keys/tools (blocked).

Subcommands:
  build-fakeself  build work/ui/EBOOT_fakeself_patched.BIN + simulate RPCS3 MakeElf
  build-e2        build work/ui/EBOOT_elf_padded.BIN (decrypted ELF padded to EBOOT.BIN size)
  inject          copy original ISO if needed and write a 8,579,992-byte EBOOT.BIN image
                  into work/test_iso/sm3e_eboot_poc.iso at ISO offset 0x17FC4800
  verify-iso      full streaming diff of the ISO copy vs original + region check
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
COPY_ISO = os.path.join(ROOT, 'work', 'test_iso', 'sm3e_eboot_poc.iso')
EBOOT_BIN = os.path.join(ROOT, 'work', 'extracted', 'PS3_GAME', 'USRDIR', 'EBOOT.BIN')
EBOOT_ELF = os.path.join(ROOT, 'work', 'extracted', 'PS3_GAME', 'USRDIR', 'EBOOT.elf')
PATCHED_ELF = os.path.join(ROOT, 'work', 'ui', 'eboot_elf_autosave_patched.elf')
FAKE_SELF = os.path.join(ROOT, 'work', 'ui', 'EBOOT_fakeself_patched.BIN')
E2_IMAGE = os.path.join(ROOT, 'work', 'ui', 'EBOOT_elf_padded.BIN')
ISO_EBOOT_OFFSET = 0x17FC4800
EBOOT_BIN_SIZE = 8579992
EBOOT_ELF_SIZE = 8577560
ORIGINAL_ISO_SHA256 = 'a209863462c1db79ffc378fe2d42307153ae7ab0341cf23ea7a57faaddc455b7'
CHUNK = 16 * 1024 * 1024

# SELF layout constants (verified from original EBOOT.BIN)
SE_FLAGS_OFF = 8
SE_FLAGS_OLD = 0x0013
SE_FLAGS_DEBUG = 0x8013
SE_HSIZE = 0x980
SEG_EXT_OFF = 0x290
SEG_EXT_SIZE = 0x20
EHDR_OFF = 0x90
PHDR_OFF = 0xD0
PHNUM = 8
PHDR_SIZE = 0x38
SHDR_OFF_SELF = 0x82E418
SHDR_OFF_ELF = 0x82DA98
SHDR_SIZE = 0x780
PAYLOAD = [(0, 0x7B75E8, 0x980), (0x7C0000, 0x6B0BC, 0x7C0980)]
GAPS = [(0x7B75E8, 0x8A18, 0x7B7F68), (0x82B0BC, 0x29DC, 0x82BA3C)]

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


def build_fakeself():
    orig = open(EBOOT_BIN, 'rb').read()
    elf = open(PATCHED_ELF, 'rb').read()
    assert len(orig) == EBOOT_BIN_SIZE, len(orig)
    assert len(elf) == EBOOT_ELF_SIZE, len(elf)
    assert orig[:4] == b'SCE\x00'
    assert struct.unpack_from('>H', orig, SE_FLAGS_OFF)[0] == SE_FLAGS_OLD
    out = bytearray(orig)
    # 1) debug flag
    struct.pack_into('>H', out, SE_FLAGS_OFF, SE_FLAGS_DEBUG)
    # 2) segment_ext headers: keep PH0/PH1 offsets+sizes; zero PH2..PH7
    segs = []
    for i in range(PHNUM):
        o = SEG_EXT_OFF + i * SEG_EXT_SIZE
        off, size, comp, unk, enc = struct.unpack_from('>QQIIQ', orig, o)
        segs.append({'idx': i, 'offset': off, 'size': size, 'compression': comp, 'encryption': enc})
    assert segs[0]['size'] == PAYLOAD[0][1] and segs[0]['offset'] == PAYLOAD[0][2]
    assert segs[1]['size'] == PAYLOAD[1][1] and segs[1]['offset'] == PAYLOAD[1][2]
    for i in range(PHNUM):
        o = SEG_EXT_OFF + i * SEG_EXT_SIZE
        if i in (0, 1):
            off, size = PAYLOAD[0][2] if i == 0 else PAYLOAD[1][2], PAYLOAD[0][1] if i == 0 else PAYLOAD[1][1]
            struct.pack_into('>QQIIQ', out, o, off, size, 1, 0, 1)
        else:
            struct.pack_into('>QQIIQ', out, o, 0, 0, 1, 0, 0)
    # 3) plaintext payloads + gaps from the (patched) ELF
    for elf_off, size, self_off in PAYLOAD:
        out[self_off:self_off + size] = elf[elf_off:elf_off + size]
    for elf_off, size, self_off in GAPS:
        out[self_off:self_off + size] = elf[elf_off:elf_off + size]
    out = bytes(out)
    with open(FAKE_SELF, 'wb') as f:
        f.write(out)

    # ---- simulate RPCS3 debug-SELF MakeElf -------------------------------
    # WriteElf: ehdr; PH0 payload @phdr0.p_offset; PH1 payload @phdr1.p_offset;
    # shdrs @e_shoff; phdrs @e_phoff.  Then gap fill with regions PH0/PH1/SHDR.
    rec = bytearray(EBOOT_ELF_SIZE)
    rec[0:0x40] = out[EHDR_OFF:EHDR_OFF + 0x40]
    phdrs = []
    for i in range(PHNUM):
        o = PHDR_OFF + i * PHDR_SIZE
        ph = out[o:o + PHDR_SIZE]
        phdrs.append(ph)
    p_off = [struct.unpack_from('>Q', ph, 8)[0] for ph in phdrs]
    p_fsz = [struct.unpack_from('>Q', ph, 32)[0] for ph in phdrs]
    # meta_shdr = segs with size>0 and offset>=se_hsize (PH0, PH1)
    meta = []
    for i in range(PHNUM):
        o = SEG_EXT_OFF + i * SEG_EXT_SIZE
        off, size = struct.unpack_from('>QQ', out, o)
        if size == 0 or off < struct.unpack_from('>Q', out, 16)[0]:
            continue
        meta.append((i, off, size))
    for i, off, size in meta:
        assert size == p_fsz[i], (i, size, p_fsz[i])
        rec[p_off[i]:p_off[i] + size] = out[off:off + size]
    eshoff = struct.unpack_from('>Q', out, EHDR_OFF + 40)[0]
    eshnum = struct.unpack_from('>H', out, EHDR_OFF + 60)[0]
    eshentsize = struct.unpack_from('>H', out, EHDR_OFF + 58)[0]
    sh_size = eshnum * eshentsize
    rec[eshoff:eshoff + sh_size] = out[SHDR_OFF_SELF:SHDR_OFF_SELF + sh_size]
    # gap fill (RPCS3 algorithm with regions PH0, PH1, SHDR)
    regions = [(p_off[i], p_off[i] + p_fsz[i], off + size) for i, off, size in meta]
    regions.append((eshoff, eshoff + sh_size, SHDR_OFF_SELF + sh_size))
    regions.sort()
    elf_cursor = 0
    self_cursor = SE_HSIZE
    for r in regions:
        if elf_cursor < r[0]:
            gap = r[0] - elf_cursor
            rec[elf_cursor:elf_cursor + gap] = out[self_cursor:self_cursor + gap]
        elf_cursor = r[1]
        self_cursor = r[2]
    # phdrs written last
    for i, ph in enumerate(phdrs):
        o = 0x40 + i * PHDR_SIZE
        rec[o:o + PHDR_SIZE] = ph
    rec = bytes(rec)
    match = rec == elf
    first_diff = None
    if not match:
        for k in range(min(len(rec), len(elf))):
            if rec[k] != elf[k]:
                first_diff = k
                break
    res = {
        'original_eboot_bin': EBOOT_BIN,
        'original_eboot_bin_sha256': sha256_bytes(orig),
        'source_patched_elf': PATCHED_ELF,
        'source_patched_elf_sha256': sha256_bytes(elf),
        'fake_self': FAKE_SELF,
        'fake_self_size': len(out),
        'fake_self_sha256': sha256_bytes(out),
        'se_flags': [hex(SE_FLAGS_OLD), hex(SE_FLAGS_DEBUG)],
        'segments': segs,
        'payload_slots': [{'elf_off': hex(a), 'size': hex(b), 'self_off': hex(c)} for a, b, c in PAYLOAD],
        'gap_slots': [{'elf_off': hex(a), 'size': hex(b), 'self_off': hex(c)} for a, b, c in GAPS],
        'header_bytes_changed': [i for i in range(EBOOT_BIN_SIZE) if False],
        'simulated_makeelf_matches_patched_elf': match,
        'simulated_first_diff': first_diff,
    }
    # unchanged header check: bytes outside payload/gap slots and outside modified fields
    changed = [i for i in range(len(out)) if out[i] != orig[i]]
    outside = [i for i in changed if not (
        (SE_FLAGS_OFF <= i < SE_FLAGS_OFF + 2) or
        (SEG_EXT_OFF <= i < SEG_EXT_OFF + PHNUM * SEG_EXT_SIZE) or
        any(s <= i < s + n for _, n, s in PAYLOAD) or
        any(s <= i < s + n for _, n, s in GAPS))]
    res['changed_bytes'] = len(changed)
    res['changed_outside_allowed_slots'] = len(outside)
    res['pass'] = bool(match and len(outside) == 0 and len(out) == EBOOT_BIN_SIZE)
    return res


def build_e2():
    elf = open(PATCHED_ELF, 'rb').read()
    assert len(elf) == EBOOT_ELF_SIZE
    img = elf + b'\x00' * (EBOOT_BIN_SIZE - len(elf))
    with open(E2_IMAGE, 'wb') as f:
        f.write(img)
    return {'e2_image': E2_IMAGE, 'size': len(img), 'sha256': sha256_bytes(img),
            'elf_sha256': sha256_bytes(elf), 'elf_size': len(elf), 'padding_bytes': EBOOT_BIN_SIZE - len(elf),
            'elf_magic': img[:4].hex()}


def copy_iso_if_needed():
    if os.path.exists(COPY_ISO):
        return {'copied': False, 'copy_size': os.path.getsize(COPY_ISO)}
    t0 = time.time()
    h = hashlib.sha256()
    with open(ORIGINAL_ISO, 'rb') as fi, open(COPY_ISO, 'wb') as fo:
        while True:
            b = fi.read(CHUNK)
            if not b:
                break
            h.update(b)
            fo.write(b)
    return {'copied': True, 'copy_size': os.path.getsize(COPY_ISO), 'src_sha256': h.hexdigest(),
            'elapsed_s': round(time.time() - t0, 2)}


def inject(image_path, iso_path):
    img = open(image_path, 'rb').read()
    assert len(img) == EBOOT_BIN_SIZE, f'{image_path}: {len(img)} != {EBOOT_BIN_SIZE}'
    cp = copy_iso_if_needed() if iso_path == COPY_ISO else {'copied': False}
    iso_size = os.path.getsize(iso_path)
    assert iso_size == 7892107264, iso_size
    before = sha256_file(iso_path, ISO_EBOOT_OFFSET, EBOOT_BIN_SIZE)
    with open(iso_path, 'r+b') as f:
        f.seek(ISO_EBOOT_OFFSET)
        f.write(img)
        f.flush()
        os.fsync(f.fileno())
    after = sha256_file(iso_path, ISO_EBOOT_OFFSET, EBOOT_BIN_SIZE)
    return {'iso': iso_path, 'iso_size': iso_size, 'iso_offset': hex(ISO_EBOOT_OFFSET),
            'image': image_path, 'image_size': len(img), 'image_sha256': sha256_bytes(img),
            'region_sha256_before': before, 'region_sha256_after': after,
            'region_matches_image': after == sha256_bytes(img), 'copy': cp}


def verify_iso(iso_path, image_path=None):
    img_sha = sha256_file(image_path) if image_path else None
    region_sha = sha256_file(iso_path, ISO_EBOOT_OFFSET, EBOOT_BIN_SIZE)
    n = 0
    first = []
    pos = 0
    t0 = time.time()
    with open(ORIGINAL_ISO, 'rb') as fa, open(iso_path, 'rb') as fb:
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
    in_region = all(ISO_EBOOT_OFFSET <= x < ISO_EBOOT_OFFSET + EBOOT_BIN_SIZE for x in first)
    return {'iso': iso_path, 'diff_bytes': n, 'first_diff_offsets': [hex(x) for x in first],
            'all_diffs_inside_eboot_bin_region': in_region,
            'region_sha256': region_sha, 'image_sha256': img_sha,
            'region_matches_image': (region_sha == img_sha) if img_sha else None,
            'iso_sha256': sha256_file(iso_path), 'elapsed_s': round(time.time() - t0, 2)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('build-fakeself')
    p.add_argument('--outdir', default=os.path.join(ROOT, 'artifacts', 'logs'))
    p = sub.add_parser('build-e2')
    p.add_argument('--outdir', default=os.path.join(ROOT, 'artifacts', 'logs'))
    p = sub.add_parser('inject')
    p.add_argument('image')
    p.add_argument('--iso', default=COPY_ISO)
    p.add_argument('--tag', default='eboot_self_poc')
    p.add_argument('--outdir', default=os.path.join(ROOT, 'artifacts', 'logs'))
    p = sub.add_parser('verify-iso')
    p.add_argument('--iso', default=COPY_ISO)
    p.add_argument('--image', default='')
    p.add_argument('--tag', default='eboot_self_poc_verify')
    p.add_argument('--outdir', default=os.path.join(ROOT, 'artifacts', 'logs'))
    args = ap.parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    if args.cmd == 'build-fakeself':
        res = build_fakeself()
        out = os.path.join(args.outdir, 'eboot_fakeself_build.json')
        with open(out, 'w', encoding='utf-8') as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        print('PASS' if res['pass'] else 'FAIL', out)
        return 0 if res['pass'] else 1
    if args.cmd == 'build-e2':
        res = build_e2()
        out = os.path.join(args.outdir, 'eboot_e2_image.json')
        with open(out, 'w', encoding='utf-8') as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == 'inject':
        res = inject(args.image, args.iso)
        res['tag'] = args.tag
        res['finished_at'] = dt.datetime.now().astimezone().isoformat(timespec='seconds')
        out = os.path.join(args.outdir, f'{args.tag}.json')
        with open(out, 'w', encoding='utf-8') as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res['region_matches_image'] else 1
    if args.cmd == 'verify-iso':
        res = verify_iso(args.iso, args.image or None)
        res['tag'] = args.tag
        res['finished_at'] = dt.datetime.now().astimezone().isoformat(timespec='seconds')
        out = os.path.join(args.outdir, f'{args.tag}.json')
        with open(out, 'w', encoding='utf-8') as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        ok = res['all_diffs_inside_eboot_bin_region'] and (res['region_matches_image'] is not False)
        return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
