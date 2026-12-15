#!/usr/bin/env python3
"""Formal inventory of EBOOT.elf UI / system / tutorial / help / name-reading strings.

Reads (read-only):
  work/extracted/PS3_GAME/USRDIR/EBOOT.elf  (decrypted ELF64 BE PPU, SHA-256 20df4af4...)
  work/ui/eboot_ui_candidates.jsonl         (R1 coarse scan, 7,852 rows; preserved, never overwritten)

Writes (all under work/ui/ unless noted):
  eboot_ui_inventory.jsonl         main formal text inventory (one row per string occurrence)
  eboot_ui_pool_other.jsonl        non-UI pools in the same region (kanji/char/number/ASCII tables)
  eboot_ui_coarse_diff.json        coarse-scan vs formal diff (matched/interior/false-positive/missed)
  eboot_ui_summary.json            counts, class/token/ref/dedupe stats
  eboot_ui_candidates_coarse.jsonl copy of the R1 coarse scan (kept byte-identical)
  eboot_ui_candidates_formal.jsonl drop-in coarse-compatible view of the formal inventory
  eboot_ui_diff_samples.md         human-readable diff samples (for the report)

Ground truth used for parsing (discovered in work/rpcs3_src + ELF headers):
  * ELF64 BE PPU: PH0 maps file offset 0x0 -> vaddr 0x10000, size 0x7b75e8.
    The UI string pool lives in the .rodata section SH12: file 0x5bedc0-0x64fc98, VA = file + 0x10000.
  * All UI strings are cp932, NUL-terminated; first real UI string is at 0x5fa430
    (T1 tutorial table target #0 = 開発チュートリアル１); last is at 0x64a6a8.
  * Pointer tables (BE u32 VAs) index the pool:
      T1 @0x820edc (512)  tutorial messages + numeric strings "209".."511" + T1 tail
      T2 @0x8216f4 (8216) master UI table (kanji table, help/effects, system, menus, names, ...)
      T3 @0x829a54 (452)  scenario/event titles + battle tutorial/help pages
      T4 @0x82ad4c (71)   system/save/install/trophy messages + save labels
      T5 @0x7c0738 (3953) person/place names + kana readings + char tables (name input)
      T6 @0x7c4574 (276)  hiragana table + resource names + officer/daikan names
  * Single-kanji JIS table: 0x5fcf10-0x603438, 3,237 entries, stride 8 (kanji + 6 NUL).
  * Number table (T1 #209..511): 0x5fc548-0x5fcec0, 209..511, stride 8.
  * Char tables: punctuation 0x632760, fullwidth digits 0x633818, hiragana 0x6340b8 (stride 8).
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import re
import shutil
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EBOOT = os.path.join(ROOT, 'work', 'extracted', 'PS3_GAME', 'USRDIR', 'EBOOT.elf')
UI_DIR = os.path.join(ROOT, 'work', 'ui')
CANDIDATES = os.path.join(UI_DIR, 'eboot_ui_candidates.jsonl')

POOL_START = 0x5FA430
POOL_END_HINT = 0x64A750  # 0x64a6a8 autosave message ends at 0x64a74b; ASCII keys + pointer tables follow
KANJI_TABLE = (0x5FCF10, 0x603438)
NUMBER_TABLE = (0x5FC548, 0x5FCEC0)
CHAR_TABLES = [
    (0x632760, 0x6327B8, 'punct'),
    (0x633818, 0x634048, 'kana_digits_fw'),
    (0x6340B8, 0x634210, 'hiragana'),
    (0x634220, 0x6343C0, 'alpha_fw_ascii'),
]
TABLES = [
    ('T1_tutorial', 0x820EDC, 512),
    ('T2_main_ui', 0x8216F4, 8216),
    ('T3_scenario', 0x829A54, 452),
    ('T4_system', 0x82AD4C, 71),
    ('T5_names', 0x7C0738, 3953),
    ('T6_misc', 0x7C4574, 276),
]
PPU_HASH = 'PPU-e618fd4c336378dec30f67d4c9441ef23475de2e'

# (start, end, region, base_class)
REGIONS = [
    (0x5FA430, 0x5FC548, 'tutorial_1', 'tutorial'),
    (0x5FC548, 0x5FCEC0, 'number_table', None),
    (0x5FCEC0, 0x5FCF10, 'misc_5fcec0', 'debug'),
    (0x5FCF10, 0x603438, 'name_kanji_table', None),
    (0x603438, 0x6034C0, 'item_sell_system', 'system'),
    (0x6034C0, 0x603C00, 'equip_effect_help', 'help'),
    (0x603C00, 0x604A60, 'skill_battle_help', 'help'),
    (0x604A60, 0x605A00, 'officer_settings_help', 'help'),
    (0x605A00, 0x605C00, 'ui_messages_1', 'system'),
    (0x605C00, 0x605FE8, 'movie_music_titles', 'name'),
    (0x605FE8, 0x6064F8, 'character_profiles', 'help'),
    (0x6064F8, 0x606588, 'unlock_descriptions', 'help'),
    (0x606588, 0x607698, 'ui_messages_1', 'system'),
    (0x607698, 0x609558, 'ui_messages_2', 'system'),
    (0x609558, 0x609930, 'facility_readings', 'reading'),
    (0x609930, 0x60C5E0, 'ui_messages_3', 'system'),
    (0x60C5E0, 0x60D7E8, 'gift_rare_ui', 'system'),
    (0x60D7E8, 0x60EAF0, 'mode_menu_desc', 'help'),
    (0x60EAF0, 0x614C08, 'tutorial_2', 'tutorial'),
    (0x614C08, 0x614C90, 'misc_614c08', 'event'),
    (0x614C90, 0x618FE8, 'event_progress', 'event'),
    (0x618FE8, 0x61A5B0, 'shop_dialogue', 'event'),
    (0x61A5B0, 0x61A600, 'ui_messages_4', 'system'),
    (0x61A600, 0x624060, 'person_names', 'name'),
    (0x624060, 0x6241C8, 'army_names', 'name'),
    (0x6241C8, 0x627A20, 'battle_names', 'name'),
    (0x627A20, 0x627F80, 'item_names_readings', 'menu'),
    (0x627F80, 0x628430, 'place_names', 'name'),
    (0x628430, 0x6285B8, 'mode_object_labels', 'menu'),
    (0x6285B8, 0x629E58, 'scenario_titles', 'name'),
    (0x629E58, 0x62A490, 'place_names_2', 'name'),
    (0x62A490, 0x62C000, 'battle_tutorial', 'tutorial'),
    (0x62C000, 0x62C800, 'help_topics', 'help'),
    (0x62D8F8, 0x62D910, 'product_title', 'name'),
    (0x62D9F0, 0x62DAA0, 'debug_labels', 'debug'),
    (0x62DAA0, 0x633818, 'binary_region', None),
    (0x634550, 0x634660, 'status_labels', 'menu'),
    (0x634710, 0x634880, 'debug_msgs', 'debug'),
    (0x635C70, 0x635D80, 'debug_msgs_2', 'debug'),
    (0x636930, 0x636A70, 'debug_msgs_3', 'debug'),
    (0x636A70, 0x637340, 'officer_names', 'name'),
    (0x649608, 0x649648, 'product_title_2', 'name'),
    (0x649648, 0x64A4C0, 'system_save', 'system'),
    (0x64A4C0, 0x64A5B0, 'save_labels', 'menu'),
    (0x64A5B0, 0x64A750, 'system_trophy_dl', 'system'),
]

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass


def kind(c: str) -> str:
    o = ord(c)
    if 0x20 <= o <= 0x7E:
        return 'ascii'
    if c in '\n\t':
        return 'ctl'
    if 0x00A0 <= o <= 0x00FF:
        return 'sym'  # × ± ÷ ° etc.
    if 0x3040 <= o <= 0x309F:
        return 'hira'
    if 0x30A0 <= o <= 0x30FF:
        return 'kata'
    if 0x31F0 <= o <= 0x31FF:
        return 'kata'
    if 0x4E00 <= o <= 0x9FFF:
        return 'kanji'
    if 0x3000 <= o <= 0x303F:
        return 'jppunct'
    if 0x3200 <= o <= 0x33FF:
        return 'sym'  # ㌔ etc. CJK compatibility
    if 0xFF01 <= o <= 0xFF5E:
        return 'fwascii'
    if 0xFFE0 <= o <= 0xFFE6:
        return 'fwascii'  # ￥ etc.
    if 0xFF61 <= o <= 0xFF9F:
        return 'hw'
    if 0xE000 <= o <= 0xE0FF:
        return 'pua'
    if 0x2000 <= o <= 0x2FFF:
        return 'sym'
    return 'other'


ALLOWED = {'ascii', 'ctl', 'hira', 'kata', 'kanji', 'jppunct', 'fwascii', 'hw', 'pua', 'sym'}
JP_KINDS = {'hira', 'kata', 'kanji'}
KANA_KINDS = {'hira', 'kata'}

PCT_RE = re.compile(r'%[-+ #0-9.*]*[sdifuxXc]')
BRACKET_RE = re.compile(r'\[[^\]\n]{1,12}\]')
PUA_RE = re.compile(r'[\ue000-\ue0ff]')


def text_info(t: str):
    ks = [kind(c) for c in t]
    cnt = collections.Counter(ks)
    jp = cnt['hira'] + cnt['kata'] + cnt['kanji']
    return {
        'ks': ks, 'cnt': cnt, 'jp': jp,
        'valid': all(k in ALLOWED for k in ks),
        'has_kanji': cnt['kanji'] > 0,
        'has_kana': cnt['hira'] + cnt['kata'] > 0,
        'has_ascii': cnt['ascii'] > 0,
        'has_fw_ascii': cnt['fwascii'] > 0,
        'has_hw_kana': cnt['hw'] > 0,
        'has_pua': cnt['pua'] > 0,
        'pua_codes': [f'U+{ord(c):04X}' for c in sorted(set(ch for ch in t if kind(ch) == 'pua'))],
    }


def is_textlike(t: str) -> bool:
    """Strict Japanese text candidate: valid cp932 chars in allowed classes, >=1 real
    Japanese char (hira/kata/kanji), and not dominated by halfwidth kana."""
    inf = text_info(t)
    if not inf['valid'] or inf['jp'] == 0:
        return False
    if inf['has_hw_kana'] and inf['cnt']['hw'] > max(1, len(t) // 3):
        return False
    return True


def is_kana_only(t: str) -> bool:
    return bool(t) and all(kind(c) in KANA_KINDS or c in 'ー・' for c in t)


def short_label(t: str) -> bool:
    """Menu-label heuristic: short, single line, no sentence punctuation/verb ending."""
    if '\n' in t or len(t) > 12:
        return False
    if any(x in t for x in ('%', '。', '？', '?', '！', '!', '、', '[ss]', '[se]', '[sa]')):
        return False
    if kind(t[0]) == 'pua' or t.startswith(('（', '「', '『', '[', '・', '※', '＊')):
        return False
    if t.endswith(('ます', 'です', 'ください', 'ません', 'ました', 'でしょう', 'しよう', 'する', 'なる', 'できる', 'している', 'います', '下さい')):
        return False
    if any(x in t for x in ('します', 'してください', 'できます', 'できません', 'しています', 'あります', 'ございます')):
        return False
    return True


INTERNAL_RE = re.compile(r'^(イベント進行メッセージ[0-9０-９]+|開発チュートリアル[0-9０-９]+)$')
MSGKEY_RE = re.compile(r'((メッセージ|おわり|あまり)[0-9０-９]+|おわり)$')
PLACEHOLDER_RE = re.compile(r'^イベント進行メッセージ[0-9０-９]+$')
DEBUG_TEXT_RE = re.compile(r'^(エラー：人物が不正（仮）|大名設定なし|ココにイベントタイトル|イベントメッセージウィンドウデバッグ|配置OK|配置ダメ|無効ゲート|無効場所|入力なし|無効軍勢名|無効勢力名|箱庭下地番号%02d|名前ID : %03d|座標\(%02d, %02d\)|種類 : %d|エリア区分 : %03d|高さ : %03d|3D座標 : x:%\.2f, y:%\.2f, z:%\.2f|%d年$|%sが既に滅亡した勢力|しかも%sは武家屋敷)')
PLACEHOLDER_NAME_RE = re.compile(r'^地名[0-9０-９]+$')
DUMMY_RE = re.compile(r'^ダミー[0-9０-９]*$')
DIALOG_KEY_RE = re.compile(r'^(名乗り|勝利|救援感謝|敵将撃破|千人撃破賞賛|敵将撃破賞賛|拠点制圧|特殊攻撃|無双奥義・皆伝攻撃|戦闘開始返答|ダミー)[0-9０-９]+$')


def region_of(off: int):
    for lo, hi, name, base in REGIONS:
        if lo <= off < hi:
            return name, base
    return 'unmapped', None


def classify(text: str, off: int, tables: list):
    """Return (class, subclass, translatable, likely_internal, region, notes)."""
    t = text
    region, base = region_of(off)
    inf = text_info(t)
    kana_only = is_kana_only(t)
    notes = []

    # ---- debug/placeholder strings first (any region) -------------------
    if PLACEHOLDER_RE.match(t):
        return 'debug', 'placeholder_event_message', False, True, region, []
    if PLACEHOLDER_NAME_RE.match(t):
        return 'debug', 'placeholder_place_name', False, True, region, []
    if DEBUG_TEXT_RE.match(t):
        return 'debug', 'debug_message', False, True, region, []
    if t == '（曲名不要）' or DUMMY_RE.match(t):
        return 'debug', 'placeholder_dummy', False, True, region, []
    if DIALOG_KEY_RE.match(t):
        return 'event', 'dialogue_key', True, True, region, ['dialogue/voice key label']
    if off in (0x62D8F8, 0x649608, 0x64A4A0):
        return 'name', 'product_title', False, False, region, ['game title; keep as-is']
    if region == 'movie_music_titles':
        return 'name', 'title', True, False, region, ['movie/music/battle title']
    if region == 'character_profiles':
        return 'help', 'profile', True, False, region, ['officer profile text']
    if region == 'unlock_descriptions':
        return 'help', 'description', True, False, region, []
    if region == 'item_names_readings':
        if kana_only:
            return 'reading', 'item_reading', False, False, region, []
        return 'menu', 'item_name', True, False, region, []
    if region == 'facility_readings':
        if kana_only:
            return 'reading', 'facility_reading', False, False, region, []
        return 'menu', 'facility_name', True, False, region, []
    if region == 'mode_object_labels':
        return 'menu', 'label', True, False, region, []
    if region == 'army_names':
        return 'name', 'army_name', True, False, region, []

    # ---- special tables / regions --------------------------------------
    if region == 'number_table':
        return 'non_ui', 'number_table', False, False, region, ['T1 tail numeric strings 209..511']
    if region == 'name_kanji_table':
        return 'non_ui', 'name_kanji', False, False, region, ['JIS kanji table for name input']
    if region in ('misc_5fcec0', 'debug_labels', 'debug_msgs', 'debug_msgs_2', 'debug_msgs_3'):
        return 'debug', 'debug_message', False, True, region, []
    if region in ('product_title', 'product_title_2'):
        return 'name', 'product_title', False, False, region, ['game title; keep as-is']
    if region == 'person_names':
        if kana_only:
            return 'reading', 'person_reading', False, False, region, []
        return 'name', 'person_name', True, False, region, []
    if region == 'battle_names':
        return 'name', 'battle_name', True, False, region, []
    if region in ('place_names', 'place_names_2'):
        if kana_only:
            return 'reading', 'place_reading', False, False, region, []
        return 'name', 'place_name', True, False, region, []
    if region == 'scenario_titles':
        if kana_only:
            return 'reading', 'reading', False, False, region, []
        return 'name', 'scenario_title', True, False, region, []
    if region == 'officer_names':
        return 'name', 'person_name', True, False, region, []

    # ---- generic debug / placeholder detection --------------------------
    if MSGKEY_RE.search(t) and len(t) <= 32 and not any(x in t for x in ('。', '！', '？', '、', '\n')):
        # e.g. 開発チュートリアル３おわり / 移築終わりメッセージ１ / 撤去あまり２
        return 'tutorial', 'message_key_or_title', True, True, region, ['looks like internal message key or tutorial title']

    has_pct = bool(PCT_RE.search(t))
    if has_pct:
        if region in ('tutorial_1', 'tutorial_2', 'battle_tutorial'):
            return 'template', 'tutorial_template', True, False, region, []
        if region in ('event_progress', 'shop_dialogue'):
            return 'template', 'event_template', True, False, region, []
        if region in ('equip_effect_help', 'skill_battle_help', 'officer_settings_help', 'mode_menu_desc', 'unlock_descriptions', 'character_profiles'):
            return 'template', 'help_template', True, False, region, []
        return 'template', 'message_template', True, False, region, []

    # ---- region-based defaults -----------------------------------------
    if region == 'tutorial_1':
        if t.startswith('開発チュートリアル'):
            return 'tutorial', 'tutorial_title', True, False, region, []
        return 'tutorial', 'tutorial_message', True, False, region, []
    if region == 'tutorial_2':
        return 'tutorial', 'tutorial_message', True, False, region, []
    if region == 'battle_tutorial':
        return 'tutorial', 'battle_tutorial', True, False, region, []
    if region == 'help_topics':
        if short_label(t):
            return 'help', 'help_topic_title', True, False, region, []
        return 'help', 'help_topic_body', True, False, region, []
    if region == 'event_progress':
        return 'event', 'event_progress', True, False, region, []
    if region == 'shop_dialogue':
        return 'event', 'shop_dialogue', True, False, region, []

    # ---- content-driven classes for UI / system / help regions ----------
    if region in ('equip_effect_help', 'skill_battle_help', 'officer_settings_help', 'mode_menu_desc'):
        if inf['has_pua'] and len(t) <= 40 and not any(x in t for x in ('。', '？', '?', '！', '!', '\n')):
            return 'menu', 'button_guide', True, False, region, ['button prompt / operation guide']
        if region == 'mode_menu_desc' and t.endswith(('せよ', 'しろ', 'させよ')):
            return 'system', 'mission_objective', True, False, region, []
        if short_label(t):
            return 'menu', 'label', True, False, region, []
        # dialog-like
        if any(x in t for x in ('？', '?', 'よろしい', 'してください', 'できません', 'しますか', 'ください。', '中止します')) or t.endswith(('ます', 'です', 'ください', 'ません', 'ました')):
            return 'system', 'dialog_or_message', True, False, region, []
        if 'チュートリアル' in t:
            return 'tutorial', 'tutorial_message', True, False, region, []
        return 'help', 'description', True, False, region, []
    if region in ('item_sell_system',):
        return 'system', 'dialog_or_message', True, False, region, []

    # ui_messages_1 / ui_messages_2 / gift_rare_ui / system_save / system_trophy_dl / save_labels
    if region in ('save_labels',):
        if has_pct:
            return 'template', 'label_template', True, False, region, []
        if short_label(t):
            return 'menu', 'label', True, False, region, []
        return 'system', 'dialog_or_message', True, False, region, []
    if region in ('ui_messages_1', 'ui_messages_2', 'ui_messages_3', 'gift_rare_ui', 'system_save', 'system_trophy_dl'):
        if has_pct:
            return 'template', 'message_template', True, False, region, []
        if 'チュートリアル' in t:
            return 'tutorial', 'tutorial_message', True, False, region, []
        if inf['has_pua'] and len(t) <= 40 and not any(x in t for x in ('。', '？', '?', '！', '!', '\n')):
            return 'menu', 'button_guide', True, False, region, ['button prompt / operation guide']
        if short_label(t):
            return 'menu', 'label', True, False, region, []
        is_dialog = any(x in t for x in ('？', '?', 'よろしい', 'しますか', 'ですか', 'ください', 'できません', 'ありません', 'しました', 'ます', 'です', 'ません', 'ました', 'エラー', '不足', '戻ります', '中止'))
        if is_dialog:
            return 'system', 'dialog_or_message', True, False, region, []
        return 'system', 'message', True, False, region, []

    # fallback: unmapped / misc -> content rules
    if has_pct:
        return 'template', 'message_template', True, False, region, ['unmapped region; content-classified']
    if short_label(t):
        return 'menu', 'label', True, False, region, ['unmapped region; content-classified']
    if 'チュートリアル' in t:
        return 'tutorial', 'tutorial_message', True, False, region, ['unmapped region; content-classified']
    is_dialog = any(x in t for x in ('？', '?', 'よろしい', 'しますか', 'ですか', 'ください', 'できません', 'ありません', 'しました', 'ます', 'です', 'ません', 'ました'))
    if is_dialog:
        return 'system', 'dialog_or_message', True, False, region, ['unmapped region; content-classified']
    return 'system', 'message', True, False, region, ['unmapped region; content-classified']


def parse_elf(d):
    e_phoff = struct.unpack_from('>Q', d, 0x20)[0]
    e_phentsize, e_phnum = struct.unpack_from('>HH', d, 0x36)
    delta = None
    segs = []
    for i in range(e_phnum):
        off = e_phoff + i * e_phentsize
        p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = struct.unpack_from('>IIQQQQQQ', d, off)
        if p_type == 1:
            segs.append({'p_offset': p_offset, 'p_vaddr': p_vaddr, 'p_filesz': p_filesz, 'p_memsz': p_memsz})
            if delta is None and p_offset <= POOL_START < p_offset + p_filesz:
                delta = p_vaddr - p_offset
    e_shoff = struct.unpack_from('>Q', d, 0x28)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from('>HHH', d, 0x3A)
    shstr = b''
    shdrs = []
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        name_off, sh_type, sh_flags, sh_addr, sh_offset, sh_size = struct.unpack_from('>IIQQQQ', d, off)
        shdrs.append({'name_off': name_off, 'type': sh_type, 'flags': sh_flags, 'addr': sh_addr, 'off': sh_offset, 'size': sh_size})
    st = shdrs[e_shstrndx]
    shstr = d[st['off']:st['off'] + st['size']]
    def nm(n):
        e = shstr.find(b'\0', n)
        return shstr[n:e].decode('latin1')
    for s in shdrs:
        s['name'] = nm(s['name_off'])
    sh12 = next(s for s in shdrs if s['off'] <= POOL_START < s['off'] + s['size'])
    return {'delta': delta, 'segs': segs, 'shdr12': sh12, 'shdrs': shdrs}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--outdir', default=UI_DIR)
    args = ap.parse_args()
    outdir = args.outdir
    os.makedirs(outdir, exist_ok=True)

    d = open(EBOOT, 'rb').read()
    elf = parse_elf(d)
    delta = elf['delta']
    assert delta == 0x10000, f'unexpected VA delta {delta:#x}'
    sh = elf['shdr12']
    ro_start, ro_end = sh['off'], sh['off'] + sh['size']
    print(f'EBOOT.elf size={len(d)} sha256={hashlib.sha256(d).hexdigest()}')
    print(f'rodata section {sh["name"]!r}: file {ro_start:#x}-{ro_end:#x} ({sh["size"]} B), VA delta={delta:#x}')

    # ---- NUL-delimited chunks in rodata ---------------------------------
    chunks = []  # (start, end, text, pad_nuls)
    start = ro_start
    for i in range(ro_start, ro_end):
        if d[i] == 0:
            if i > start:
                chunks.append([start, i])
            start = i + 1
    if start < ro_end:
        chunks.append([start, ro_end])
    # pad_nuls: NULs between this chunk end and next chunk start (1 delimiter + padding)
    for idx, c in enumerate(chunks):
        nxt = chunks[idx + 1][0] if idx + 1 < len(chunks) else ro_end
        c.append(nxt - c[1] - 1)
    decoded = []
    for s, e, pad in chunks:
        raw = d[s:e]
        try:
            t = raw.decode('cp932')
        except UnicodeDecodeError:
            t = None
        decoded.append({'start': s, 'end': e, 'pad': pad, 'raw': raw, 'text': t})

    # ---- pointer tables + references ------------------------------------
    refs = collections.defaultdict(list)  # VA -> [aligned file offsets]
    for off in range(0, len(d) - 3, 4):
        v = struct.unpack_from('>I', d, off)[0]
        if 0x5FA430 + delta <= v < 0x650000 + delta:
            refs[v].append(off)
    tables_meta = []
    table_hits = collections.defaultdict(list)  # target file offset -> [(table, index)]
    for name, addr, n in TABLES:
        vals = [struct.unpack_from('>I', d, addr + i * 4)[0] for i in range(n)]
        good, bad = 0, 0
        for i, v in enumerate(vals):
            fo = v - delta
            if 0x5bedc0 <= fo < 0x64fc98 and d[fo - 1] == 0:
                good += 1
                table_hits[fo].append((name, i))
            else:
                bad += 1
        tables_meta.append({'name': name, 'data_offset': hex(addr), 'entries': n, 'unique_targets': len(set(vals)),
                            'valid_start_targets': good, 'bad': bad,
                            'target_min': hex(min(v - delta for v in vals)), 'target_max': hex(max(v - delta for v in vals))})

    # ---- strings that start right after binary data (pointer-referenced) ---
    # A few strings are packed after non-NUL data (e.g. 0x62d9f0 無効ゲート follows
    # a 16-byte table with no NUL separator).  Accept them when a data/pointer
    # reference targets the exact start and the bytes from there form valid text.
    chunk_starts = sorted(c['start'] for c in decoded)
    import bisect as _bisect
    extras = []
    for va in refs:
        fo = va - delta
        if not (POOL_START <= fo < POOL_END_HINT):
            continue
        i = _bisect.bisect_right(chunk_starts, fo) - 1
        if i >= 0 and chunk_starts[i] == fo:
            continue  # already a NUL-boundary chunk
        if i >= 0 and chunk_starts[i] < fo < decoded[i]['end']:
            # interior of an existing chunk: only accept when that chunk is binary
            # (e.g. 0x62d9f0 無効ゲート follows a 16-byte table inside a non-text chunk)
            ct = decoded[i].get('text')
            if ct is not None and is_textlike(ct):
                continue
        end = d.find(b'\0', fo, fo + 400)
        if end < 0:
            continue
        try:
            t = d[fo:end].decode('cp932')
        except UnicodeDecodeError:
            continue
        if not is_textlike(t) or len(t) < 2:
            continue
        nz = len(d[end:]) - len(d[end:].lstrip(b'\0'))
        extras.append({'start': fo, 'end': end, 'pad': max(0, nz - 1), 'raw': d[fo:end], 'text': t,
                       'boundary': 'pointer_after_binary'})
    if extras:
        print(f'pointer-boundary extra strings: {[(hex(x["start"]), x["text"][:20]) for x in extras]}')
        decoded.extend(extras)
        decoded.sort(key=lambda c: c['start'])

    # ---- pool bounds -----------------------------------------------------
    main_candidates = []
    for c in decoded:
        t = c['text']
        if t is None:
            c['kind'] = 'other'
            continue
        c['kind'] = 'text' if is_textlike(t) else 'other'
    # last textlike chunk before 0x64b000
    text_chunks = [c for c in decoded if c['kind'] == 'text' and POOL_START <= c['start'] < POOL_END_HINT]
    pool_end = max(c['end'] for c in text_chunks)
    print(f'pool: {POOL_START:#x}..{pool_end:#x}; textlike chunks in pool window: {len(text_chunks)}')

    # ---- classify every chunk in the pool window -------------------------
    main_rows, other_rows = [], []
    rows_by_offset = {}
    binary_junk = []
    for c in decoded:
        s, e, t = c['start'], c['end'], c['text']
        if t is None or not (POOL_START <= s < pool_end):
            continue
        inf = text_info(t)
        kana_only = is_kana_only(t)
        # special pools
        if KANJI_TABLE[0] <= s < KANJI_TABLE[1]:
            ok = (len(t) == 1 and kind(t[0]) == 'kanji' and c['pad'] == 6 and s % 8 == 0)
            other_rows.append({'offset': s, 'va': s + delta, 'bytes': e - s, 'chars': 1, 'text': t,
                               'class': 'non_ui', 'subclass': 'name_kanji', 'translatable': False,
                               'region': 'name_kanji_table', 'stride8': ok, 'pad_nuls': c['pad'],
                               'ref_count': len(refs.get(s + delta, [])), 'in_tables': [x[0] for x in table_hits.get(s, [])]})
            continue
        if NUMBER_TABLE[0] <= s < NUMBER_TABLE[1]:
            other_rows.append({'offset': s, 'va': s + delta, 'bytes': e - s, 'chars': len(t), 'text': t,
                               'class': 'non_ui', 'subclass': 'number_table', 'translatable': False,
                               'region': 'number_table', 'stride8': (c['pad'] == 7 - (len(t) - 1)), 'pad_nuls': c['pad'],
                               'ref_count': len(refs.get(s + delta, [])), 'in_tables': [x[0] for x in table_hits.get(s, [])]})
            continue
        char_tab = None
        for lo, hi, nm in CHAR_TABLES:
            if lo <= s < hi:
                char_tab = nm
                break
        if char_tab is not None and ((len(t) == 1 and not (0x20 <= ord(t[0]) <= 0x7E)) or t == '%02x'):
            other_rows.append({'offset': s, 'va': s + delta, 'bytes': e - s, 'chars': len(t), 'text': t,
                               'class': 'non_ui', 'subclass': f'char_table:{char_tab}', 'translatable': False,
                               'region': f'char_table_{char_tab}', 'stride8': (c['pad'] == 6 and s % 8 == 0), 'pad_nuls': c['pad'],
                               'ref_count': len(refs.get(s + delta, [])), 'in_tables': [x[0] for x in table_hits.get(s, [])]})
            continue
        if region_of(s)[0] == 'binary_region':
            if is_textlike(t):
                binary_junk.append({'offset': hex(s), 'text': t[:40]})
            continue
        if not is_textlike(t):
            if all(0x20 <= ord(ch) <= 0x7E or kind(ch) == 'sym' for ch in t):
                other_rows.append({'offset': s, 'va': s + delta, 'bytes': e - s, 'chars': len(t), 'text': t,
                                   'class': 'non_ui', 'subclass': 'ascii', 'translatable': False,
                                   'region': 'ascii_in_pool', 'ref_count': len(refs.get(s + delta, [])),
                                   'in_tables': [x[0] for x in table_hits.get(s, [])]})
            continue
        cls, sub, transl, likely_internal, region, notes = classify(t, s, table_hits.get(s, []))
        pct = PCT_RE.findall(t)
        brackets = BRACKET_RE.findall(t)
        pua = inf['pua_codes']
        ref_list = refs.get(s + delta, [])
        th = table_hits.get(s, [])
        row = {
            'offset': s,
            'va': s + delta,
            'bytes': e - s,
            'chars': len(t),
            'text': t,
            'class': cls,
            'subclass': sub,
            'translatable': transl,
            'likely_internal': likely_internal,
            'region': region,
            'ref_count': len(ref_list),
            'in_tables': [x[0] for x in th],
            'table_positions': [{'table': x[0], 'index': x[1]} for x in th[:6]],
            'ref_data_offsets': [hex(x) for x in ref_list[:8]],
            'align8': (s % 8 == 0),
            'pad_nuls': c['pad'],
            'boundary': c.get('boundary', 'nul'),
            'newline': '\n' in t,
            'newline_count': t.count('\n'),
            'has_pct': bool(pct),
            'pct_tokens': pct,
            'has_ss': '[ss]' in t,
            'has_se': '[se]' in t,
            'has_sa': '[sa]' in t,
            'brackets': brackets,
            'has_pua': inf['has_pua'],
            'pua_codes': pua,
            'kana_only': kana_only,
            'has_kanji': inf['has_kanji'],
            'has_ascii': inf['has_ascii'],
            'has_fw_ascii': inf['has_fw_ascii'],
            'has_hw_kana': inf['has_hw_kana'],
            'notes': notes,
        }
        main_rows.append(row)
        rows_by_offset[s] = row

    # ---- dedupe within main inventory ------------------------------------
    first_by_text = {}
    counts = collections.Counter(r['text'] for r in main_rows)
    for r in main_rows:
        t = r['text']
        if t not in first_by_text:
            first_by_text[t] = r['offset']
        r['dup_group'] = first_by_text[t]
        r['dup_count'] = counts[t]
        r['dup_index'] = 0
    seen = collections.Counter()
    for r in main_rows:
        seen[r['text']] += 1
        r['dup_index'] = seen[r['text']] - 1
    for i, r in enumerate(main_rows):
        r['id'] = f'EUI-{i + 1:05d}'

    main_rows.sort(key=lambda r: r['offset'])
    other_rows.sort(key=lambda r: r['offset'])

    other_all = other_rows
    other_all.sort(key=lambda r: r['offset'])

    # ---- junk textlike outside pool window --------------------------------
    junk_text = [c for c in decoded if c['kind'] == 'text' and not (POOL_START <= c['start'] < POOL_END_HINT)]
    junk_outside_pool_end = [c for c in junk_text if c['start'] >= POOL_END_HINT]
    junk_before_pool = [c for c in junk_text if c['start'] < POOL_START]
    # ASCII/other junk outside pool is not enumerated individually (counted only)
    nontext_other = [c for c in decoded if c['kind'] != 'text' and not (POOL_START <= c['start'] <= pool_end) and c['text'] is not None]

    # ---- coarse scan comparison ------------------------------------------
    coarse = [json.loads(l) for l in open(CANDIDATES, encoding='utf-8') if l.strip()]
    coarse_copy = os.path.join(outdir, 'eboot_ui_candidates_coarse.jsonl')
    if not os.path.exists(coarse_copy):
        shutil.copy2(CANDIDATES, coarse_copy)

    def find_formal_at(off):
        return rows_by_offset.get(off)

    # interior map: offset -> row for coarse starts inside a formal string
    starts = sorted(rows_by_offset.keys())
    import bisect
    def covering_row(off):
        i = bisect.bisect_right(starts, off) - 1
        if i < 0:
            return None
        r = rows_by_offset[starts[i]]
        if r['offset'] <= off < r['offset'] + r['bytes']:
            return r
        return None

    diff_rows = []
    matched_exact = 0
    interior = []
    false_pos = []
    in_other = []
    weird = []
    coarse_matched_offsets = set()
    for c in coarse:
        off = c['offset']
        f = find_formal_at(off)
        if f is not None:
            matched_exact += 1
            coarse_matched_offsets.add(off)
            diff_rows.append({'offset': off, 'coarse_text': c['text'], 'status': 'matched_exact',
                              'formal_id': f['id'], 'formal_text': f['text'], 'formal_class': f['class'],
                              'text_equal': c['text'] == f['text']})
            continue
        r = covering_row(off)
        if r is not None:
            interior.append({'offset': off, 'coarse_text': c['text'], 'formal_id': r['id'], 'formal_text': r['text'],
                             'formal_class': r['class'], 'delta_inside': off - r['offset']})
            diff_rows.append({'offset': off, 'coarse_text': c['text'], 'status': 'interior_start',
                              'formal_id': r['id'], 'formal_text': r['text']})
            continue
        # check other pools at exact offset
        o = next((x for x in other_all if x['offset'] == off), None)
        if o is not None:
            in_other.append({'offset': off, 'coarse_text': c['text'], 'other_subclass': o['subclass'], 'other_text': o['text']})
            diff_rows.append({'offset': off, 'coarse_text': c['text'], 'status': 'other_pool_exact',
                              'other_subclass': o['subclass'], 'other_text': o['text']})
            continue
        # is the offset anywhere inside an other-pool row?
        false_pos.append({'offset': off, 'text': c['text'], 'chars': c['chars'], 'kana_only': c.get('kana_only', False),
                          'reason': 'no formal string starts at this offset (binary/junk or mid-string fragment)'})
        diff_rows.append({'offset': off, 'coarse_text': c['text'], 'status': 'false_positive'})

    # NOTE: the R1 coarse scan (tools/mt/ui_calibration.py) DEDUPES BY TEXT, keeping the
    # first offset.  The formal inventory keeps every occurrence (with dup_group/dup_count).
    # So a formal row whose offset is not in coarse but whose text IS in coarse is a
    # duplicate occurrence, not a missed string.
    coarse_texts = {}
    for c in coarse:
        coarse_texts.setdefault(c['text'], c['offset'])
    formal_texts = set(r['text'] for r in main_rows)

    duplicate_occ = []
    missed = []
    for r in main_rows:
        if r['offset'] in coarse_matched_offsets:
            continue
        # is it covered by an interior coarse start? (coarse started mid-string; still "covered")
        covered = any(ir['formal_id'] == r['id'] for ir in interior)
        if covered:
            continue
        if r['text'] in coarse_texts:
            duplicate_occ.append({
                'formal_id': r['id'], 'offset': r['offset'], 'text': r['text'], 'chars': r['chars'],
                'class': r['class'], 'subclass': r['subclass'],
                'coarse_first_offset': coarse_texts[r['text']],
                'dup_count': r['dup_count'],
            })
            continue
        missed.append({
            'formal_id': r['id'], 'offset': r['offset'], 'text': r['text'], 'chars': r['chars'],
            'class': r['class'], 'subclass': r['subclass'], 'region': r['region'],
            'bytes': r['bytes'],
            'reason': 'coarse has no row with this text (short <4 bytes, PUA-prefixed, or symbol/printable-ratio rule)',
        })

    # texts present in coarse but nowhere in the formal main inventory
    coarse_only = [{'offset': c['offset'], 'text': c['text'], 'chars': c['chars']} for c in coarse if c['text'] not in formal_texts]
    formal_only_unique = [t for t in formal_texts if t not in coarse_texts]

    # formal rows matched by coarse but with text differences (e.g. PUA-stripped?)
    text_diff = [dr for dr in diff_rows if dr['status'] == 'matched_exact' and not dr.get('text_equal')]

    # ---- stats ------------------------------------------------------------
    def stat(rows):
        n = len(rows)
        ch = sum(r['chars'] for r in rows)
        uniq = {}
        for r in rows:
            uniq.setdefault(r['text'], r)
        return {'rows': n, 'chars': ch, 'unique_texts': len(uniq), 'unique_chars': sum(len(t) for t in uniq)}

    by_class = collections.defaultdict(list)
    for r in main_rows:
        by_class[r['class']].append(r)
    class_stats = {}
    for cls in sorted(by_class):
        rows = by_class[cls]
        st = stat(rows)
        st['translatable_rows'] = sum(1 for r in rows if r['translatable'])
        st['translatable_chars'] = sum(r['chars'] for r in rows if r['translatable'])
        st['subclasses'] = dict(collections.Counter(r['subclass'] for r in rows))
        st['likely_internal_rows'] = sum(1 for r in rows if r['likely_internal'])
        class_stats[cls] = st

    translatable_rows = [r for r in main_rows if r['translatable']]
    reading_rows = [r for r in main_rows if r['class'] == 'reading']
    debug_rows = [r for r in main_rows if r['class'] == 'debug']
    main_stat = stat(main_rows)
    trans_stat = stat(translatable_rows)
    other_stat = stat(other_all)

    token_stats = {
        'rows_with_pct': sum(1 for r in main_rows if r['has_pct']),
        'chars_with_pct': sum(r['chars'] for r in main_rows if r['has_pct']),
        'rows_with_ss': sum(1 for r in main_rows if r['has_ss']),
        'rows_with_se': sum(1 for r in main_rows if r['has_se']),
        'rows_with_sa': sum(1 for r in main_rows if r['has_sa']),
        'rows_with_bracket': sum(1 for r in main_rows if r['brackets']),
        'rows_with_newline': sum(1 for r in main_rows if r['newline']),
        'rows_with_pua': sum(1 for r in main_rows if r['has_pua']),
        'rows_with_hw_kana': sum(1 for r in main_rows if r['has_hw_kana']),
        'rows_kana_only': sum(1 for r in main_rows if r['kana_only']),
        'rows_unreferenced': sum(1 for r in main_rows if r['ref_count'] == 0),
        'rows_referenced': sum(1 for r in main_rows if r['ref_count'] > 0),
        'rows_in_t1': sum(1 for r in main_rows if 'T1_tutorial' in r['in_tables']),
        'rows_in_t2': sum(1 for r in main_rows if 'T2_main_ui' in r['in_tables']),
        'rows_in_t3': sum(1 for r in main_rows if 'T3_scenario' in r['in_tables']),
        'rows_in_t4': sum(1 for r in main_rows if 'T4_system' in r['in_tables']),
        'rows_in_t5': sum(1 for r in main_rows if 'T5_names' in r['in_tables']),
        'rows_in_t6': sum(1 for r in main_rows if 'T6_misc' in r['in_tables']),
        'pct_token_counts': dict(collections.Counter(tok for r in main_rows for tok in r['pct_tokens'])),
        'bracket_tag_counts': dict(collections.Counter(tag for r in main_rows for tag in r['brackets']).most_common(30)),
    }

    region_stats = {}
    for reg in sorted(set(r['region'] for r in main_rows)):
        rows = [r for r in main_rows if r['region'] == reg]
        region_stats[reg] = {'rows': len(rows), 'chars': sum(r['chars'] for r in rows),
                             'classes': dict(collections.Counter(r['class'] for r in rows))}
    other_sub = {}
    for sub in sorted(set(r['subclass'] for r in other_all)):
        rows = [r for r in other_all if r['subclass'] == sub]
        other_sub[sub] = {'rows': len(rows), 'chars': sum(r['chars'] for r in rows)}

    diff_summary = {
        'coarse_rows': len(coarse),
        'coarse_chars': sum(c['chars'] for c in coarse),
        'coarse_kana_only': sum(1 for c in coarse if c.get('kana_only')),
        'formal_main_rows': main_stat['rows'],
        'formal_main_chars': main_stat['chars'],
        'formal_main_unique': main_stat['unique_texts'],
        'formal_main_unique_chars': main_stat['unique_chars'],
        'matched_exact': matched_exact,
        'matched_exact_text_equal': sum(1 for dr in diff_rows if dr['status'] == 'matched_exact' and dr.get('text_equal')),
        'matched_exact_text_diff': len(text_diff),
        'interior_start': len(interior),
        'other_pool_exact': len(in_other),
        'false_positive': len(false_pos),
        'duplicate_occurrences': len(duplicate_occ),
        'duplicate_occurrence_chars': sum(x['chars'] for x in duplicate_occ),
        'formal_missed_unique_texts': len(missed),
        'formal_missed_occurrence_rows': len(missed),
        'formal_missed_chars': sum(m['chars'] for m in missed),
        'coarse_only_texts': len(coarse_only),
        'coarse_only_text_rows': len(coarse_only),
        'formal_rows_covered_by_interior': sum(1 for r in main_rows if any(ir['formal_id'] == r['id'] for ir in interior)),
        'text_diff': text_diff,
        'interior': interior,
        'in_other': in_other,
        'false_positives': false_pos,
        'missed': missed,
        'duplicate_occurrences_list': duplicate_occ,
        'coarse_only_texts_list': coarse_only,
        'formal_only_unique_texts': formal_only_unique,
    }

    summary = {
        'source': {'eboot_elf': EBOOT, 'sha256': hashlib.sha256(d).hexdigest(), 'size': len(d),
                   'rodata_section': {'name': sh['name'], 'off': hex(ro_start), 'size': sh['size']},
                   'va_delta': hex(delta), 'pool_start': hex(POOL_START), 'pool_end_exclusive': hex(pool_end)},
        'tables': tables_meta,
        'main_inventory': main_stat,
        'translatable': trans_stat,
        'reading': stat(reading_rows),
        'debug': stat(debug_rows),
        'class_stats': class_stats,
        'token_stats': token_stats,
        'region_stats': region_stats,
        'other_pools': {'total': other_stat, 'by_subclass': other_sub},
        'junk': {'textlike_before_pool': len(junk_before_pool), 'textlike_after_pool_end': len(junk_outside_pool_end),
                 'nontext_other_chunks': len(nontext_other),
                 'binary_region_textlike_skipped': binary_junk,
                 'samples_before': [{'offset': hex(c['start']), 'text': c['text'][:40]} for c in junk_before_pool[:20]],
                 'samples_after': [{'offset': hex(c['start']), 'text': c['text'][:40]} for c in junk_outside_pool_end[:10]]},
        'coarse_diff': {k: v for k, v in diff_summary.items() if k not in ('text_diff', 'interior', 'in_other', 'false_positives', 'missed', 'duplicate_occurrences_list', 'coarse_only_texts_list', 'formal_only_unique_texts')},
    }

    # ---- write files ------------------------------------------------------
    def write_jsonl(path, rows):
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')

    inv_path = os.path.join(outdir, 'eboot_ui_inventory.jsonl')
    other_path = os.path.join(outdir, 'eboot_ui_pool_other.jsonl')
    diff_path = os.path.join(outdir, 'eboot_ui_coarse_diff.json')
    sum_path = os.path.join(outdir, 'eboot_ui_summary.json')
    formal_cand_path = os.path.join(outdir, 'eboot_ui_candidates_formal.jsonl')
    write_jsonl(inv_path, main_rows)
    write_jsonl(other_path, other_all)
    write_jsonl(formal_cand_path, [{'offset': r['offset'], 'text': r['text'], 'chars': r['chars'],
                                    'kana_only': r['kana_only'], 'class': r['class'],
                                    'translatable': r['translatable'], 'id': r['id']} for r in main_rows])
    with open(diff_path, 'w', encoding='utf-8') as f:
        json.dump({'summary': summary['coarse_diff'], **diff_summary}, f, ensure_ascii=False, indent=2)
    with open(sum_path, 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    # human-readable diff samples
    lines = ['# EBOOT UI coarse vs formal diff samples', '']
    lines.append(f'- coarse: {len(coarse)} rows / {sum(c["chars"] for c in coarse)} chars; kana_only={diff_summary["coarse_kana_only"]}')
    lines.append(f'- formal main: {main_stat["rows"]} rows / {main_stat["chars"]} chars; unique={main_stat["unique_texts"]} / {main_stat["unique_chars"]} chars')
    lines.append(f'- matched_exact={matched_exact} (text_equal={diff_summary["matched_exact_text_equal"]}, text_diff={len(text_diff)})')
    lines.append(f'- interior_start={len(interior)}, other_pool_exact={len(in_other)}, false_positive={len(false_pos)}')
    lines.append(f'- coarse dedupes by text (first offset): duplicate_occurrences={len(duplicate_occ)} ({sum(x["chars"] for x in duplicate_occ)} chars)')
    lines.append(f'- truly missed unique texts={len(missed)} (occurrence rows={len(missed)} / {sum(m["chars"] for m in missed)} chars); coarse_only_texts={len(coarse_only)}')
    lines += ['', '## Coarse false positives (sample)', '']
    for x in false_pos[:40]:
        lines.append(f'- `{x["offset"]:#x}` {x["text"]!r} ({x["chars"]} chars)')
    lines += ['', '## Coarse interior starts (sample)', '']
    for x in interior[:30]:
        fr = next(r for r in main_rows if r['id'] == x['formal_id'])
        lines.append(f'- coarse `{x["offset"]:#x}` {x["coarse_text"]!r} -> formal `{x["formal_id"]}` @{fr["offset"]:#x} {x["formal_text"][:60]!r} (delta={x["delta_inside"]})')
    lines += ['', '## Coarse other-pool exact matches (sample)', '']
    for x in in_other[:20]:
        lines.append(f'- `{x["offset"]:#x}` {x["coarse_text"]!r} -> {x["other_subclass"]}')
    lines += ['', '## Duplicate occurrences (formal has them, coarse dedupes by text) (sample)', '']
    for x in duplicate_occ[:25]:
        lines.append(f'- `{x["formal_id"]}` @{x["offset"]:#x} [{x["class"]}/{x["subclass"]}] {x["text"][:60]!r} (coarse first @{x["coarse_first_offset"]:#x})')
    lines += ['', '## Coarse-only texts (false positives / PUA-suffix fragments) (sample)', '']
    for x in coarse_only[:30]:
        lines.append(f'- `{x["offset"]:#x}` {x["text"]!r}')
    lines += ['', '## Formal strings truly missed by coarse (sample, grouped by class/subclass)', '']
    mc = collections.Counter((m['class'], m['subclass']) for m in missed)
    for (cls, sub), n in mc.most_common():
        lines.append(f'- {cls}/{sub}: {n}')
    lines.append('')
    for m in missed[:50]:
        lines.append(f'- `{m["formal_id"]}` @{m["offset"]:#x} [{m["class"]}/{m["subclass"]}] {m["text"][:70]!r}')
    lines += ['', '## Token stats (formal)', '']
    lines.append('```json')
    lines.append(json.dumps({'token_stats': token_stats, 'translatable': trans_stat}, ensure_ascii=False, indent=2))
    lines.append('```')
    with open(os.path.join(outdir, 'eboot_ui_diff_samples.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')

    print(json.dumps(summary['main_inventory'], ensure_ascii=False))
    print(json.dumps(summary['coarse_diff'], ensure_ascii=False, indent=2))
    print('classes:')
    for cls, st in class_stats.items():
        print(f'  {cls:10s} rows={st["rows"]:5d} chars={st["chars"]:6d} uniq={st["unique_texts"]:5d} translatable={st["translatable_rows"]:5d}')
    print('other pools:', json.dumps(other_sub, ensure_ascii=False))
    print('wrote:', inv_path, other_path, diff_path, sum_path, formal_cand_path)


if __name__ == '__main__':
    raise SystemExit(main())
