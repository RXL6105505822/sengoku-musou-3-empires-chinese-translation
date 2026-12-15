#!/usr/bin/env python3
"""E3 PoC: RPCS3 runtime patch (patch.yml) for an EBOOT UI string.

Mechanism (verified in work/rpcs3_src):
  * patch_engine loads `patches/patch.yml` (global) and `patches/<TITLE_ID>_patch.yml`
    from the RPCS3 portable/executable directory (`fs::get_config_dir() + "patches/"`).
  * A patch is only applied when `config/patch_config.yml` marks it Enabled
    (`hash -> description -> title -> serial -> app_version -> {Enabled: true}`).
  * main executable key = `PPU-<sha1>` (logged by `ppu_loader: PPU executable hash`).
  * `Patch:` offsets for the main executable are PPU virtual addresses; for this
    EBOOT (PH0: off 0x0 -> vaddr 0x10000) VA = file_offset + 0x10000.
  * `be16` writes a big-endian u16 at the VA (used for cp932 pairs; the `utf8`
    patch type copies raw UTF-8 bytes and cannot carry arbitrary cp932 bytes).

Target (AutoSave prompt, EBOOT file offset 0x6497a0 / VA 0x6597a0):
  'このゲームはオートセーブに対応しています。\\nオートセーブ中はＨＤＤアクセスランプが...'

Variants:
  autosave_kana     : オートセーブ -> テストパッチ (x2; 6 chars/12 bytes each, same length).
                      Standard E3 proof: a real EBOOT UI string renders modified text.
  autosave_carrier  : このゲームは -> 你们好吗？　 (6 chars/12 bytes, same length).
                      Uses the carrier cp932 codes from work/font/poc/poc_mapping.json
                      (你=髻 0xE99F, 们=鵄 0xE9F5, 吗=麒 0xEA69; 好 and ？ are original
                      glyphs, 　 is full-width space) so the AutoSave prompt exercises the
                      12-glyph carrier font atlas injected into BNS entry 12.

Subcommands:
  check    verify source bytes + compute patch entries (read-only)
  enable   write patches/BLJM60990_patch.yml + config/patch_config.yml (backup existing)
  disable  remove config/patch_config.yml (and restore backup if any); patch yml kept
  status   show files/backup state
  log      parse an RPCS3 log for PAT lines and report whether the patch applied
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EBOOT_ELF = os.path.join(ROOT, 'work', 'extracted', 'PS3_GAME', 'USRDIR', 'EBOOT.elf')
FONT_MAPPING = os.path.join(ROOT, 'work', 'font', 'poc', 'poc_mapping.json')
RPCS3_DIR = os.path.join(ROOT, 'work', 'rpcs3', 'rpcs3-v0.0.44-20769')
PPU_HASH = 'PPU-e618fd4c336378dec30f67d4c9441ef23475de2e'
TITLE_ID = 'BLJM60990'
TARGET_OFFSET = 0x6497A0
VA_DELTA = 0x10000

VARIANTS = {
    'autosave_kana': {
        'description': 'R3 E3 PoC AutoSave prompt kana patch',
        'old': 'オートセーブ',
        'new_display': 'テストパッチ',
        'new_write': 'テストパッチ',
        'note': 'replace オートセーブ -> テストパッチ (x2, cp932, same length)',
    },
    'autosave_carrier': {
        'description': 'R3 E3 PoC AutoSave prompt carrier font patch',
        'old': 'このゲームは',
        'new_display': '你们好吗？　',
        'new_write': None,  # resolved via poc_mapping (carrier cp932 codes)
        'note': 'replace このゲームは -> 你们好吗？+fullwidth space via carrier cp932 codes from work/font/poc/poc_mapping.json',
    },
}

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass


def patch_yml_path() -> str:
    return os.path.join(RPCS3_DIR, 'patches', f'{TITLE_ID}_patch.yml')


def patch_config_path() -> str:
    return os.path.join(RPCS3_DIR, 'config', 'patch_config.yml')


def patch_config_backup_path() -> str:
    return os.path.join(RPCS3_DIR, 'config', 'patch_config.yml.r2_eboot_ui.bak')


def load_carrier_map():
    if not os.path.isfile(FONT_MAPPING):
        return {}
    m = json.load(open(FONT_MAPPING, 'r', encoding='utf-8'))
    out = {}
    for target, info in m.get('mapping_cp932', {}).items():
        out[target] = bytes.fromhex(info['cp932'].replace('0x', ''))
    return out


def resolve_write_bytes(display_text: str, carrier_map: dict):
    """Return (write_bytes, per_char) where each display char is mapped to its
    carrier cp932 bytes when present in poc_mapping, else its normal cp932 bytes."""
    out = b''
    per = []
    for ch in display_text:
        if ch in carrier_map:
            b = carrier_map[ch]
            src = 'carrier'
        else:
            b = ch.encode('cp932')
            src = 'original'
        per.append({'char': ch, 'bytes': b.hex(), 'source': src})
        out += b
    return out, per


def read_target(variant: str):
    """Read EBOOT and locate OLD/NEW tokens; return structured facts."""
    v = VARIANTS[variant]
    carrier_map = load_carrier_map() if variant == 'autosave_carrier' else {}
    old_text = v['old']
    new_display = v['new_display']
    new_b = v['new_write'].encode('cp932') if v['new_write'] is not None else resolve_write_bytes(new_display, carrier_map)[0]
    old_b = old_text.encode('cp932')
    if len(old_b) != len(new_b):
        raise SystemExit(f'OLD/NEW cp932 byte length mismatch: {len(old_b)} vs {len(new_b)}')
    d = open(EBOOT_ELF, 'rb').read()
    end = d.find(b'\0', TARGET_OFFSET)
    if end < 0 or end - TARGET_OFFSET > 512:
        raise SystemExit('target string not NUL-terminated within 512 bytes')
    raw = d[TARGET_OFFSET:end]
    text = raw.decode('cp932')
    positions = []
    pos = 0
    while True:
        i = text.find(old_text, pos)
        if i < 0:
            break
        byte_off = len(text[:i].encode('cp932'))
        positions.append({
            'char_index': i,
            'byte_in_string': byte_off,
            'file_offset': TARGET_OFFSET + byte_off,
            'va': TARGET_OFFSET + byte_off + VA_DELTA,
            'old_bytes': d[TARGET_OFFSET + byte_off:TARGET_OFFSET + byte_off + len(old_b)].hex(),
            'new_bytes': new_b.hex(),
        })
        pos = i + 1
    if not positions:
        raise SystemExit(f'OLD text {old_text!r} not found in target string')
    entries = []
    for p in positions:
        for k in range(0, len(new_b), 2):
            val = struct.unpack('>H', new_b[k:k + 2])[0]
            entries.append({
                'va': p['va'] + k,
                'file_offset': p['file_offset'] + k,
                'value': val,
                'cp932': new_b[k:k + 2].hex(),
            })
    patched = bytearray(d)
    for p in positions:
        patched[p['file_offset']:p['file_offset'] + len(new_b)] = new_b
    patched_raw = bytes(patched[TARGET_OFFSET:end])
    return {
        'variant': variant,
        'eboot_elf': EBOOT_ELF,
        'eboot_sha256': hashlib.sha256(d).hexdigest(),
        'target_offset': TARGET_OFFSET,
        'target_va': TARGET_OFFSET + VA_DELTA,
        'string_bytes': len(raw),
        'string_chars': len(text),
        'original_text': text,
        'patched_raw_text_cp932': patched_raw.decode('cp932'),
        'new_display': new_display,
        'old': old_text,
        'old_cp932': old_b.hex(),
        'new_write_cp932': new_b.hex(),
        'new_write_per_char': resolve_write_bytes(new_display, carrier_map)[1] if variant == 'autosave_carrier' else None,
        'positions': positions,
        'entries': entries,
        'patched_elf_sha256': hashlib.sha256(bytes(patched)).hexdigest(),
        'patched_elf_bytes': bytes(patched),
    }


def render_patch_yml(info) -> str:
    desc = VARIANTS[info['variant']]['description']
    note = VARIANTS[info['variant']]['note']
    lines = [
        'Version: 1.2',
        f'{PPU_HASH}:',
        f'  {desc}:',
        '    Games:',
        '      All:',
        '        All:',
        '          - All',
        '    Author: r2-eboot-ui',
        '    Patch Version: "0.1"',
        '    Notes:',
        f'      - "E3 runtime display PoC: {note}; EBOOT file offset {TARGET_OFFSET:#x} / VA {TARGET_OFFSET + VA_DELTA:#x}."',
        '    Patch:',
    ]
    for e in info['entries']:
        lines.append(f'      - [be16, {e["va"]:#x}, {e["value"]}]  # cp932 {e["cp932"]}')
    return '\n'.join(lines) + '\n'


def render_patch_config(info) -> str:
    desc = VARIANTS[info['variant']]['description']
    return (
        f'{PPU_HASH}:\n'
        f'  {desc}:\n'
        '    All:\n'
        '      All:\n'
        '        All:\n'
        '          Enabled: true\n'
    )


def cmd_check(args):
    info = read_target(args.variant)
    out = {k: v for k, v in info.items() if k not in ('patched_elf_bytes',)}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    print(f'\n[D3] variant={args.variant}: {len(info["positions"])} occurrence(s), {len(info["entries"])} be16 entries; '
          f'string len={info["string_bytes"]}B/{info["string_chars"]} chars')
    print(f'[D3] display: {info["original_text"].splitlines()[0]!r} ... -> {info["new_display"]!r} ...')
    if info.get('new_write_per_char'):
        print('[D3] per-char mapping:', json.dumps(info['new_write_per_char'], ensure_ascii=False))
    if args.dump_patched:
        with open(args.dump_patched, 'wb') as f:
            f.write(info['patched_elf_bytes'])
        print(f'[D3] wrote patched ELF image: {args.dump_patched} sha256={info["patched_elf_sha256"]}')
    return 0


def cmd_enable(args):
    info = read_target(args.variant)
    pdir = os.path.dirname(patch_yml_path())
    cdir = os.path.dirname(patch_config_path())
    os.makedirs(pdir, exist_ok=True)
    os.makedirs(cdir, exist_ok=True)
    yml = render_patch_yml(info)
    with open(patch_yml_path(), 'w', encoding='utf-8', newline='\n') as f:
        f.write(yml)
    cfg_existing = None
    if os.path.isfile(patch_config_path()):
        cfg_existing = open(patch_config_path(), 'r', encoding='utf-8', errors='replace').read()
        if not os.path.isfile(patch_config_backup_path()):
            shutil.copy2(patch_config_path(), patch_config_backup_path())
    cfg = render_patch_config(info)
    with open(patch_config_path(), 'w', encoding='utf-8', newline='\n') as f:
        f.write(cfg)
    print(f'[enabled] {patch_yml_path()} ({len(yml)} chars)')
    print(f'[enabled] {patch_config_path()} ({len(cfg)} chars)')
    if cfg_existing is not None:
        print(f'[enabled] backed up previous patch_config.yml -> {patch_config_backup_path()}')
    print('\n--- patch yml ---')
    print(yml)
    print('--- patch_config.yml ---')
    print(cfg)
    return 0


def cmd_disable(args):
    cfg = patch_config_path()
    bak = patch_config_backup_path()
    removed = False
    if os.path.isfile(cfg):
        os.remove(cfg)
        removed = True
    restored = False
    if os.path.isfile(bak):
        shutil.move(bak, cfg)
        restored = True
    print(f'[disabled] removed patch_config.yml={removed}, restored backup={restored}')
    print(f'[disabled] patch yml kept at {patch_yml_path()} (inactive without patch_config.yml)')
    return 0


def cmd_status(args):
    info = read_target(args.variant)
    st = {
        'eboot_elf': EBOOT_ELF,
        'eboot_sha256': info['eboot_sha256'],
        'variant': args.variant,
        'target_va': hex(TARGET_OFFSET + VA_DELTA),
        'patch_yml': {'path': patch_yml_path(), 'exists': os.path.isfile(patch_yml_path())},
        'patch_config': {'path': patch_config_path(), 'exists': os.path.isfile(patch_config_path())},
        'patch_config_backup': {'path': patch_config_backup_path(), 'exists': os.path.isfile(patch_config_backup_path())},
    }
    print(json.dumps(st, ensure_ascii=False, indent=2))
    return 0


def cmd_log(args):
    """Parse an RPCS3 log for patch-engine lines and the PPU hash."""
    text = open(args.log, 'r', encoding='utf-8', errors='replace').read()
    lines = text.splitlines()
    ppu = [l for l in lines if 'PPU executable hash' in l]
    pat = [l for l in lines if re.search(r'\bPAT:', l)]
    apply_lines = [l for l in pat if 'Applied patch' in l or 'Failed to apply' in l]
    err_lines = [l for l in pat if re.search(r'\bE\b', l[:8]) or 'Error' in l or 'Skipping' in l or 'Failed' in l]
    result = {
        'log': os.path.abspath(args.log),
        'lines': len(lines),
        'ppu_hash_lines': ppu[:3],
        'pat_lines': pat,
        'applied': apply_lines,
        'errors_or_skips': err_lines,
        'patch_applied': any('Applied patch' in l and PPU_HASH in l for l in apply_lines),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['patch_applied'] else 3


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name, fn in (('check', cmd_check), ('enable', cmd_enable), ('disable', cmd_disable), ('status', cmd_status)):
        p = sub.add_parser(name)
        p.add_argument('--variant', choices=sorted(VARIANTS), default='autosave_kana')
        if name == 'check':
            p.add_argument('--dump-patched', default='', help='write patched EBOOT.elf image to this path')
        p.set_defaults(func=fn)
    p = sub.add_parser('log')
    p.add_argument('log')
    p.set_defaults(func=cmd_log)
    args = ap.parse_args()
    return args.func(args)


if __name__ == '__main__':
    raise SystemExit(main())
