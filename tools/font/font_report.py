#!/usr/bin/env python3
"""Sengoku Musou 3 Empires (PS3) font analysis + carrier-slot PoC.

Produces:
  work/font/eboot_slot_to_sjis.json     slot -> cp932 table (verified start 0x7F7770)
  work/font/coverage_report.json        JIS/Common-3500 coverage, carrier budget, PoC mapping
  work/font/poc/entry12_poc.bin         entry 12 G1T with 11 redrawn glyphs (same size)
  work/font/poc/page3_poc.dxt5          patched page-3 DXT5 payload
  artifacts/font_preview_atlas.png      four 1024^2 pages + 256^2 ASCII page contact sheet
  artifacts/font_preview_coverage.png   common-3500 coverage bars
  artifacts/font_preview_poc.png        carrier-slot redraw + borrowing sample rendering

Run:  python tools/font/font_report.py
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ktfont as K

ROOT = Path(__file__).resolve().parents[2]
EBOOT = ROOT / "work/extracted/PS3_GAME/USRDIR/EBOOT.elf"
if not EBOOT.exists():
    EBOOT = ROOT / "work/rpcs3/decrypted/EBOOT.elf"
PRIOR = ROOT / "research/prior_font"
OUT = ROOT / "work/font"
ART = ROOT / "artifacts"
POC = OUT / "poc"

# The verified EBOOT character table: 3734 u16 BE cp932 codes.
# 0x7F776C..0x7F776F are 00 00 00 00 (padding); the table begins at 0x7F7770.
TABLE_OFF = 0x7F7770
TABLE_COUNT = 3734
PAGE_SIZE = 1024
CELL = 32
COLS = PAGE_SIZE // CELL  # 32
PER_PAGE = COLS * COLS    # 1024

# ---------------------------------------------------------------------------
# 1. EBOOT character table
# ---------------------------------------------------------------------------
def load_table():
    d = EBOOT.read_bytes()
    codes = [struct.unpack_from(">H", d, TABLE_OFF + i * 2)[0] for i in range(TABLE_COUNT)]
    chars = []
    for c in codes:
        try:
            chars.append(bytes([c >> 8, c & 0xFF]).decode("cp932"))
        except Exception:
            chars.append("?")
    return codes, chars


def slot_coords(idx):
    return idx // PER_PAGE, (idx % PER_PAGE) // COLS, idx % COLS


# ---------------------------------------------------------------------------
# 2. Atlas (BNS entry 12: G1TG0050, 4x1024^2 DXT5 + 256^2 DXT5)
# ---------------------------------------------------------------------------
def load_atlas():
    ents = K.load_bns_entries()
    raw = K.entry_bytes(K.BNS, ents, 12)
    ver, fsz, texs, end = K.parse_g1t(raw, 0)
    assert ver == "0050" and len(texs) == 5
    pages = [K.decode_texture(raw, t) for t in texs]
    return raw, texs, pages


# ---------------------------------------------------------------------------
# 3. Minimal DXT5 encoder (alpha only; RGB = white) for 4x4 blocks
# ---------------------------------------------------------------------------
def encode_dxt5_alpha_block(a: np.ndarray) -> bytes:
    """a: (4,4) uint8 alpha. Returns 16-byte DXT5 block (white RGB, 8-level alpha)."""
    v = [int(x) for x in a.reshape(-1)]
    a0, a1 = max(v), min(v)
    if a0 == a1:
        return bytes([a0, a1, 0, 0, 0, 0, 0, 0, 0xFF, 0xFF, 0x00, 0x00, 0, 0, 0, 0])
    if a0 > a1:
        tab = [a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
    else:
        tab = [a0, a1] + [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)] + [0, 255]
    bits = 0
    for i, x in enumerate(v):
        idx = min(range(8), key=lambda k: abs(tab[k] - x))
        bits |= idx << (3 * i)
    return bytes([a0, a1]) + bits.to_bytes(6, "little") + struct.pack("<HH", 0xFFFF, 0x0000) + b"\x00\x00\x00\x00"


def encode_cell_blocks(alpha_cell: np.ndarray):
    """Yield (block_index_within_page, 16 bytes) for a 32x32 cell at (row,col)."""
    blocks = []
    for by in range(8):
        for bx in range(8):
            blk = alpha_cell[by * 4:by * 4 + 4, bx * 4:bx * 4 + 4]
            blocks.append(encode_dxt5_alpha_block(blk))
    return blocks


# ---------------------------------------------------------------------------
# 4. Rendering of new simplified glyphs with Noto Sans SC
# ---------------------------------------------------------------------------
FONT_PATH = "C:/Windows/Fonts/NotoSansSC-VF.ttf"


def render_glyph(ch: str, size: int = 30, weight: str = "Medium") -> np.ndarray:
    """Render one CJK glyph into a 32x32 alpha cell (ink centered, 1px margin)."""
    font = ImageFont.truetype(FONT_PATH, size)
    try:
        font.set_variation_by_name(weight)
    except Exception:
        pass
    canvas = Image.new("L", (64, 64), 0)
    ImageDraw.Draw(canvas).text((8, 8), ch, font=font, fill=255)
    a = np.array(canvas)
    ys, xs = np.where(a > 2)
    if len(xs) == 0:
        raise RuntimeError(f"empty glyph {ch}")
    ink = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    # scale down only if ink exceeds 30x30
    h, w = ink.shape
    if h > 30 or w > 30:
        s = min(30.0 / h, 30.0 / w)
        im = Image.fromarray(ink, "L").resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)
        ink = np.array(im)
        h, w = ink.shape
    cell = np.zeros((CELL, CELL), dtype=np.uint8)
    x0 = (CELL - w) // 2
    y0 = (CELL - h) // 2
    x0 = max(1, min(x0, CELL - 1 - w))
    y0 = max(1, min(y0, CELL - 1 - h))
    cell[y0:y0 + h, x0:x0 + w] = ink
    return cell


# ---------------------------------------------------------------------------
# 5. Coverage / borrowing analysis
# ---------------------------------------------------------------------------
def load_common():
    return [l.strip() for l in (PRIOR / "data__font__vendor__common_3500.txt").read_text(encoding="utf-8").splitlines() if l.strip()]


def load_st():
    st = {}
    for line in (PRIOR / "vendor__opencc_STCharacters.txt").read_text(encoding="utf-8").splitlines():
        p = line.strip().split()
        if len(p) >= 2 and not p[0].startswith("#"):
            cands = [c for c in p[1:] if len(c) == 1]
            if cands:
                st[p[0]] = cands
    return st


def load_jp_rev():
    """Traditional -> Japanese shinjitai candidates (reverse of OpenCC JPShinjitaiCharacters)."""
    rev = {}
    p = PRIOR / "vendor__opencc_JPShinjitaiCharacters.txt"
    if not p.exists():
        return rev
    for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        shin = [x for x in parts[:1] if len(x) == 1]
        if not shin:
            continue
        for t in parts[1:]:
            if len(t) == 1 and 0x3400 <= ord(t) <= 0x9FFF:
                rev.setdefault(t, [])
                if shin[0] not in rev[t]:
                    rev[t].append(shin[0])
    return rev


def load_prior_map():
    j = json.loads((PRIOR / "data__font__simplified_to_jis_map.json").read_text(encoding="utf-8"))
    return j["mapping"]


def analyse(chars):
    fset = set(chars)
    # Unicode classes
    cats = {"hanzi": 0, "hiragana": 0, "katakana": 0, "fullwidth_ascii": 0, "other": 0}
    for c in chars:
        o = ord(c)
        if 0x4E00 <= o <= 0x9FFF:
            cats["hanzi"] += 1
        elif 0x3040 <= o <= 0x309F:
            cats["hiragana"] += 1
        elif 0x30A0 <= o <= 0x30FF:
            cats["katakana"] += 1
        elif 0xFF01 <= o <= 0xFF5E:
            cats["fullwidth_ascii"] += 1
        else:
            cats["other"] += 1

    # JIS X 0208 (row order) via euc_jp
    jis = []
    for row in range(0x21, 0x85):
        for col in range(0x21, 0x7F):
            try:
                jis.append(bytes([row | 0x80, col | 0x80]).decode("euc_jp"))
            except Exception:
                pass
    i_亜, i_腕 = jis.index("亜"), jis.index("腕")
    lvl1 = jis[i_亜:i_腕 + 1]
    lvl2 = jis[i_腕 + 1:]
    lvl1_missing = [c for c in lvl1 if c not in fset]
    lvl2_in = [c for c in lvl2 if c in fset]
    jis_missing = [c for c in jis if c not in fset]
    extras = [c for c in chars if c not in set(jis)]

    # common 3500
    common = load_common()
    pmap = load_prior_map()
    st = load_st()
    direct = [c for c in common if c in fset]
    via_map, via_st, via_jp, missing = [], [], [], []
    borrow_glyphs = set()
    jprev = load_jp_rev()
    for c in common:
        if c in fset:
            continue
        cands = [x for x in pmap.get(c, []) if len(x) == 1]
        hit = next((x for x in cands if x in fset), None)
        if hit:
            via_map.append((c, hit))
            borrow_glyphs.add(hit)
            continue
        cands2 = [x for x in st.get(c, []) if x in fset]
        if cands2:
            via_st.append((c, cands2[0]))
            borrow_glyphs.add(cands2[0])
            continue
        # Japanese shinjitai fallback: 关->關(ST)->関(JP), 增->増, 续->續->続 ...
        hit_jp = None
        for t in list(st.get(c, [])) + [c]:
            for j in jprev.get(t, []):
                if j in fset:
                    hit_jp = j
                    break
            if hit_jp:
                break
        if hit_jp:
            via_jp.append((c, hit_jp))
            borrow_glyphs.add(hit_jp)
            continue
        missing.append(c)

    # punctuation / symbol needs for a Chinese localization (all fullwidth punctuation + fullwidth ASCII)
    punct_set = "，。！？：；、·…—～“”‘’（）【】《》〈〉「」『』〔〕［］｛｝＋－×÷＝％＃＆＊＠￥＄☆★○●◎◇◆□■△▲▽▼※→←↑↓°′″℃"
    fw_ascii = "".join(chr(c) for c in range(0xFF01, 0xFF5F))
    need_sym = set(ch for ch in (punct_set + fw_ascii) if ch in fset)
    sym_missing = [ch for ch in (punct_set + fw_ascii) if ch not in fset]

    needed_glyphs = set(direct) | borrow_glyphs | need_sym
    spare = [c for c in chars if c not in needed_glyphs]
    # alternate borrowing candidates (not selected) are also kept out of the carrier pool
    alt_candidates = set()
    for _c, cands in pmap.items():
        for x in cands:
            if len(x) == 1 and x in fset:
                alt_candidates.add(x)
    for _c, cands in st.items():
        for x in cands:
            if x in fset:
                alt_candidates.add(x)
    # carrier pools
    slot_of = {c: i for i, c in enumerate(chars)}
    lvl2_spare = [c for c in lvl2_in if c in set(spare)]
    kana_spare = [c for c in spare if 0x3040 <= ord(c) <= 0x30FF]
    other_spare = [c for c in spare if c not in set(lvl2_spare) and c not in set(kana_spare)]

    # realistic sample text (game-like Chinese localization; ~500 chars)
    sample = (
        "战国时代，群雄割据，天下大乱。玩家将扮演一名武将，在乱世中建立自己的势力。"
        "本作增加了新的战略系统，可以在战场上指挥部队，占领据点，击败敌方总大将。"
        "战斗胜利后，可以获得金钱和装备，提升武将的能力，习得新的技能。"
        "请选择要执行的任务。确认后开始游戏。如果无法继续，请返回标题画面。"
        "保存数据？自动保存已开启。读取存档。系统设置。音量调节。操作说明。"
        "攻击、防御、跳跃、无双奥义。胜利条件：击败敌方总大将。败北条件：我方总大将阵亡。"
        "任务开始！任务完成！获得道具。武将情报。领地发展。外交关系。招募人才。"
        "训练士兵。建造设施。提升治安。增加收入。灾害发生。发生饥荒。发生瘟疫。"
        "敌军来袭。请求援军。坚守城池。出击！撤退！士气上升。士气下降。连击数。击破数。"
        "剩余时间。限制时间。战场地图。小地图。状态异常。恢复体力。无双槽已满。"
        "发动无双奥义。发动失败。冷却时间。距离太远。目标不在范围内。无法使用。"
        "道具不足。等级提升。获得经验值。装备变更。武器强化。购买物品。出售物品。"
        "整理装备。确认。取消。返回。是。否。确定。关闭。打开。开始。结束。继续。中断。"
        "重新开始。返回标题。退出游戏。"
    )
    s_direct = s_borrow = s_carrier = s_other = 0
    s_borrow_chars, s_carrier_chars = set(), set()
    for ch in sample:
        if ch in fset:
            if ch in set(direct):
                s_direct += 1
            else:
                s_other += 1  # in-font punctuation / non-common-3500 glyphs
        elif ch in {c for c, _ in via_map} or ch in {c for c, _ in via_st} or ch in {c for c, _ in via_jp}:
            s_borrow += 1
            s_borrow_chars.add(ch)
        elif ch in set(missing):
            s_carrier += 1
            s_carrier_chars.add(ch)
        else:
            s_other += 1
    total = len(sample)
    dialogue = (
        "你来了吗？我等你很久了。她是谁？你们认识吗？啊，原来如此。"
        "好吧，我们走吧。你在哪里？我在这里。它是什么呢？哪一位？"
        "请等一下吧。这是你的吗？很抱歉，我不能这样做。"
    )
    d_direct = d_borrow = d_carrier = d_other = 0
    d_carrier_chars = set()
    d_borrow_chars = set()
    for ch in dialogue:
        if ch in fset:
            if ch in set(direct):
                d_direct += 1
            else:
                d_other += 1
        elif ch in {c for c, _ in via_map} or ch in {c for c, _ in via_st} or ch in {c for c, _ in via_jp}:
            d_borrow += 1
            d_borrow_chars.add(ch)
        elif ch in set(missing):
            d_carrier += 1
            d_carrier_chars.add(ch)
        else:
            d_other += 1
    dt = len(dialogue)
    sample_stats = {
        "chars": total,
        "direct": s_direct, "direct_pct": round(100 * s_direct / total, 1),
        "borrow": s_borrow, "borrow_pct": round(100 * s_borrow / total, 1),
        "carrier_needed": s_carrier, "carrier_pct": round(100 * s_carrier / total, 1),
        "other": s_other,
        "carrier_chars": "".join(sorted(s_carrier_chars)),
        "borrow_chars": "".join(sorted(s_borrow_chars)),
        "dialogue": {
            "chars": dt, "direct": d_direct, "direct_pct": round(100 * d_direct / dt, 1),
            "borrow": d_borrow, "borrow_pct": round(100 * d_borrow / dt, 1),
            "carrier_needed": d_carrier, "carrier_pct": round(100 * d_carrier / dt, 1),
            "other": d_other,
            "carrier_chars": "".join(sorted(d_carrier_chars)),
            "borrow_chars": "".join(sorted(d_borrow_chars)),
        },
    }

    return {
        "font_unique_chars": len(chars),
        "categories": cats,
        "jis_x0208": {
            "total": len(jis), "level1_total": len(lvl1), "level1_covered": len(lvl1) - len(lvl1_missing),
            "level1_missing": "".join(lvl1_missing), "level2_total": len(lvl2),
            "level2_covered": len(lvl2_in), "level2_included": "".join(lvl2_in),
            "jis_missing_count": len(jis_missing), "jis_extra": "".join(extras),
        },
        "common_3500": {
            "total": len(common), "direct": len(direct),
            "borrow_via_map": len(via_map), "borrow_via_st": len(via_st),
            "borrow_via_jp": len(via_jp),
            "borrow_total": len(via_map) + len(via_st) + len(via_jp),
            "carrier_needed": len(missing),
            "direct_pct": round(100 * len(direct) / len(common), 1),
            "borrow_pct": round(100 * (len(via_map) + len(via_st) + len(via_jp)) / len(common), 1),
            "carrier_pct": round(100 * len(missing) / len(common), 1),
            "missing_chars": "".join(missing),
            "borrow_map": {c: g for c, g in via_map},
            "borrow_st": {c: g for c, g in via_st},
            "borrow_jp": {c: g for c, g in via_jp},
            "missing_list": missing,
        },
        "symbols": {"needed_in_font": len(need_sym), "missing": "".join(sym_missing)},
        "carrier_budget": {
            "protected_glyphs": len(needed_glyphs),
            "spare_total": len(spare),
            "spare_level2_kanji": len(lvl2_spare),
            "spare_kana": len(kana_spare),
            "spare_other": len(other_spare),
            "note": "spare = glyphs not used by a fully localized text (common3500 direct+borrow glyphs+symbols); if Japanese text remains untranslated, subtract its charset.",
        },
        "sample_text": sample_stats,
        "slot_of": slot_of,
        "_via_map": via_map,
        "_missing": missing,
        "_spare": spare,
        "_lvl2_spare": lvl2_spare,
        "_alt_candidates": alt_candidates,
    }


# ---------------------------------------------------------------------------
# 6. PoC: redraw 12 simplified glyphs into rare carrier slots, DXT5 patch
# ---------------------------------------------------------------------------
# 10 high-frequency characters absent from the font + 2 characters that could be
# borrowed (这->這, 说->説) but are also redrawn to simplified for the PoC.
POC_TARGETS = ["你", "们", "很", "吗", "吧", "啊", "呢", "哪", "她", "它", "这", "说"]
# Rare level-2 kanji that are not needed by a fully localized common-3500 text and
# are not the selected borrowing glyph of any common-3500 character.
POC_CARRIERS = ["髻", "鵄", "麁", "麒", "堯", "槇", "遙", "凜", "佇", "侑", "俐", "傀"]


def pick_carriers(rep, chars, n):
    """Return n carrier glyphs: rare level-2 kanji spare slots, not protected."""
    fset = set(chars)
    common = set(load_common())
    protected = (set(c for c in common if c in fset)
                 | set(rep["common_3500"]["borrow_map"].values())
                 | set(rep["common_3500"]["borrow_st"].values())
                 | set(rep["common_3500"]["borrow_jp"].values()))
    # also avoid consuming alternate borrowing candidates (e.g. 來/齊/鷄) as carriers
    alt = set(rep.get("_alt_candidates", ()))
    protected |= alt
    eligible = set(c for c in rep["_lvl2_spare"] if c not in protected and c not in common)
    out = [c for c in POC_CARRIERS if c in eligible]
    if len(out) < n:
        for c in rep["_lvl2_spare"]:
            if c in eligible and c not in out:
                out.append(c)
            if len(out) == n:
                break
    return out[:n]


def build_poc(rep, chars, raw, texs, pages):
    slot_of = rep["slot_of"]
    fset = set(chars)
    common = set(load_common())
    targets = [c for c in POC_TARGETS if c in common and c not in fset]
    carriers = pick_carriers(rep, chars, len(targets))
    assert len(carriers) == len(targets), (len(carriers), len(targets))
    mapping = {t: c for t, c in zip(targets, carriers)}
    # every carrier must sit on atlas page 3 (slots 3072..3733) so one DXT5 page is patched
    for c in carriers:
        p, r, col = slot_coords(slot_of[c])
        assert p == 3, (c, slot_of[c])

    raw_mut = bytearray(raw)
    pages_mut = [p.copy() for p in pages]
    tex = texs[3]
    payload0 = tex.data_off
    enc_errors = []
    for t, c in mapping.items():
        slot = slot_of[c]
        page, row, col = slot_coords(slot)
        cell = render_glyph(t, 30, "Medium")
        # encode 8x8 blocks and patch payload; verify against source alpha
        page_off = payload0
        for by in range(8):
            for bx in range(8):
                blk = encode_dxt5_alpha_block(cell[by * 4:by * 4 + 4, bx * 4:bx * 4 + 4])
                byte_off = page_off + ((row * 32 + by * 4) // 4 * (PAGE_SIZE // 4) + (col * 32 + bx * 4) // 4) * 16
                raw_mut[byte_off:byte_off + 16] = blk
        # decode the patched page3 blocks back from raw_mut
        payload = bytes(raw_mut[payload0:payload0 + 0x100000])
        dec = K.decode_dxt5(payload, PAGE_SIZE, PAGE_SIZE)
        got = dec[row * 32:(row + 1) * 32, col * 32:(col + 1) * 32, 3]
        err = np.abs(got.astype(int) - cell.astype(int))
        enc_errors.append({"char": t, "carrier": c, "slot": slot, "mae": round(float(err.mean()), 2), "max": int(err.max())})
        pages_mut[3][row * 32:(row + 1) * 32, col * 32:(col + 1) * 32] = dec[row * 32:(row + 1) * 32, col * 32:(col + 1) * 32]
    POC.mkdir(parents=True, exist_ok=True)
    (POC / "entry12_poc.bin").write_bytes(bytes(raw_mut))
    (POC / "page3_poc.dxt5").write_bytes(bytes(raw_mut[tex.data_off:tex.data_off + 0x100000]))
    (POC / "poc_mapping.json").write_text(json.dumps({
        "targets": targets, "carriers": carriers,
        "mapping": mapping,
        "mapping_cp932": {t: {"carrier": c, "slot": slot_of[c], "cp932": "0x%04X" % struct.unpack(">H", c.encode("cp932"))[0]} for t, c in mapping.items()},
        "dxt5_encode_error": enc_errors,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    return mapping, pages_mut, enc_errors


# ---------------------------------------------------------------------------
# 7. Preview images
# ---------------------------------------------------------------------------
def preview_atlas(pages):
    ART.mkdir(parents=True, exist_ok=True)
    # 4 pages 1024 -> 384px each + 256 page -> 192
    W = 384 * 2 + 24 + 192
    sheet = Image.new("RGB", (W + 24, 384 * 2 + 72), (12, 14, 20))
    d = ImageDraw.Draw(sheet)
    f = ImageFont.truetype(FONT_PATH, 16)
    labels = ["page0 (1024x1024, slots 0-1023)", "page1 (slots 1024-2047)", "page2 (slots 2048-3071)", "page3 (slots 3072-4095, 3734 used)"]
    for i in range(4):
        im = Image.fromarray(pages[i][:, :, 3], "L").resize((384, 384), Image.LANCZOS).convert("RGB")
        x = 12 + (i % 2) * (384 + 12)
        y = 28 + (i // 2) * (384 + 36)
        sheet.paste(im, (x, y))
        d.text((x, y - 20), labels[i], font=f, fill=(200, 220, 255))
    im4 = Image.fromarray(pages[4][:, :, 3], "L").resize((192, 192), Image.LANCZOS).convert("RGB")
    sheet.paste(im4, (12 + 2 * 384 + 24, 28))
    d.text((12 + 2 * 384 + 24, 8), "page4 (256x256 ASCII 16x6, ~26px tall)", font=f, fill=(200, 220, 255))
    d.text((12 + 2 * 384 + 24, 232), "BNS entry 12: G1TG0050\n4x1024^2 + 1x256^2 DXT5\nRGB ~ white, glyphs in ALPHA", font=f, fill=(180, 190, 210))
    sheet.save(ART / "font_preview_atlas.png")
    return ART / "font_preview_atlas.png"


def preview_coverage(rep):
    c = rep["common_3500"]
    W, H = 980, 330
    im = Image.new("RGB", (W, H), (14, 16, 24))
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT_PATH, 20)
    fs = ImageFont.truetype(FONT_PATH, 14)
    d.text((24, 16), "现代汉语常用字表 3500 字 × 本作内嵌字库（JIS X 0208 L1 全覆盖 + 386 L2）", font=f, fill=(235, 240, 255))
    bar_x, bar_y, bar_w, bar_h = 24, 80, 900, 46
    parts = [("直接可用", c["direct"], (86, 170, 120)), ("借字可用(繁体/日文形)", c["borrow_total"], (220, 170, 70)), ("需载体重绘", c["carrier_needed"], (210, 90, 90))]
    x = bar_x
    for name, n, col in parts:
        w = int(bar_w * n / c["total"])
        d.rectangle([x, bar_y, x + w, bar_y + bar_h], fill=col)
        if w > 80:
            d.text((x + 8, bar_y + 12), f"{name} {n} ({100*n/c['total']:.1f}%)", font=fs, fill=(15, 15, 15))
        x += w
    d.text((bar_x, bar_y + 58), f"直接可用 {c['direct']}  ({c['direct_pct']}%)   借字可用 {c['borrow_total']}  ({c['borrow_pct']}%)   需载体重绘 {c['carrier_needed']}  ({c['carrier_pct']}%)", font=f, fill=(225, 230, 245))
    d.text((bar_x, 172), "借字示例：说→説  战→戦  时→時  门→門  关→関  对→対  发→発  岁→歳  户→戸  乡→郷  众→衆  从→従", font=fs, fill=(200, 210, 230))
    d.text((bar_x, 198), "高频缺口示例：你 们 很 吗 吧 啊 呢 哪 她 它 这 说 战 时 门 关 对 发 岁 户 乡 众 从 虽 经 过 还 进 动 开 见 长", font=fs, fill=(255, 170, 170))
    ss = rep["sample_text"]
    d.text((bar_x, 234), f"中等规模汉化样文（{ss['chars']} 字）：直接 {ss['direct']} ({ss['direct_pct']}%) ｜ 借字 {ss['borrow']} ({ss['borrow_pct']}%) ｜ 需载体 {ss['carrier_needed']} ({ss['carrier_pct']}%) ｜ 其它 {ss['other']}", font=f, fill=(220, 230, 250))
    d.text((bar_x, 270), f"载体槽预算（全量汉化）：保护槽 {rep['carrier_budget']['protected_glyphs']} ｜ 可释放槽 {rep['carrier_budget']['spare_total']}（L2 汉字 {rep['carrier_budget']['spare_level2_kanji']} + 假名 {rep['carrier_budget']['spare_kana']} + 其它 {rep['carrier_budget']['spare_other']}） ｜ 需重绘 {c['carrier_needed']}", font=fs, fill=(180, 220, 190))
    d.text((bar_x, 296), "JIS X 0208 第1水準 2965/2965 全覆盖；第2水準 386/3390；另含 ⅰ(0xFA40) 与 誾(0xFBA7)。", font=fs, fill=(170, 180, 200))
    im.save(ART / "font_preview_coverage.png")
    return ART / "font_preview_coverage.png"


def draw_glyph_row(im, draw, pages, chars_list, text, x, y, slot_of, mapping, new_slots, pitch=34, scale=1, missing_ok=True):
    """Draw text using glyph cells from pages (new_slots: slot -> page override already in pages)."""
    miss = 0
    for ch in text:
        slot = None
        if ch in mapping:
            slot = slot_of[mapping[ch]]
        elif ch in slot_of:
            slot = slot_of[ch]
        if slot is None:
            miss += 1
            draw.rectangle([x, y, x + 30, y + 30], outline=(200, 60, 60))
            x += pitch
            continue
        page, row, col = slot_coords(slot)
        a = pages[page][row * 32:(row + 1) * 32, col * 32:(col + 1) * 32, 3]
        a = np.clip(a.astype(np.float32) * (255.0 / max(1, a.max())) * 1.0, 0, 255).astype(np.uint8)
        tile = Image.fromarray(a, "L").resize((32 * scale, 32 * scale), Image.LANCZOS)
        white = Image.new("RGB", tile.size, (245, 246, 250))
        im.paste(white, (x, y), tile)
        x += pitch
    return x, miss


def preview_poc(rep, chars, pages, pages_mut, mapping):
    slot_of = rep["slot_of"]
    bmap = {}
    bmap.update(rep["common_3500"].get("borrow_map", {}))
    bmap.update(rep["common_3500"].get("borrow_st", {}))
    bmap.update(rep["common_3500"].get("borrow_jp", {}))
    W, H = 1180, 620
    im = Image.new("RGB", (W, H), (16, 20, 30))
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT_PATH, 20)
    fb = ImageFont.truetype(FONT_PATH, 26)
    fs = ImageFont.truetype(FONT_PATH, 14)
    d.text((24, 14), "载体槽位 PoC：把 12 个缺失/可借简体字重绘进字库中未使用的稀有 Level-2 槽位（不改 EBOOT 码表/不改 G1T 尺寸）", font=f, fill=(235, 240, 255))

    # row 1: carriers before (original glyph) -> after (new glyph), with target & cp932 carrier code
    d.text((24, 54), "① 载体槽：原字形（上）→ 重绘简体（下）；文本中写入载体字的 cp932 编码即可显示新字", font=fs, fill=(170, 200, 235))
    x = 24
    for t in mapping:
        c = mapping[t]
        slot = slot_of[c]
        page, r, col = slot_coords(slot)
        for k, pg in enumerate((pages, pages_mut)):
            a = pg[page][r * 32:(r + 1) * 32, col * 32:(col + 1) * 32, 3]
            tile = Image.fromarray(a, "L").resize((48, 48), Image.LANCZOS)
            im.paste(Image.new("RGB", tile.size, (245, 246, 250)), (x, 78 + k * 52), tile)
        code = struct.unpack(">H", c.encode("cp932"))[0]
        d.text((x + 2, 182), f"{t}→{c}", font=fs, fill=(255, 220, 150))
        d.text((x + 2, 198), f"0x{code:04X}", font=fs, fill=(150, 200, 160))
        x += 98

    # row 2: sample sentences (mixed new glyphs + original glyphs + borrowed glyphs)
    d.text((24, 236), "② 样文：绿色=载体重绘新字；黄色=借字（繁体/日文形）；其余=原字库直接显示（32px 原图集 alpha 合成）", font=fs, fill=(170, 200, 235))
    samples = [
        ("你们很好吗？", "纯载体：你/们/很/吗 为重绘新字，好/？为原字"),
        ("战国时代，武将们在这里。", "借字(战→戦, 时→時) + 载体(们/这) + 原字"),
        ("她说：你们在哪里？", "载体(她/说/你/们/哪) + 原字(在/里/：/？)"),
    ]
    y = 270
    for text, note in samples:
        x = 28
        for ch in text:
            color = (245, 246, 250)
            pg_list = pages
            if ch in mapping:
                c = mapping[ch]; slot = slot_of[c]
                pg_list = pages_mut
                color = (140, 255, 170)
            elif ch in slot_of:
                slot = slot_of[ch]
            elif ch in bmap:
                slot = slot_of[bmap[ch]]
                color = (255, 210, 110)
            else:
                x += 66
                continue
            page, r, col = slot_coords(slot)
            a = pg_list[page][r * 32:(r + 1) * 32, col * 32:(col + 1) * 32, 3]
            tile = Image.fromarray(a, "L").resize((64, 64), Image.LANCZOS)
            im.paste(Image.new("RGB", tile.size, color), (x, y), tile)
            x += 66
        d.text((min(x + 14, W - 330), y + 20), note, font=fs, fill=(170, 185, 205))
        y += 78

    d.text((24, 508), "③ 文本编码示例（Shift-JIS/CP932 双字节，载体替换单字→单字，长度不变）", font=fs, fill=(170, 200, 235))
    ex = [("你→弌", "你", "0x889F"), ("们→弍", "们", "0x889F"), ("很→弎", "很", "0x889F"), ("吗→佇", "吗", "0x889F")]
    # show real cp932 hex for mapping
    x = 28
    for t in ["你", "们", "很", "吗", "吧", "啊"]:
        c = mapping.get(t)
        if not c:
            continue
        code = struct.unpack(">H", c.encode("cp932"))[0]
        d.text((x, 534), f"{t} → {c} = 0x{code:04X}", font=fs, fill=(220, 230, 245))
        x += 170
    d.text((24, 562), "DXT5 重编码：每个 32×32 字形 = 8×8 个 DXT5 块 = 1024 字节；仅改写该格对应块，其余图集字节原样保留（原位替换）。", font=fs, fill=(160, 175, 195))
    errs = rep.get("_poc_err", [])
    if errs:
        mae = sum(e["mae"] for e in errs) / len(errs)
        mx = max(e["max"] for e in errs)
        d.text((24, 584), f"DXT5 alpha 重编码误差（修改前源图 vs 解码回读）：MAE={mae:.2f}/255, 最大误差={mx}/255（每块 8 级 alpha 插值）", font=fs, fill=(160, 175, 195))
    im.save(ART / "font_preview_poc.png")
    return ART / "font_preview_poc.png"


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main():
    OUT.mkdir(parents=True, exist_ok=True)
    POC.mkdir(parents=True, exist_ok=True)
    ART.mkdir(parents=True, exist_ok=True)
    codes, chars = load_table()
    rep = analyse(chars)
    slot_of = rep["slot_of"]

    # sanity anchors (visually verified: see work/font/verify/anchors.png)
    anchors = {"亜": 381, "阿": 384, "哀": 385, "愛": 386, "挨": 387, "駈": 1023, "駒": 1024, "黙": 3071, "目": 3072, "熙": 3731, "ⅰ": 3732, "誾": 3733}
    for ch, sl in anchors.items():
        assert slot_of[ch] == sl, (ch, slot_of.get(ch), sl)

    raw, texs, pages = load_atlas()
    mapping, pages_mut, enc_errors = build_poc(rep, chars, raw, texs, pages)
    rep["_poc_err"] = enc_errors
    rep["poc"] = {
        "mapping": mapping,
        "targets": list(mapping.keys()),
        "carriers": list(mapping.values()),
        "dxt5_encode_error": enc_errors,
        "entry12_poc": "work/font/poc/entry12_poc.bin",
        "page3_poc": "work/font/poc/page3_poc.dxt5",
    }

    # write JSON artifacts
    out = {k: v for k, v in rep.items() if not k.startswith("_")}
    out["slot_to_char"] = chars
    (OUT / "coverage_report.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "eboot_slot_to_sjis.json").write_text(json.dumps({
        "table_start": "0x7F7770", "table_start_vaddr": "0x807770", "table_end": "0x7F949C",
        "entries": TABLE_COUNT, "padding_before": "0x7F776C..0x7F776F = 00 00 00 00",
        "slot_formula": "slot = page*1024 + row*32 + col; page=slot//1024; row=(slot%1024)//32; col=slot%32",
        "slot_to_cp932": ["0x%04X" % c for c in codes],
        "slot_to_char": chars,
        "last_entries": {str(i): {"char": chars[i], "cp932": "0x%04X" % codes[i]} for i in (3731, 3732, 3733)},
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    p1 = preview_atlas(pages)
    p2 = preview_coverage(rep)
    p3 = preview_poc(rep, chars, pages, pages_mut, mapping)

    # console summary
    print("== font table ==")
    print("entries", TABLE_COUNT, "categories", rep["categories"])
    print("JIS L1", rep["jis_x0208"]["level1_covered"], "/", rep["jis_x0208"]["level1_total"],
          "L2", rep["jis_x0208"]["level2_covered"], "/", rep["jis_x0208"]["level2_total"],
          "extras", rep["jis_x0208"]["jis_extra"])
    c = rep["common_3500"]
    print("common3500: direct", c["direct"], "borrow", c["borrow_total"], "(map", c["borrow_via_map"], "st", c["borrow_via_st"], ") carrier", c["carrier_needed"])
    print("carrier budget:", rep["carrier_budget"])
    print("sample:", rep["sample_text"])
    print("PoC mapping:", mapping)
    print("DXT5 error:", enc_errors)
    print("wrote:", p1, p2, p3)


if __name__ == "__main__":
    main()
