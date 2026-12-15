#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R4 P0-1: full char mapping + full carrier atlas for BNS first release.

Builds from the ORIGINAL entry 12 of LINKDATA_PS3.BNS (offset 0x217800, size 0x41006C):
  work/r4/char_mapping.json     full mapping (all non-ASCII new-string chars + ASCII->fullwidth)
  work/r4/entry12_full.bin      4,259,948 B G1T with 625 redrawn carrier glyphs
  work/r4/font_full_preview.png decoded-atlas preview (sample text + carriers)
  work/r4/font_full_verify.json detailed verification evidence
  work/r4/font_full_report.md   report
  work/r4/carrier_table.tsv     flat carrier table

Mapping:
  * direct : src already in the EBOOT cp932 font table (3,244 new-string non-ASCII chars:
             1,932 direct = 1,695 changed + 237 fixed-only; 685 borrow; 2 punct; 625 carrier)
  * borrow : R1 borrow map target in font
  * punct  : · -> ・, — -> ―
  * carrier: 625 missing hanzi assigned to spare slots (not protected)
  * ASCII  : charset.ascii_fullwidth (48 entries, space -> U+3000); tags/voice kept ASCII by writer

Protected = new BNS protected chars U EBOOT UI font chars U punct targets U all 48 ASCII-fullwidth
targets.  Note: this is 2,760 / spare 974, 11 more than the 2,749 / 985 counted before the
ASCII-fullwidth targets ＃Ｔ＿ａｃｆｋｎｔｕｙ are added (encoding.py maps ASCII # T _ a c f k n t u y
onto them; overwriting those slots would corrupt ASCII output).

Atlas:
  entry 12 = G1T G0050: 4x 1024^2 DXT5 + 1x 256^2 DXT5; 32x32 cells, 1px margin.
  slot = page*1024 + row*32 + col.  Each cell = 8x8 DXT5 blocks (16 B each, white RGB, 8-level alpha).
  Only blocks of the 625 carrier cells are rewritten; every other byte is preserved.

Run:  python tools/r4/build_full_atlas.py
"""
from __future__ import annotations

import collections
import hashlib
import json
import math
import re
import struct
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "work/r4"
BNS = ROOT / "work/extracted/PS3_GAME/USRDIR/LINKDATA_PS3.BNS"
ENTRY12_INDEX = 12
ENTRY12_OFF = 0x217800
ENTRY12_LEN = 0x41006C
ENTRY12_ORIG_SHA256 = "4076807174afd2f319242212442cb1d1343f53c646c02024a579e1870a87370c"
ENTRY12_FULL = OUT / "entry12_full.bin"
PREVIEW_PNG = OUT / "font_full_preview.png"
REPORT_MD = OUT / "font_full_report.md"
MAPPING_JSON = OUT / "char_mapping.json"
VERIFY_JSON = OUT / "font_full_verify.json"
CARRIER_TSV = OUT / "carrier_table.tsv"

sys.path.insert(0, str(ROOT / "tools/font"))
import ktfont as K  # noqa: E402
from font_report import (  # noqa: E402
    FONT_PATH,
    PAGE_SIZE,
    PER_PAGE,
    encode_dxt5_alpha_block,
    render_glyph,
    slot_coords,
)

FONT_SIZE = 30
FONT_WEIGHT = "Medium"
CELL_SIZE = 32
BLOCKS_PER_ROW = PAGE_SIZE // 4  # 256 DXT5 blocks per row on a 1024x1024 page
PUNCT = {"·": "・", "—": "―"}


def log(*a):
    print(*a, flush=True)


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def cp932_hex(ch: str) -> str:
    b = ch.encode("cp932")
    if len(b) != 2:
        raise ValueError(f"not a 2-byte cp932 char: {ch!r}")
    return "0x%04X" % struct.unpack(">H", b)[0]


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
def load_inputs():
    ch = json.loads((OUT / "charset.json").read_text(encoding="utf-8"))
    cov = json.loads((ROOT / "work/font/coverage_report.json").read_text(encoding="utf-8"))
    slot_of = cov["slot_of"]
    font = set(slot_of)
    assert len(slot_of) == 3734, len(slot_of)
    l2 = set(cov["jis_x0208"]["level2_included"])
    common = set(
        l.strip()
        for l in (ROOT / "research/prior_font/data__font__vendor__common_3500.txt")
        .read_text(encoding="utf-8")
        .splitlines()
        if l.strip()
    )
    gt = json.loads(
        (ROOT / "research/prior_font/data__font__game_text_charset.json").read_text(
            encoding="utf-8"
        )
    )
    gtchars = set(chr(x) for x in gt["codepoints"])
    ui = set()
    for line in (ROOT / "work/ui/eboot_ui_inventory.jsonl").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        for c in json.loads(line).get("text", ""):
            if c in font:
                ui.add(c)
    return {
        "ch": ch,
        "cov": cov,
        "slot_of": slot_of,
        "font": font,
        "l2": l2,
        "common": common,
        "gtchars": gtchars,
        "ui": ui,
    }


# ---------------------------------------------------------------------------
# Mapping + carrier allocation
# ---------------------------------------------------------------------------
def build_mapping(inp):
    ch = inp["ch"]
    slot_of = inp["slot_of"]
    font = inp["font"]
    l2 = inp["l2"]
    common = inp["common"]
    gtchars = inp["gtchars"]
    ui = inp["ui"]

    fw = ch["ascii_fullwidth"]
    fw_vals = set(fw.values())
    punct = dict(PUNCT)
    punct_vals = set(punct.values())
    for k, v in punct.items():
        assert k not in font and v in font, (k, v)
    assert all(v in font for v in fw.values())
    assert len(fw) == 48 and not ch["ascii_fullwidth_missing"]

    # --- protected / spare -------------------------------------------------
    prot_new = set(ch["protected_font_chars"])
    assert len(prot_new) == 2483, len(prot_new)
    assert ui <= font
    protected = prot_new | ui | fw_vals | punct_vals
    spare = sorted(font - protected)
    fw_extra = sorted(fw_vals - (prot_new | ui | punct_vals))
    assert len(protected) == 2760, len(protected)
    assert len(spare) == 974, len(spare)
    assert fw_extra == list("＃Ｔ＿ａｃｆｋｎｔｕｙ"), fw_extra
    # root's older 2,749 / 985 accounting (for reconciliation in report)
    root_protected = prot_new | ui | {"―"}
    root_spare = font - root_protected
    assert len(root_protected) == 2749 and len(root_spare) == 985

    # --- carrier targets / ranked spare slots ------------------------------
    carrier_targets = [c for c in ch["missing"] if c not in punct]
    assert len(carrier_targets) == 625, len(carrier_targets)
    assert all(0x4E00 <= ord(c) <= 0x9FFF for c in carrier_targets)
    assert not (set(carrier_targets) & font)

    def is_han(c):
        return 0x4E00 <= ord(c) <= 0x9FFF

    def tier(c):
        s = slot_of[c]
        if not is_han(c):
            return (0, "non_hanzi", s)
        in_l2, in_gt, in_c = c in l2, c in gtchars, c in common
        if in_l2 and not in_gt:
            return (1, "hanzi_L2_not_in_prior_game_text", s)
        if in_l2 and in_gt:
            return (2, "hanzi_L2_in_prior_game_text", s)
        if (not in_l2) and (not in_gt) and (not in_c):
            return (3, "hanzi_L1_not_in_prior_game_text_not_common3500", s)
        if (not in_l2) and (not in_gt) and in_c:
            return (4, "hanzi_L1_not_in_prior_game_text_common3500", s)
        if (not in_l2) and in_gt and (not in_c):
            return (5, "hanzi_L1_in_prior_game_text_not_common3500", s)
        return (6, "hanzi_L1_in_prior_game_text_common3500", s)

    ranked = sorted(spare, key=lambda c: (tier(c)[0], tier(c)[2]))
    ranked_tiers = collections.Counter(tier(c)[1] for c in ranked)
    carriers = ranked[: len(carrier_targets)]
    assert len(set(slot_of[c] for c in carriers)) == 625
    carrier_tier = {c: tier(c)[1] for c in carriers}
    assert not (set(carriers) & protected)

    # deterministic pairing: most frequent target -> safest carrier slot
    freq = ch["all_chars"]
    targets = sorted(carrier_targets, key=lambda c: (-freq.get(c, 0), ord(c)))
    mapping = dict(zip(targets, carriers))
    assert set(mapping.keys()) == set(carrier_targets)
    assert len(set(mapping.values())) == 625

    # --- full char map over ALL non-ASCII chars in new strings -------------
    allc = sorted(ch["all_chars"])
    direct = [c for c in allc if c in font]
    borrow = [c for c in allc if c not in font and c in ch["borrow_map"] and ch["borrow_map"][c] in font]
    carrier_src = set(carrier_targets)
    for c in direct:
        assert c in prot_new or c in protected
    for c in borrow:
        assert ch["borrow_map"][c] in protected
    for c in punct_vals:
        assert c in protected

    cm = {}
    detail = {}
    for c in allc:
        if c in font:
            m, kind = c, "direct"
        elif c in ch["borrow_map"] and ch["borrow_map"][c] in font:
            m, kind = ch["borrow_map"][c], "borrow"
        elif c in punct:
            m, kind = punct[c], "punct"
        elif c in carrier_src:
            m, kind = mapping[c], "carrier"
        else:
            raise SystemExit(f"uncovered char: {c!r} U+{ord(c):04X}")
        assert m in font
        slot = slot_of[m]
        pg, row, col = slot_coords(slot)
        cm[c] = m
        detail[c] = {
            "kind": kind,
            "mapped": m,
            "slot": slot,
            "cp932": cp932_hex(m),
            "page": pg,
            "row": row,
            "col": col,
        }

    assert set(cm) == set(allc)
    assert set(ch["changed_chars"]) <= set(cm)
    assert len(direct) == 1932 and len(borrow) == 685 and len(punct) == 2 and len(carrier_src) == 625
    assert len(allc) == 3244
    changed_direct = [c for c in ch["changed_chars"] if c in font]
    assert len(changed_direct) == 1695
    fixed_only_direct = [c for c in ch["fixed_chars"] if c in font and c not in ch["changed_chars"]]
    assert len(fixed_only_direct) == 237

    # all mapped display chars are in FONT and cp932 2-byte encodable
    mapped_chars = set(cm.values())
    bad_cp932 = [c for c in mapped_chars if len(c.encode("cp932")) != 2]
    assert not bad_cp932, bad_cp932

    # every non-carrier mapped char sits in a protected slot; carriers in carrier slots
    prot_slots = set(slot_of[c] for c in protected)
    carrier_slot_list = sorted(slot_of[c] for c in carriers)
    carrier_slot_set = set(carrier_slot_list)
    assert not (prot_slots & carrier_slot_set)
    for c in allc:
        d = detail[c]
        if d["kind"] == "carrier":
            assert d["slot"] in carrier_slot_set
        else:
            assert d["slot"] in prot_slots

    # --- spare categories ---------------------------------------------------
    def cat(c):
        o = ord(c)
        if 0x4E00 <= o <= 0x9FFF:
            return "hanzi"
        if 0x3040 <= o <= 0x30FF:
            return "kana"
        if 0xFF01 <= o <= 0xFF5E or o in (0xFFE0, 0xFFE1, 0xFFE2, 0xFFE3, 0xFFE5):
            return "fullwidth_ascii"
        return "other"

    spare_cats = dict(collections.Counter(cat(c) for c in spare))

    carrier_details = []
    for t in targets:
        c = mapping[t]
        slot = slot_of[c]
        pg, row, col = slot_coords(slot)
        carrier_details.append(
            {
                "char": t,
                "carrier": c,
                "slot": slot,
                "cp932": cp932_hex(c),
                "page": pg,
                "row": row,
                "col": col,
                "target_freq": freq.get(t, 0),
                "tier": carrier_tier[c],
            }
        )
    carrier_details.sort(key=lambda d: d["slot"])
    carrier_slots = {t: slot_of[mapping[t]] for t in targets}
    carrier_to_slot = {c: slot_of[c] for c in carriers}

    return {
        "inp": inp,
        "ch": ch,
        "slot_of": slot_of,
        "font": font,
        "freq": freq,
        "fw": fw,
        "punct": punct,
        "protected": protected,
        "protected_slots": sorted(prot_slots),
        "prot_new": prot_new,
        "ui": ui,
        "fw_extra": fw_extra,
        "root_protected_count": len(root_protected),
        "root_spare_count": len(root_spare),
        "spare": spare,
        "spare_cats": spare_cats,
        "spare_ranked_tiers": dict(ranked_tiers),
        "allc": allc,
        "direct": direct,
        "borrow": borrow,
        "changed_direct": changed_direct,
        "fixed_only_direct": fixed_only_direct,
        "carrier_targets": carrier_targets,
        "targets": targets,
        "carriers": carriers,
        "mapping": mapping,
        "carrier_slot_list": carrier_slot_list,
        "carrier_slots": carrier_slots,
        "carrier_to_slot": carrier_to_slot,
        "carrier_details": carrier_details,
        "char_map": cm,
        "char_map_detail": detail,
        "mapped_chars": mapped_chars,
        "tier": tier,
    }


# ---------------------------------------------------------------------------
# Atlas build + verification
# ---------------------------------------------------------------------------
def _notdef_canvas(font):
    im = Image.new("L", (64, 64), 0)
    ImageDraw.Draw(im).text((8, 8), "\U000F0000", font=font, fill=255)
    return np.array(im)


def check_noto_coverage(targets):
    f = ImageFont.truetype(FONT_PATH, FONT_SIZE)
    try:
        f.set_variation_by_name(FONT_WEIGHT)
    except Exception:
        pass
    nd = _notdef_canvas(f)
    missing = []
    notdef_hits = []
    empty = []
    for c in targets:
        im = Image.new("L", (64, 64), 0)
        ImageDraw.Draw(im).text((8, 8), c, font=f, fill=255)
        a = np.array(im)
        ink = int((a > 2).sum())
        if ink == 0:
            empty.append(c)
        elif np.array_equal(a, nd):
            notdef_hits.append(c)
        if ink == 0 or np.array_equal(a, nd):
            missing.append(c)
    return {
        "font_path": str(FONT_PATH).replace("\\", "/"),
        "font_size": FONT_SIZE,
        "font_weight": FONT_WEIGHT,
        "font_sha256": sha256_bytes(Path(FONT_PATH).read_bytes()),
        "targets": len(targets),
        "notdef_ink_pixels": int((nd > 2).sum()),
        "missing": missing,
        "empty": empty,
        "notdef_matches": notdef_hits,
    }


def build_atlas(M):
    t0 = time.time()
    ch = M["ch"]
    slot_of = M["slot_of"]
    targets = M["targets"]
    mapping = M["mapping"]
    protected = M["protected"]
    prot_slots = sorted(M["protected_slots"])
    carrier_slot_list = M["carrier_slot_list"]
    carrier_slot_set = set(carrier_slot_list)

    # ---- original entry 12 -------------------------------------------------
    ents = K.load_bns_entries(BNS)
    off, size = ents[ENTRY12_INDEX]
    assert (off, size) == (ENTRY12_OFF, ENTRY12_LEN), (hex(off), size)
    raw = K.entry_bytes(BNS, ents, ENTRY12_INDEX)
    assert len(raw) == ENTRY12_LEN
    orig_sha = sha256_bytes(raw)
    assert orig_sha == ENTRY12_ORIG_SHA256, orig_sha
    ver, fsz, texs, end = K.parse_g1t(raw, 0)
    assert ver == "0050" and fsz == ENTRY12_LEN and len(texs) == 5 and end == ENTRY12_LEN
    for p in range(4):
        assert (texs[p].w, texs[p].h) == (1024, 1024) and texs[p].fmt == 8
        assert texs[p].data_off + texs[p].expected_size() <= ENTRY12_LEN
    assert (texs[4].w, texs[4].h) == (256, 256) and texs[4].fmt == 8
    assert texs[4].data_off + texs[4].expected_size() == ENTRY12_LEN
    page_payload = [(texs[p].data_off, texs[p].expected_size()) for p in range(4)]

    log(f"[atlas] original entry12 ok: {len(raw)} B sha={orig_sha[:16]}…")

    # ---- render + patch ----------------------------------------------------
    cells = {}
    expected_blocks = [set() for _ in range(4)]
    raw_mut = bytearray(raw)
    for i, t in enumerate(targets):
        c = mapping[t]
        slot = slot_of[c]
        page, row, col = slot_coords(slot)
        assert 0 <= page <= 3, (t, c, slot)
        cell = render_glyph(t, FONT_SIZE, FONT_WEIGHT)
        assert cell.shape == (CELL_SIZE, CELL_SIZE) and cell.dtype == np.uint8
        # 1px margin: outer ring must be fully transparent
        assert cell[0, :].max() == 0 and cell[-1, :].max() == 0
        assert cell[:, 0].max() == 0 and cell[:, -1].max() == 0
        assert cell.max() > 0
        cells[t] = cell
        base = texs[page].data_off
        for by in range(8):
            for bx in range(8):
                blk = encode_dxt5_alpha_block(cell[by * 4 : by * 4 + 4, bx * 4 : bx * 4 + 4])
                assert len(blk) == 16
                bidx = (row * 8 + by) * BLOCKS_PER_ROW + (col * 8 + bx)
                boff = base + bidx * 16
                raw_mut[boff : boff + 16] = blk
                expected_blocks[page].add(bidx)
        if (i + 1) % 100 == 0:
            log(f"[atlas] rendered+patched {i + 1}/{len(targets)}")
    assert sum(len(s) for s in expected_blocks) == 625 * 64 == 40000

    out = bytes(raw_mut)
    assert len(out) == ENTRY12_LEN
    sha = sha256_bytes(out)
    ENTRY12_FULL.write_bytes(out)
    log(f"[atlas] wrote {ENTRY12_FULL} ({len(out)} B) sha={sha[:16]}…")

    # ---- parse output back -------------------------------------------------
    ver2, fsz2, texs2, end2 = K.parse_g1t(out, 0)
    assert ver2 == "0050" and fsz2 == ENTRY12_LEN and len(texs2) == 5 and end2 == ENTRY12_LEN
    for p in range(4):
        assert (texs2[p].data_off, texs2[p].expected_size()) == page_payload[p]

    # ---- byte-level diff: every changed byte must be inside a carrier block
    orig_u8 = np.frombuffer(raw, dtype=np.uint8)
    new_u8 = np.frombuffer(out, dtype=np.uint8)
    diffmask = orig_u8 != new_u8
    allowed = np.zeros(len(raw), dtype=bool)
    for p in range(4):
        base = texs[p].data_off
        for bidx in expected_blocks[p]:
            allowed[base + bidx * 16 : base + bidx * 16 + 16] = True
    assert not np.any(diffmask & ~allowed), "changed bytes outside carrier blocks!"
    changed_bytes = int(diffmask.sum())
    block_diff = {"pages": [], "changed_bytes": changed_bytes, "allowed_bytes": int(allowed.sum())}
    total_diff_blocks = 0
    for p in range(4):
        base, nbytes = page_payload[p]
        oa = np.frombuffer(raw, dtype=np.uint8, count=nbytes, offset=base).reshape(-1, 16)
        na = np.frombuffer(out, dtype=np.uint8, count=nbytes, offset=base).reshape(-1, 16)
        dset = set(int(x) for x in np.flatnonzero(np.any(oa != na, axis=1)))
        assert dset <= expected_blocks[p], f"page {p}: diff block outside carrier cells"
        total_diff_blocks += len(dset)
        block_diff["pages"].append(
            {
                "page": p,
                "data_off": base,
                "payload_bytes": nbytes,
                "expected_carrier_blocks": len(expected_blocks[p]),
                "diff_blocks": len(dset),
                "identical_blocks": len(expected_blocks[p]) - len(dset),
            }
        )
    block_diff["diff_blocks_total"] = total_diff_blocks
    block_diff["expected_carrier_blocks_total"] = 40000
    block_diff["page4_and_header_identical"] = bool(
        raw[: texs[0].data_off] == out[: texs[0].data_off]
        and raw[texs[4].data_off :] == out[texs[4].data_off :]
    )
    assert block_diff["page4_and_header_identical"]
    # regions between payloads (texture info headers) unchanged
    outside_payloads = np.ones(len(raw), dtype=bool)
    for p in range(4):
        base, nbytes = page_payload[p]
        outside_payloads[base : base + nbytes] = False
    outside_payloads[texs[4].data_off :] = False
    assert not np.any(diffmask & outside_payloads)
    block_diff["non_payload_bytes_identical"] = True

    # ---- decode original + patched pages -----------------------------------
    t1 = time.time()
    pages_orig = [K.decode_texture(raw, texs[p]) for p in range(4)]
    pages_new = [K.decode_texture(out, texs[p]) for p in range(4)]
    log(f"[atlas] decoded 4+4 pages in {time.time() - t1:.1f}s")

    # ---- per-glyph decode-back MAE -----------------------------------------
    per_glyph = {}
    maes = []
    for t in targets:
        c = mapping[t]
        slot = slot_of[c]
        page, row, col = slot_coords(slot)
        cell = cells[t]
        sl = (slice(row * 32, (row + 1) * 32), slice(col * 32, (col + 1) * 32))
        got = pages_new[page][sl][:, :, 3]
        orig_a = pages_orig[page][sl][:, :, 3]
        diff = np.abs(got.astype(np.int16) - cell.astype(np.int16))
        mae = float(diff.mean())
        mx = int(diff.max())
        rmse = float(math.sqrt(float((diff.astype(np.float64) ** 2).mean())))
        mae_orig = float(np.abs(got.astype(np.int16) - orig_a.astype(np.int16)).mean())
        ink_render = int((cell > 2).sum())
        ink_dec = int((got > 32).sum())
        changed = bool(np.any(got != orig_a))
        closer = bool(mae < mae_orig)
        assert got.max() > 0 and ink_dec > 0 and ink_render > 0, (t, c)
        assert changed, (t, c)
        assert closer, (t, c, mae, mae_orig)
        per_glyph[t] = {
            "mae": round(mae, 3),
            "max_error": mx,
            "rmse": round(rmse, 3),
            "mae_vs_original_carrier_glyph": round(mae_orig, 3),
            "closer_to_target": closer,
            "ink_pixels_render": ink_render,
            "ink_pixels_decoded": ink_dec,
            "decoded_max": int(got.max()),
            "cell_changed_vs_original": changed,
        }
        maes.append(mae)
    maes = np.array(maes)
    worst_idx = np.argsort(-maes)[:8]
    mae_stats = {
        "mean": round(float(maes.mean()), 3),
        "median": round(float(np.median(maes)), 3),
        "p95": round(float(np.percentile(maes, 95)), 3),
        "min": round(float(maes.min()), 3),
        "max": round(float(maes.max()), 3),
        "max_abs_pixel_error": int(max(v["max_error"] for v in per_glyph.values())),
        "max_rmse": round(float(max(v["rmse"] for v in per_glyph.values())), 3),
        "worst": [
            {"char": targets[int(i)], "carrier": mapping[targets[int(i)]], **per_glyph[targets[int(i)]]}
            for i in worst_idx
        ],
    }
    for cd in M["carrier_details"]:
        cd.update(per_glyph[cd["char"]])
    log(
        f"[atlas] MAE mean={mae_stats['mean']} median={mae_stats['median']} p95={mae_stats['p95']} "
        f"max={mae_stats['max']} maxerr={mae_stats['max_abs_pixel_error']}"
    )

    # ---- slot alpha / RGBA verification ------------------------------------
    def slot_arrays(pages, slot):
        pg, r, c = slot_coords(slot)
        return pages[pg][r * 32 : (r + 1) * 32, c * 32 : (c + 1) * 32]

    all_slots = list(range(3734))
    non_carrier = [s for s in all_slots if s not in carrier_slot_set]
    assert len(non_carrier) == 3734 - 625 == 3109
    assert len(prot_slots) == 2760
    assert set(prot_slots) <= set(non_carrier)

    prot_alpha_max = 0
    prot_rgba_max = 0
    prot_pixels = 0
    for slot in prot_slots:
        a = slot_arrays(pages_orig, slot)
        b = slot_arrays(pages_new, slot)
        d = np.abs(a.astype(np.int16) - b.astype(np.int16))
        prot_alpha_max = max(prot_alpha_max, int(d[:, :, 3].max()))
        prot_rgba_max = max(prot_rgba_max, int(d.max()))
        prot_pixels += int((d[:, :, 3] != 0).sum())
    assert prot_alpha_max == 0 and prot_rgba_max == 0 and prot_pixels == 0

    nc_alpha_max = 0
    nc_rgba_max = 0
    nc_diff_pixels = 0
    for slot in non_carrier:
        a = slot_arrays(pages_orig, slot)
        b = slot_arrays(pages_new, slot)
        d = np.abs(a.astype(np.int16) - b.astype(np.int16))
        nc_alpha_max = max(nc_alpha_max, int(d[:, :, 3].max()))
        nc_rgba_max = max(nc_rgba_max, int(d.max()))
        nc_diff_pixels += int((d != 0).any(axis=2).sum())
    assert nc_alpha_max == 0 and nc_rgba_max == 0 and nc_diff_pixels == 0

    # carrier cells: all changed, page distribution, decoded max
    carrier_alpha_changed = 0
    carrier_decoded_max_min = 255
    carrier_decoded_max_max = 0
    for t in targets:
        c = mapping[t]
        slot = slot_of[c]
        a = slot_arrays(pages_orig, slot)
        b = slot_arrays(pages_new, slot)
        if np.any(a[:, :, 3] != b[:, :, 3]):
            carrier_alpha_changed += 1
        m = int(b[:, :, 3].max())
        carrier_decoded_max_min = min(carrier_decoded_max_min, m)
        carrier_decoded_max_max = max(carrier_decoded_max_max, m)
    assert carrier_alpha_changed == 625

    pages_dist = dict(collections.Counter(slot_of[c] // 1024 for c in M["carriers"]))

    # ---- Noto coverage -----------------------------------------------------
    noto = check_noto_coverage(targets)
    assert not noto["missing"], noto["missing"]

    verify = {
        "entry12_original": {
            "path": "work/extracted/PS3_GAME/USRDIR/LINKDATA_PS3.BNS",
            "entry_index": ENTRY12_INDEX,
            "offset": "0x%X" % ENTRY12_OFF,
            "length": ENTRY12_LEN,
            "sha256": orig_sha,
        },
        "entry12_full": {
            "path": "work/r4/entry12_full.bin",
            "length": len(out),
            "sha256": sha,
            "parse_ok": True,
            "g1t_version": ver2,
            "g1t_file_size": fsz2,
            "textures": [
                {
                    "index": t.index,
                    "format": t.fmt,
                    "width": t.w,
                    "height": t.h,
                    "data_off": t.data_off,
                    "payload_bytes": t.expected_size(),
                }
                for t in texs2
            ],
            "slot_formula": "slot = page*1024 + row*32 + col",
            "cell": "32x32 = 8x8 DXT5 blocks; white RGB, 8-level alpha",
        },
        "mapping": {
            "all_nonascii_new_chars": len(M["allc"]),
            "changed_chars": len(ch["changed_chars"]),
            "changed_chars_covered": len(set(ch["changed_chars"]) & set(M["char_map"])),
            "direct": len(M["direct"]),
            "direct_changed": len(M["changed_direct"]),
            "fixed_only_direct": len(M["fixed_only_direct"]),
            "borrow": len(M["borrow"]),
            "punct": len(M["punct"]),
            "carrier": len(M["carrier_targets"]),
            "ascii_fullwidth": len(M["fw"]),
            "mapped_unique_display_chars": len(M["mapped_chars"]),
            "unmapped": [],
            "all_display_chars_in_font": True,
            "all_display_chars_2byte_cp932": True,
        },
        "protected": {
            "count": len(sorted(M["protected"])),
            "slots": len(prot_slots),
            "pixels": len(prot_slots) * 1024,
            "alpha_max_diff": prot_alpha_max,
            "alpha_diff_pixels": prot_pixels,
            "rgba_max_diff": prot_rgba_max,
            "breakdown": {
                "new_bns_protected": len(M["prot_new"]),
                "ui_font_chars": len(M["ui"]),
                "ui_extra_over_new_bns": len(M["ui"] - M["prot_new"]),
                "punct_targets_added": sorted(set(M["punct"].values()) - M["prot_new"] - M["ui"]),
                "ascii_fullwidth_extra": M["fw_extra"],
                "total": len(sorted(M["protected"])),
            },
            "root_scope_2749_note": {
                "root_protected": M["root_protected_count"],
                "root_spare": M["root_spare_count"],
                "difference": "11 ASCII-fullwidth targets ＃Ｔ＿ａｃｆｋｎｔｕｙ not otherwise in new BNS/UI",
            },
        },
        "spare": {
            "count": len(M["spare"]),
            "by_category": M["spare_cats"],
            "ranked_tiers": M["spare_ranked_tiers"],
            "remaining_after_carriers": len(M["spare"]) - 625,
        },
        "non_carrier": {
            "slots": len(non_carrier),
            "alpha_max_diff": nc_alpha_max,
            "rgba_max_diff": nc_rgba_max,
            "diff_pixels": nc_diff_pixels,
        },
        "carrier": {
            "assigned": 625,
            "distinct_slots": 625,
            "overlap_protected_slots": len(set(carrier_slot_list) & set(prot_slots)),
            "all_in_spare": set(M["carriers"]) <= set(M["spare"]),
            "alpha_changed_cells": carrier_alpha_changed,
            "decoded_max_min": carrier_decoded_max_min,
            "decoded_max_max": carrier_decoded_max_max,
            "page_distribution": pages_dist,
            "decoded_closer_to_target": sum(1 for v in per_glyph.values() if v["closer_to_target"]),
            "decoded_nonempty": sum(1 for v in per_glyph.values() if v["decoded_max"] > 0),
        },
        "block_diff": block_diff,
        "mae": mae_stats,
        "noto_glyph_check": noto,
        "carrier_slots_sorted": M["carrier_slot_list"],
        "runtime_seconds": round(time.time() - t0, 2),
    }
    return pages_orig, pages_new, verify


# ---------------------------------------------------------------------------
# Preview image
# ---------------------------------------------------------------------------
RE_TAG = re.compile(r"\[[^\[\]]{1,8}\]")
RE_VOICE = re.compile(r"＠(?:[0-9]+|DummyVoice)")
BG = (13, 16, 24)
PANEL = (22, 27, 38)
COLORS = {
    "direct": (245, 246, 250),
    "borrow": (255, 206, 96),
    "carrier": (116, 255, 158),
    "punct": (104, 224, 255),
    "ascii": (150, 190, 255),
    "tag": (140, 150, 170),
    "raw": (140, 150, 170),
    "unknown": (255, 90, 90),
}
SAMPLE_TEXTS = [
    ("现在的问题就是，要怎么扭转这个劣势啊", "character_quotes_b"),
    ("你这个爱闹腾的家伙。来啊，放马过来！", "character_banter"),
    ("啊啊——无聊。无聊，无聊，无聊，无聊——", "character_quotes"),
    ("各位大人啊，快跑！为了给孩子们树立榜样啊！", "character_quotes"),
    ("立花家臣。在道雪、宗茂麾下活跃。被列为立花四天王之一。", "character_bio"),
    ("德川家康与武田信玄交战，在此地遭遇其人生中唯一的一次惨败。", "battlefield_lore (首句节选)"),
    ("[0008]你这份谦逊劲儿，又让人心动了呢", "event_script (含 [tag])"),
    ("「御伽骑士·市」", "weapon_names_inline (含 ·→・)"),
    ("用A按钮", "stage_rules_inline (ASCII A→Ａ)"),
    ("我们赢了耶——！", "character_quotes (含 —→―)"),
]


def _font(size, weight=None):
    f = ImageFont.truetype(FONT_PATH, size)
    if weight:
        try:
            f.set_variation_by_name(weight)
        except Exception:
            pass
    return f


def preview_tokens(text, M):
    cm = M["char_map"]
    detail = M["char_map_detail"]
    fw = M["fw"]
    out = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == "[":
            m = RE_TAG.match(text, i)
            if m:
                out.append(("tag", m.group(0), m.group(0)))
                i = m.end()
                continue
        if c == "＠":
            m = RE_VOICE.match(text, i)
            if m:
                out.append(("tag", m.group(0), m.group(0)))
                i = m.end()
                continue
        if c in "\n\r\t\x0c\x10\x0f\x12":
            out.append(("ctrl", c, c))
            i += 1
            continue
        o = ord(c)
        if 0x20 <= o < 0x7F:
            if c in fw:
                out.append(("ascii", c, fw[c]))
            else:
                out.append(("raw", c, c))
            i += 1
            continue
        if c in cm:
            out.append((detail[c]["kind"], c, cm[c]))
        else:
            out.append(("unknown", c, c))
        i += 1
    return out


def build_preview(M, pages_orig, pages_new, verify):
    W = 1500
    slot_of = M["slot_of"]
    mapping = M["mapping"]
    targets = M["targets"]
    cd_by_char = {d["char"]: d for d in M["carrier_details"]}
    f_title = _font(27, "Bold")
    f_sub = _font(14)
    f_sec = _font(16, "Medium")
    f_src = _font(13)
    f_small = _font(11)
    f_tiny = _font(10)
    f_lbl = _font(13)
    f_grid = _font(12)
    f_arrow = _font(14)

    im = Image.new("RGB", (W, 2150), BG)
    d = ImageDraw.Draw(im)

    # ---- header -------------------------------------------------------------
    d.text((24, 16), "R4 BNS 首版 · 全量载体字库图集 entry12_full.bin 预览", font=f_title, fill=(236, 241, 255))
    d.text(
        (24, 58),
        "625 个缺失简体字 → 未使用的 spare 槽位（32×32 格，Noto Sans SC Medium 30px，1px 边距，DXT5 alpha 重编码）；"
        "从原始 entry12（4,259,948 B）重建，其余字节/槽位原样保留",
        font=f_sub,
        fill=(178, 192, 214),
    )
    v = verify
    d.text(
        (24, 82),
        f"char_map 3,244（direct 1,932 / borrow 685 / punct 2 / carrier 625） · protected 2,760 槽 α 差异 = 0 · "
        f"spare 剩余 {v['spare']['remaining_after_carriers']} · 回读 MAE 均值 {v['mae']['mean']}/255（最大 {v['mae']['max']}）",
        font=f_sub,
        fill=(190, 206, 228),
    )
    # legend
    lx = 24
    for kind, label in [
        ("direct", "direct 原字"),
        ("borrow", "borrow 借字"),
        ("carrier", "carrier 重绘"),
        ("punct", "punct ・/―"),
        ("ascii", "ASCII 全角"),
        ("tag", "tag/voice(写入保留 ASCII)"),
    ]:
        d.rectangle([lx, 112, lx + 12, 124], fill=COLORS[kind])
        d.text((lx + 18, 110), label, font=f_small, fill=(176, 190, 212))
        lx += 30 + int(d.textlength(label, font=f_small)) + 18
    d.line([(24, 136), (W - 24, 136)], fill=(42, 50, 68))

    # ---- ① sample text ------------------------------------------------------
    y = 150
    d.text((24, y), "① 实际译文样文（用 entry12_full 解码后的图集 alpha 合成；下方小字为译文原文）", font=f_sec, fill=(208, 224, 250))
    y += 28
    sample_stats = []
    for text, note in SAMPLE_TEXTS:
        toks = preview_tokens(text, M)
        cnt = collections.Counter(k for k, _, _ in toks)
        assert cnt["unknown"] == 0, (text, cnt)
        # source line
        d.text((26, y), f"原文：{text}", font=f_src, fill=(126, 140, 164))
        right = f"[{note}]  carrier {cnt['carrier']} · direct {cnt['direct']} · borrow {cnt['borrow']} · punct {cnt['punct']} · ascii {cnt['ascii']}"
        d.text((W - 24, y + 1), right, font=f_tiny, fill=(110, 130, 158), anchor="ra")
        # atlas row
        x = 26
        gy = y + 19
        for kind, src, mapped in toks:
            if kind == "ctrl":
                continue
            if kind in ("tag", "raw", "unknown"):
                col = COLORS[kind]
                if kind == "unknown":
                    d.rectangle([x, gy + 2, x + 26, gy + 28], outline=col, width=2)
                    x += 30
                else:
                    d.text((x, gy + 5), mapped, font=_font(20), fill=col)
                    x += int(d.textlength(mapped, font=_font(20))) + 2
                continue
            slot = slot_of[mapped]
            pg, r, c = slot_coords(slot)
            alpha = pages_new[pg][r * 32 : (r + 1) * 32, c * 32 : (c + 1) * 32, 3]
            tile = Image.fromarray(alpha, "L")
            im.paste(Image.new("RGB", (32, 32), COLORS[kind]), (x, gy), tile)
            x += 33
        sample_stats.append(
            {
                "text": text,
                "note": note,
                "counts": dict(cnt),
                "rendered_px": x - 26,
            }
        )
        y += 60
    assert y < 800, y
    d.line([(24, y + 4), (W - 24, y + 4)], fill=(42, 50, 68))

    # ---- ② carrier before -> after (top 40 by frequency) --------------------
    y += 16
    d.text(
        (24, y),
        "② 载体槽 before → after（高频前 40 / 625；左=原始 carrier 字形，右=重绘简体字形，均从 entry12_full 解码 alpha 提取）",
        font=f_sec,
        fill=(208, 224, 250),
    )
    y += 28
    top40 = targets[:40]
    col_w = 146
    row_h = 70
    x0 = 24
    y0 = y
    for i, t in enumerate(top40):
        c = mapping[t]
        slot = slot_of[c]
        pg, r, col = slot_coords(slot)
        oa = pages_orig[pg][r * 32 : (r + 1) * 32, col * 32 : (col + 1) * 32, 3]
        na = pages_new[pg][r * 32 : (r + 1) * 32, col * 32 : (col + 1) * 32, 3]
        ix = x0 + (i % 10) * col_w
        iy = y0 + (i // 10) * row_h
        im.paste(Image.new("RGB", (34, 34), (210, 214, 224)), (ix, iy), Image.fromarray(oa, "L").resize((34, 34), Image.LANCZOS))
        d.text((ix + 37, iy + 7), "→", font=f_arrow, fill=(130, 150, 178))
        im.paste(Image.new("RGB", (34, 34), COLORS["carrier"]), (ix + 54, iy), Image.fromarray(na, "L").resize((34, 34), Image.LANCZOS))
        cd = cd_by_char[t]
        d.text((ix, iy + 37), f"{t}→{c}", font=f_lbl, fill=(255, 224, 150))
        d.text((ix, iy + 52), f"{cd['cp932']} · slot {slot} · p{pg}", font=f_tiny, fill=(140, 158, 184))
    y = y0 + 4 * row_h + 6
    d.line([(24, y + 4), (W - 24, y + 4)], fill=(42, 50, 68))

    # ---- ③ all 625 carriers grid (sorted by slot) ---------------------------
    y += 16
    d.text(
        (24, y),
        "③ 全部 625 个载体槽新字形（按 slot 升序；白=解码后的目标字形，黄字=该槽承载的目标字；对应 carrier/槽号见 char_mapping.json）",
        font=f_sec,
        fill=(208, 224, 250),
    )
    y += 26
    grid = sorted(M["carrier_details"], key=lambda x: x["slot"])
    assert len(grid) == 625
    cols = 37
    dx = 36
    dy = 44
    x0 = 62
    y0 = y
    for i, cd in enumerate(grid):
        t = cd["char"]
        slot = cd["slot"]
        pg, r, col = slot_coords(slot)
        alpha = pages_new[pg][r * 32 : (r + 1) * 32, col * 32 : (col + 1) * 32, 3]
        ix = x0 + (i % cols) * dx
        iy = y0 + (i // cols) * dy
        im.paste(Image.new("RGB", (28, 28), (238, 242, 250)), (ix, iy), Image.fromarray(alpha, "L").resize((28, 28), Image.LANCZOS))
        d.text((ix + 7, iy + 29), t, font=f_grid, fill=(255, 220, 150))
    nrows = (len(grid) + cols - 1) // cols
    y = y0 + nrows * dy + 6
    d.line([(24, y + 4), (W - 24, y + 4)], fill=(42, 50, 68))

    # ---- footer -------------------------------------------------------------
    y += 16
    d.text(
        (24, y),
        f"entry12_full.bin: {v['entry12_full']['length']:,} B · SHA-256 {v['entry12_full']['sha256']}",
        font=f_src,
        fill=(214, 226, 244),
    )
    y += 22
    d.text(
        (24, y),
        f"原始 entry12 SHA-256 {v['entry12_original']['sha256']} · 差异字节 {v['block_diff']['changed_bytes']:,}/640,000（仅 40,000 个 carrier DXT5 块内）；"
        f"page4 与 header 逐字节不变",
        font=f_small,
        fill=(160, 176, 200),
    )
    y += 20
    d.text(
        (24, y),
        f"保护校验：protected {v['protected']['count']} 槽（{v['protected']['pixels']:,} px）alpha 最大差 {v['protected']['alpha_max_diff']}；"
        f"全部非载体 {v['non_carrier']['slots']} 槽 RGBA 最大差 {v['non_carrier']['rgba_max_diff']}；载体 625/625 格均改变、解码非空、更接近目标字",
        font=f_small,
        fill=(160, 176, 200),
    )
    y += 20
    d.text(
        (24, y),
        f"DXT5 回读误差（625 字）：MAE 均值 {v['mae']['mean']} / 中位 {v['mae']['median']} / P95 {v['mae']['p95']} / 最大 {v['mae']['max']}（单位 /255；单像素最大 |Δ|={v['mae']['max_abs_pixel_error']}）；"
        f"载体页面分布 p0/p1/p2/p3 = {v['carrier']['page_distribution'].get(0, 0)}/{v['carrier']['page_distribution'].get(1, 0)}/{v['carrier']['page_distribution'].get(2, 0)}/{v['carrier']['page_distribution'].get(3, 0)}",
        font=f_small,
        fill=(160, 176, 200),
    )
    y += 26
    H = y + 18
    im = im.crop((0, 0, W, H))
    im.save(PREVIEW_PNG)
    log(f"[preview] wrote {PREVIEW_PNG} ({W}x{H})")
    return sample_stats


# ---------------------------------------------------------------------------
# Outputs: char_mapping.json / carrier_table.tsv / verify / report
# ---------------------------------------------------------------------------
def write_outputs(M, verify, sample_stats):
    ch = M["ch"]
    slot_of = M["slot_of"]
    v = verify
    entry = v["entry12_full"]

    # ---- carrier_table.tsv --------------------------------------------------
    cols = [
        "char", "carrier", "slot", "cp932", "page", "row", "col", "target_freq", "tier",
        "mae", "max_error", "rmse", "mae_vs_original_carrier_glyph", "ink_pixels_render",
        "ink_pixels_decoded", "decoded_max",
    ]
    lines = ["\t".join(cols)]
    for d in M["carrier_details"]:
        lines.append("\t".join(str(d.get(k, "")) for k in cols))
    CARRIER_TSV.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # ---- char_mapping.json --------------------------------------------------
    cmap = {
        "schema": "r4-char-mapping-v1",
        "description": (
            "R4 BNS first-release char mapping: all non-ASCII chars in new BNS strings -> cp932 display char + slot; "
            "ASCII -> fullwidth. Generated by tools/r4/build_full_atlas.py."
        ),
        "sources": {
            "charset": "work/r4/charset.json",
            "coverage_report": "work/font/coverage_report.json",
            "ui_inventory": "work/ui/eboot_ui_inventory.jsonl",
            "strings": "work/r4/strings.jsonl",
            "font_table": "EBOOT cp932 table 0x7F7770 (via coverage_report.slot_of)",
            "prior_common_3500": "research/prior_font/data__font__vendor__common_3500.txt",
            "prior_game_text_charset": "research/prior_font/data__font__game_text_charset.json",
            "noto_font": v["noto_glyph_check"]["font_path"],
        },
        "entry12_full": "work/r4/entry12_full.bin",
        "entry12_full_size": entry["length"],
        "entry12_full_sha256": entry["sha256"],
        "entry12_original_sha256": ENTRY12_ORIG_SHA256,
        "entry12_original_offset": "0x%X" % ENTRY12_OFF,
        "entry12_original_length": ENTRY12_LEN,
        "char_map": M["char_map"],
        "char_map_detail": M["char_map_detail"],
        "carrier": M["mapping"],
        "carrier_slots": M["carrier_slots"],
        "carrier_to_slot": M["carrier_to_slot"],
        "carrier_slot_list": M["carrier_slot_list"],
        "carrier_details": M["carrier_details"],
        "protected_count": len(M["protected"]),
        "spare_count": len(M["spare"]),
        "spare": len(M["spare"]),
        "protected_chars": sorted(M["protected"]),
        "protected_slots": M["protected_slots"],
        "protected_breakdown": v["protected"]["breakdown"],
        "protected_scope_note": v["protected"]["root_scope_2749_note"],
        "spare_chars": M["spare"],
        "spare_slots": sorted(slot_of[c] for c in M["spare"]),
        "spare_by_category": M["spare_cats"],
        "spare_ranked_tiers": M["spare_ranked_tiers"],
        "ascii_fullwidth": M["fw"],
        "punct": M["punct"],
        "stats": {
            "changed_chars_total": len(ch["changed_chars"]),
            "changed_chars_covered": len(set(ch["changed_chars"]) & set(M["char_map"])),
            "all_new_string_nonascii_chars": len(M["allc"]),
            "all_chars_covered": len(set(M["allc"]) & set(M["char_map"])),
            "direct": len(M["direct"]),
            "direct_changed": len(M["changed_direct"]),
            "fixed_only_direct": len(M["fixed_only_direct"]),
            "borrow": len(M["borrow"]),
            "punct": len(M["punct"]),
            "carrier": len(M["carrier_targets"]),
            "ascii_fullwidth": len(M["fw"]),
            "uncovered": [],
            "carrier_slots_distinct": 625,
            "carrier_pages": v["carrier"]["page_distribution"],
            "spare_remaining_after_carriers": len(M["spare"]) - 625,
            "mae_mean": v["mae"]["mean"],
            "mae_median": v["mae"]["median"],
            "mae_p95": v["mae"]["p95"],
            "mae_max": v["mae"]["max"],
            "mae_max_abs_pixel_error": v["mae"]["max_abs_pixel_error"],
            "protected_alpha_max_diff": v["protected"]["alpha_max_diff"],
            "non_carrier_rgba_max_diff": v["non_carrier"]["rgba_max_diff"],
            "diff_blocks": v["block_diff"]["diff_blocks_total"],
            "changed_bytes": v["block_diff"]["changed_bytes"],
            "entry12_full_size": entry["length"],
            "entry12_full_sha256": entry["sha256"],
        },
        "notes": [
            "char_map covers ALL non-ASCII chars in reconstructed new BNS strings: 3,244 = 1,932 direct + 685 borrow + 2 punct + 625 carrier. "
            "This includes all 3,007 changed chars plus 237 fixed-row-only chars (direct, identity mapping; harmless if writer skips unchanged rows).",
            "ASCII strategy: text ASCII -> ascii_fullwidth (48 entries; space -> U+3000), except [tags] and ＠voice tokens kept ASCII by the writer; "
            "the 11 fullwidth targets ＃Ｔ＿ａｃｆｋｎｔｕｙ are protected so ASCII output cannot hit a redrawn carrier slot.",
            "Carrier pairing: targets sorted by frequency in new strings (desc, tie by codepoint) are paired with carriers ranked: "
            "non-hanzi spare (by slot) -> L2 hanzi not in prior game-text charset -> L2 hanzi in prior game-text charset -> L1 hanzi not in prior game-text charset and not in common-3500.",
            "cp932 hex is the big-endian 2-byte Shift-JIS code of the mapped display char; slot = page*1024+row*32+col.",
            "Use char_map as {source_char: display_char} for cp932 encoding; punct is also included in char_map and provided separately.",
        ],
    }
    MAPPING_JSON.write_text(json.dumps(cmap, ensure_ascii=False, indent=1), encoding="utf-8")
    VERIFY_JSON.write_text(json.dumps(verify, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"[out] wrote {MAPPING_JSON} ({MAPPING_JSON.stat().st_size} B), {VERIFY_JSON}, {CARRIER_TSV}")
    return cmap


def write_report(M, v, preview_samples):
    ch = M["ch"]
    slot_of = M["slot_of"]
    entry = v["entry12_full"]
    top = sorted(M["carrier_details"], key=lambda d: (-d["target_freq"], ord(d["char"])))
    L = []
    A = L.append

    A("# R4 P0-1 全量载体映射与字库图集（BNS 首版）报告")
    A("")
    A("生成脚本：`tools/r4/build_full_atlas.py`（可复现；读取原始 `LINKDATA_PS3.BNS` entry 12，不覆盖原始文件）。")
    A("")
    A("## 1. 产物清单")
    A("")
    A("| 产物 | 大小 | SHA-256 / 说明 |")
    A("|---|---|---|")
    A(f"| `work/r4/char_mapping.json` | {MAPPING_JSON.stat().st_size:,} B | 全量映射（3,244 非 ASCII + 48 ASCII 全角） |")
    A(f"| `work/r4/entry12_full.bin` | {entry['length']:,} B | `{entry['sha256']}` |")
    A(f"| `work/r4/font_full_preview.png` | {PREVIEW_PNG.stat().st_size:,} B | 解码图集预览（样文 + before/after + 625 字网格） |")
    A(f"| `work/r4/font_full_verify.json` | {VERIFY_JSON.stat().st_size:,} B | 机器可读校验证据（含逐字 MAE） |")
    A(f"| `work/r4/carrier_table.tsv` | {CARRIER_TSV.stat().st_size:,} B | 625 载体平表（逐字 MAE/槽位/cp932） |")
    A("| `tools/r4/build_full_atlas.py` | — | 构建/校验/预览/报告脚本 |")
    A("")
    A(f"- 原始 entry 12：`LINKDATA_PS3.BNS` 偏移 `0x{ENTRY12_OFF:X}`、长度 `0x{ENTRY12_LEN:X}` = {ENTRY12_LEN:,} B，"
      f"SHA-256 `{ENTRY12_ORIG_SHA256}`（核对一致）。")
    A(f"- 输出 entry 12：`{entry['sha256']}`，等长 {entry['length']:,} B；G1T `{entry['g1t_version']}` 重新解析通过（4×1024² + 1×256² DXT5）。")
    A("")
    A("## 2. 字符映射（`char_map`）")
    A("")
    A("`char_map` 覆盖**新 BNS 全部非 ASCII 字符**（不只是 changed 行，fixed 行写到同一映射也不会缺字）：")
    A("")
    A("| 类别 | 数量 | 说明 |")
    A("|---|---|---|")
    A(f"| direct | {len(M['direct'])} | 原字在 EBOOT cp932 字库表（含 changed 的 {len(M['changed_direct'])} + fixed-only 的 {len(M['fixed_only_direct'])}）→ 原字 |")
    A(f"| borrow | {len(M['borrow'])} | 不在字库，R1 borrow map 目标在字库 → 目标字（繁体/日文形） |")
    A(f"| punct | {len(M['punct'])} | `·`→`・`、`—`→`―` |")
    A(f"| carrier | {len(M['carrier_targets'])} | 其余缺失简体字 → 载体重绘槽（见 §4） |")
    A(f"| **合计** | **{len(M['allc'])}** | 其中 changed 行字符 {len(ch['changed_chars'])} 个全部覆盖（无未映射）；另含 237 个仅在 fixed 行出现的 direct 字 |")
    A(f"| ASCII 全角 | {len(M['fw'])} | `ascii_fullwidth`；空格→`　`(U+3000)，其余 `ord+0xFEE0`；`[tags]`/`＠voice` 由 writer 保留 ASCII |")
    A("")
    A("- 覆盖校验：`changed_chars` 3,007 / 3,007 命中；`all_chars` 3,244 / 3,244 命中；无未映射。")
    A(f"- 所有映射目标均在字库表且为 2 字节 cp932（唯一显示字 {len(M['mapped_chars'])} 个，非法 0 个）；`char_map_detail` 给出每字 kind/mapped/slot/cp932。")
    A("- `tools/r4/encoding.py` 需要的字段：`char_map`、`ascii_fullwidth`、`punct`（均已提供；`punct` 也已并入 `char_map`）。")
    A("")
    A("## 3. 保护集与 spare（与 root 2,749/985 口径的差异说明）")
    A("")
    A("保护集（不能重绘的槽）= 新 BNS 全部用字（2,483）∪ EBOOT UI 用到的字库字符（共 1,841；其中 265 个不在此前 2,483 中）∪ 标点目标 `・`/`―` ∪ **ASCII 全角映射的全部 48 个目标字**。")
    A("")
    A("| 项目 | 数量 |")
    A("|---|---|")
    A(f"| new BNS protected（all_chars∩FONT ∪ borrow targets） | {len(M['prot_new'])} |")
    A(f"| EBOOT UI 字库字符（额外于上） | {len(M['ui'] - M['prot_new'])} |")
    A(f"| punct 目标新增（`・` 已在 new/UI 中，仅 `―` 新增） | {len(set(M['punct'].values()) - M['prot_new'] - M['ui'])} |")
    A(f"| ASCII 全角额外保护（`＃Ｔ＿ａｃｆｋｎｔｕｙ`） | {len(M['fw_extra'])} |")
    A(f"| **protected 合计** | **{len(M['protected'])}** |")
    A(f"| **spare** | **{len(M['spare'])}** |")
    A("")
    A("**为什么不是 2,749 / 985：** root 先前口径 = new BNS 2,483 + UI 额外 265 + `―` = 2,749、spare 985，但漏掉了 11 个仅被 ASCII 全角映射使用的目标字 `＃Ｔ＿ａｃｆｋｎｔｕｙ`。"
      "`tools/r4/encoding.py` 会把 ASCII `# T _ a c f k n t u y` 映射为这些全角字（`strings.jsonl` 中实际出现 `T`、`_`、`a c f k n t u y`）；"
      "若这些槽进入 spare 被选作 carrier，ASCII 文本就会显示成重绘的汉字。因此本版把它们并入保护集：**protected 2,760 / spare 974**（仍余 349 槽）。")
    A("")
    A(f"- spare 构成（974）：hanzi {M['spare_cats'].get('hanzi', 0)}、kana {M['spare_cats'].get('kana', 0)}、fullwidth_ascii {M['spare_cats'].get('fullwidth_ascii', 0)}、other {M['spare_cats'].get('other', 0)}。")
    A(f"- 分配 625 后剩余 **{len(M['spare']) - 625}** 个 spare 槽未使用（含 323-317=6 个 L1 非 prior game-text 非 common3500、143 个 L1 common3500、122 L1 prior game-text、78 L1 prior game-text common3500；全部非 hanzi 槽——other 79 / kana 29 / fullwidth_ascii 25——已用尽）。")
    A("")
    A("## 4. 载体槽分配（625）")
    A("")
    A("候选排序（确定性；按 slot 升序取用）：")
    A("")
    A("| 层级 | 候选数 | 选用 |")
    A("|---|---|---|")
    tiers = M["spare_ranked_tiers"]
    used_tier = collections.Counter(d["tier"] for d in M["carrier_details"])
    for label in [
        "non_hanzi",
        "hanzi_L2_not_in_prior_game_text",
        "hanzi_L2_in_prior_game_text",
        "hanzi_L1_not_in_prior_game_text_not_common3500",
        "hanzi_L1_not_in_prior_game_text_common3500",
        "hanzi_L1_in_prior_game_text_not_common3500",
        "hanzi_L1_in_prior_game_text_common3500",
    ]:
        A(f"| `{label}` | {tiers.get(label, 0)} | {used_tier.get(label, 0)} |")
    A("")
    A(f"合计：非 hanzi **133**（other 79 / kana 29 / fullwidth_ascii 25，全部用尽）→ L2 汉字 **175**（139 不在 prior game-text + 36 在）→ L1 非 prior game-text 且非 common3500 **317**。共 625，slot 互不重复，且与 protected 槽交集为 0。")
    A("")
    A("**配对规则**：缺失目标字按新 BNS 出现频次降序（tie 按码点），依次配给上述载体序列；即最高频目标字优先占用风险最低的 non-hanzi 槽位。")
    A("")
    A("页面分布：" + "、".join(f"page{p} = {v['carrier']['page_distribution'].get(p, 0)}" for p in range(4)) + "（slot 范围 0–3733；page3 仅 3072–3733 有效）。")
    A("")
    A("高频前 24 个映射：")
    A("")
    A("| 目标字 | 频次 | carrier | cp932 | slot | page | tier |")
    A("|---|---|---|---|---|---|---|")
    for d in top[:24]:
        A(f"| {d['char']} | {d['target_freq']} | {d['carrier']} | {d['cp932']} | {d['slot']} | {d['page']} | `{d['tier']}` |")
    A("")
    A("完整 625 条见 §9 附录、`work/r4/char_mapping.json`（`carrier`/`carrier_slots`/`carrier_details`）与 `work/r4/carrier_table.tsv`。")
    A("")
    A("## 5. 图集构建（入口与块级 patch）")
    A("")
    A("- 原始 entry 12 为 G1T `0050`：4×1024² DXT5 + 1×256² DXT5；32×32 字格，1px 透明边距（`render_glyph` 渲染时会 clamp 到至少 1px）；`slot = page*1024 + row*32 + col`。")
    A("- 4 个 1024² 页的 payload 偏移：`0x4C`、`0x10001C`(1048660)、`0x2000BC`(2097244)、`0x30015C`(3145828)；page4（256²）偏移 `0x4000AC`(4194412)，未改动。")
    A("- 对每个 carrier：用 `tools/font/font_report.py::render_glyph(target, 30, 'Medium')` 渲染 32×32（Noto Sans SC VF，1px margin），切成 8×8 个 4×4 DXT5 alpha 块，"
      "以 `encode_dxt5_alpha_block` 编码（白 RGB，a0/a1 8 级插值），只写该 32×32 格对应的 64 个 16B 块到 `raw_mut`；其他字节不动。")
    A(f"- 共 patch 625×64 = **40,000** 个 DXT5 块（允许范围 640,000 B）；块级比对显示 **{v['block_diff']['diff_blocks_total']:,}/40,000** 块与原始不同，实际差异字节 **{v['block_diff']['changed_bytes']:,}** B"
      f"（每个块都有变化，但块内部分字节——如白色 RGB 或 alpha 端点——与原值相同，故差异字节少于 640,000 B）；page4 与 header/纹理信息字节逐字节不变。")
    A("- 输出由原始 entry12 一次性生成（不是在 12 字 PoC 上叠加）。")
    A("")
    A("## 6. 校验结果")
    A("")
    A("| 校验项 | 结果 |")
    A("|---|---|")
    A(f"| 输出大小 = 4,259,948 B | ✅ {entry['length']:,} B |")
    A(f"| G1T 重新解析（0050, 5 textures, fsize=end） | ✅ |")
    A(f"| 原始 entry12 SHA-256 | ✅ `{ENTRY12_ORIG_SHA256[:32]}…` |")
    A(f"| 输出 entry12 SHA-256 | `{entry['sha256']}` |")
    A(f"| char_map 覆盖 changed 行字符 | ✅ 3,007 / 3,007（全量新字符串 3,244 / 3,244，无未映射） |")
    A(f"| 映射目标都在字库表且为 2 字节 cp932 | ✅ {len(M['mapped_chars'])} 个显示字，0 异常 |")
    A(f"| Noto Sans SC 字形存在（非 .notdef/空） | ✅ 625 / 625（font SHA-256 `{v['noto_glyph_check']['font_sha256'][:16]}…`） |")
    A(f"| carrier 槽 | ✅ 625 个互异；均在 spare；与 protected 交集 0 |")
    A(f"| 载体块外字节改变 | ✅ 0（差异字节全部落在 40,000 个 carrier 块内；page4/header 不变） |")
    A(f"| protected 槽 alpha 与原始 entry12 差异 | ✅ **0**（{v['protected']['count']} 槽 / {v['protected']['pixels']:,} 像素，逐槽解码比对；RGB 亦 0 差异） |")
    A(f"| 全部非载体槽（protected + 未用 spare） | ✅ {v['non_carrier']['slots']} 槽 RGBA 最大差 0（{v['non_carrier']['diff_pixels']} 像素差） |")
    A(f"| 载体格全部被重绘且解码非空 | ✅ 625 / 625 格 alpha 相对原始 carrier 字形改变；解码 alpha 峰值 {v['carrier']['decoded_max_min']}–{v['carrier']['decoded_max_max']}（均为 255） |")
    A(f"| 解码字形更接近目标字而非原 carrier 字形 | ✅ 625 / 625 |")
    worst_s = ", ".join(w["char"] + "→" + w["carrier"] + "(" + str(w["mae"]) + ")" for w in v["mae"]["worst"][:5])
    A(f"| 逐字 DXT5 回读 MAE | 均值 **{v['mae']['mean']}** / 中位 {v['mae']['median']} / P95 {v['mae']['p95']} / 最大 {v['mae']['max']}（/255）；单像素最大 \\|Δ\\| = {v['mae']['max_abs_pixel_error']}；最差：{worst_s} |")
    A("")
    A("参考：R1 12 字 PoC 的 DXT5 回读 MAE 为 1.65/255（最大误差 18）；本版 625 字均值处于同一水平（DXT5 alpha 8 级插值量化误差，非字形错误）。")
    A("")
    A("## 7. 预览图")
    A("")
    A(f"`work/r4/font_full_preview.png`（{PREVIEW_PNG.stat().st_size:,} B）内容：")
    A("")
    A("- ① 10 条实际译文样文：小字为译文原文，下方为从 `entry12_full.bin` 解码后的图集 alpha 合成；颜色区分 direct（白）/borrow（黄）/carrier（绿）/punct（青）/ASCII 全角（蓝）/tag·voice（灰，writer 保留 ASCII）；")
    A("- ② 高频前 40 个 carrier 槽 before→after（原 carrier 字形 vs 重绘字形，含 target→carrier、cp932、slot）；")
    A("- ③ 全部 625 个载体槽新字形网格（按 slot 升序，解码 alpha 绘制，黄字标目标字）；")
    A("- 底部列出 entry12 原始/新 SHA-256、保护/差异统计与 MAE。")
    A("")
    A("样文列表（均可在 `work/r4/strings.jsonl` 中检索到；`[0008]` 为说话人 tag，`＠NNNN` 为语音后缀，写入时保留 ASCII）：")
    A("")
    A("| 样文 | 说明 | 渲染统计 |")
    A("|---|---|---|")
    for s in preview_samples:
        c = s["counts"]
        A(f"| {s['text']} | {s['note']} | carrier {c.get('carrier', 0)} · direct {c.get('direct', 0)} · borrow {c.get('borrow', 0)} · punct {c.get('punct', 0)} · ascii {c.get('ascii', 0)} |")
    A("")
    A("## 8. 复现与限制")
    A("")
    A("复现：")
    A("")
    A("```bash")
    A("<HOME> tools/r4/build_full_atlas.py")
    A("```")
    A("")
    A(f"环境：Python 3.12.14、Pillow 12.3.0、numpy 2.3.5；字体 `{v['noto_glyph_check']['font_path']}`（SHA-256 `{v['noto_glyph_check']['font_sha256']}`）；脚本本次运行约 {v['runtime_seconds']} s。")
    A("")
    A("限制与已知取舍：")
    A("")
    A("1. **EBOOT UI 仍为日文**：0.1 版 UI 不做汉化，全部 UI 用字（含 `・`/`―`/全角 ASCII）已保护，不会被重绘；UI 文本编码/字形保持原样。")
    A("2. **`name_kanji` 等未纳入本轮文本盘点的表**：为使 625 个缺失简体字有槽可用，本版使用了全部 175 个 spare L2 汉字（其中 36 个出现在 prior 游戏文本字符集中）与 317 个 L1（不在 prior game-text 且不在 common-3500）。"
      "若未翻译的 `name_kanji`/人名读音等表包含这些被覆盖的罕用 L2 字，这些位置会显示成重绘的简体字（已知取舍）；本轮已尽量把 323 个“不在 prior game-text、不在 common-3500”的 L1 放在 L2 之后优先使用，且未触碰 78 个“prior game-text + common-3500”L1 与 122 个“prior game-text 非 common-3500”L1。")
    A("3. **未用 spare 仍余 349 个**（含 143 个 L1 common3500、122 个 prior game-text 非 common3500、78 个 prior game-text common3500、6 个 L1 非 prior 非 common3500）；后续若要保护更多表/字，可从这里回退调整映射（需重跑脚本）。")
    A("4. **ASCII 全角**：本版保护全部 48 个 `ascii_fullwidth` 目标（含 root 原口径遗漏的 11 个）；若 writer 对某些 ASCII 选择保留半角（`keep_ascii=True`），对应全角槽位只是被保护而未使用，无副作用。`[tags]`/`＠voice` 需由 writer 继续保持 ASCII（`encoding.py` 已如此处理）。")
    A("5. **carrier 槽 RGB**：DXT5 重编码把 carrier 格的 RGB 写成白色（原图集部分格 RGB 为黑/白混合，alpha 为字形）；游戏按 alpha 渲染，R1 PoC 与预授权方案同此；非 carrier 块 RGB 原样保留。")
    A("6. **DXT5 alpha 量化**：每块仅 8 级 alpha 插值，回读 MAE 见 §6；边缘/细笔画有轻微量化，非字形错误；如需更精细只能改图集格式/尺寸（超出本轮原位替换范围）。")
    A("7. **未做运行期验证**：本任务不运行 RPCS3；游戏内实际显示需 root/emulator 用 `entry12_full.bin` 替换 entry 12 后目视确认（建议先验证若干高频 carrier 字符与 protected 日文 UI 同屏）。")
    A("8. **inline 等长/变长重打包** 由 task-8/root 处理，与本任务无关；本任务只保证字库映射与图集字节。")
    A("")
    A("## 9. 附录：625 载体映射全表（target→carrier (slot, cp932)）")
    A("")
    A("```text")
    items = [
        f"{d['char']}→{d['carrier']}[{d['slot']},{d['cp932']}]"
        for d in sorted(M["carrier_details"], key=lambda x: x["slot"])
    ]
    per = 5
    for i in range(0, len(items), per):
        A("  ".join(items[i : i + per]))
    A("```")
    A("")
    A("逐字 MAE / tier / 频次见 `work/r4/carrier_table.tsv`；逐字 kind/slot/cp932 见 `work/r4/char_mapping.json.char_map_detail`。")
    A("")
    REPORT_MD.write_text("\n".join(L), encoding="utf-8")
    log(f"[report] wrote {REPORT_MD} ({REPORT_MD.stat().st_size} B)")


# ---------------------------------------------------------------------------
def main():
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    log("[1/5] loading inputs …")
    inp = load_inputs()
    log("[2/5] building mapping + carrier allocation …")
    M = build_mapping(inp)
    log(
        f"[map] char_map={len(M['char_map'])} (direct {len(M['direct'])}, borrow {len(M['borrow'])}, "
        f"punct {len(M['punct'])}, carrier {len(M['carrier_targets'])}); protected={len(M['protected'])}, spare={len(M['spare'])}"
    )
    log("[3/5] building atlas from original entry12 …")
    pages_orig, pages_new, verify = build_atlas(M)
    log("[4/5] writing outputs + preview + report …")
    samples = build_preview(M, pages_orig, pages_new, verify)
    write_outputs(M, verify, samples)
    write_report(M, verify, samples)
    log(f"[done] {time.time() - t0:.1f}s")
    log(f"  entry12_full: {ENTRY12_FULL}  sha256={verify['entry12_full']['sha256']}")
    log(f"  preview:      {PREVIEW_PNG}")
    log(f"  report:       {REPORT_MD}")
    log(f"  char_mapping: {MAPPING_JSON}")


if __name__ == "__main__":
    main()
