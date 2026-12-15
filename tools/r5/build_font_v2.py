#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R5 P0-1: combined BNS+UI mapping v2 + entry12_v2 atlas.

Inputs (NOT modified):
  work/r4/char_mapping.json / entry12_full.bin     R4 BNS mapping + atlas (625 carriers)
  work/r5/char_mapping_v2.json                     root v2 mapping (26 UI new carriers allocated)
  work/r5/carrier_v2_assignment.json               root 26-slot assignment
  work/r5/ui_charset.json                          UI char classification / protection budget
  work/ui/eboot_ui_inventory.jsonl, work/translation/translations/ui_formal_translated.jsonl,
  work/r5/ui_dst_pua_fixed.json                    UI source/dst (PUA fixed)
  work/extracted/PS3_GAME/USRDIR/LINKDATA_PS3.BNS  original entry 12 (for glyph restores)

R5 fixes on top of root v2 mapping (R4 625 carriers + R4 protected 2,760 slots stay byte-identical):
  * 12 UI display targets are R4 carrier display chars (their R4 slot holds a redrawn R4 glyph):
      ASCII '.' 'N' 'v' 'w' -> ．Ｎｖｗ   (R4 slots hold 啊/喊/绑/羁)
      direct 惠, 鞘                     (R4 slots hold 揍/噜)
      borrow targets 廟 噸 溌 藍 軸 頁  (R4 slots hold 芒/瑕/绚/鲑/驒/讥)
    Fix: copy the ORIGINAL DXT5 blocks of those 12 glyphs from the original entry12 into 12 alias
    slots (taken from the remaining true-free spare_v2), and point those UI mappings at the alias
    display chars.  Byte lengths are unchanged (all 2-byte cp932) and the root 26-slot assignment
    is kept as-is.
  * ascii_fullwidth in v2 = union of BNS(48) and UI(55) keys (69) with the 4 overrides above;
    ascii_fullwidth_ui = 55 (root scope), ascii_fullwidth_bns = 48 (R4 unchanged).

Outputs:
  work/r5/entry12_v2.bin           4,259,948 B G1T (R4 entry12_full + 26 new carriers + 12 restores)
  work/r5/char_mapping_v2.json     root v2 fields preserved + 12 overrides + alias/glyph_restore fields
  work/r5/font_v2_verify.json      machine-readable verification
  work/r5/font_v2_report.md        report
  work/r5/font_v2_preview.png      preview (26 new carriers, 12 restores, UI samples)
  work/r5/carrier_v2_table.tsv, work/r5/glyph_restore_table.tsv
  work/r5/ui_new_strings.jsonl     refreshed by re-running tools/r5/encode_ui.py

Run:  python tools/r5/build_font_v2.py
"""
from __future__ import annotations

import collections
import copy
import hashlib
import json
import math
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[2]
R4 = ROOT / "work/r4"
R5 = ROOT / "work/r5"
BNS = ROOT / "work/extracted/PS3_GAME/USRDIR/LINKDATA_PS3.BNS"
ORIG_OFF = 0x217800
ORIG_LEN = 0x41006C
ORIG_SHA = "4076807174afd2f319242212442cb1d1343f53c646c02024a579e1870a87370c"
R4_SHA = "429230abc04c88190a482f0401c83cb33272f24563c175a033059341ac27293a"
F_ENTRY12_V2 = R5 / "entry12_v2.bin"
F_MAP_V2 = R5 / "char_mapping_v2.json"
F_VERIFY = R5 / "font_v2_verify.json"
F_REPORT = R5 / "font_v2_report.md"
F_PREVIEW = R5 / "font_v2_preview.png"
F_CARRIER_TSV = R5 / "carrier_v2_table.tsv"
F_RESTORE_TSV = R5 / "glyph_restore_table.tsv"
F_UI_STRINGS = R5 / "ui_new_strings.jsonl"
F_UI_CHARSET = R5 / "ui_charset.json"
F_ASSIGN = R5 / "carrier_v2_assignment.json"

sys.path.insert(0, str(ROOT / "tools/font"))
import ktfont as K  # noqa: E402
from font_report import (  # noqa: E402
    FONT_PATH,
    PAGE_SIZE,
    encode_dxt5_alpha_block,
    render_glyph,
    slot_coords,
)

FONT_SIZE = 30
FONT_WEIGHT = "Medium"
BLOCKS_PER_ROW = PAGE_SIZE // 4
RE_KEEP = re.compile(r"\[[^\]]{1,8}\]|%[-0-9.]*[sd]|＠(?:[0-9]+|DummyVoice)")
FONT_CODE = {}


def log(*a):
    print(*a, flush=True)


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def cp932_hex(ch: str) -> str:
    """EBOOT font-table cp932 code (preferred; e.g. 誾=FBA7, ⅰ=FA40); fallback canonical."""
    code = FONT_CODE.get(ch)
    if code is None:
        b = ch.encode("cp932")
        assert len(b) == 2, (ch, b)
        code = int.from_bytes(b, "big")
    return "0x%04X" % code


def ispua(c: str) -> bool:
    return 0xE000 <= ord(c) <= 0xF8FF


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
def load_all():
    r4m = json.loads((R4 / "char_mapping.json").read_text(encoding="utf-8"))
    m = json.loads(F_MAP_V2.read_text(encoding="utf-8"))
    a = json.loads(F_ASSIGN.read_text(encoding="utf-8"))
    u = json.loads(F_UI_CHARSET.read_text(encoding="utf-8"))
    cov = json.loads((ROOT / "work/font/coverage_report.json").read_text(encoding="utf-8"))
    slot_of = cov["slot_of"]
    font = set(slot_of)
    assert len(slot_of) == 3734
    # EBOOT cp932 font table (0x7F7770): table code per display char (canonical cp932 differs for ⅰ/誾)
    eb = json.loads((ROOT / "work/font/eboot_slot_to_sjis.json").read_text(encoding="utf-8"))
    slot_chars = cov["slot_to_char"]
    table_codes = [int(x, 16) for x in eb["slot_to_cp932"]]
    assert len(slot_chars) == len(table_codes) == 3734 and len(set(table_codes)) == 3734
    font_code = {c: table_codes[i] for i, c in enumerate(slot_chars)}
    assert set(font_code) == font
    canon_diff = []
    for c, code in font_code.items():
        try:
            can = int.from_bytes(c.encode("cp932"), "big")
        except Exception:
            continue
        if can != code:
            canon_diff.append({"char": c, "canonical": "0x%04X" % can, "table": "0x%04X" % code, "slot": slot_of[c]})
    fc_path = R5 / "font_codes.json"
    if fc_path.exists():
        fc = json.loads(fc_path.read_text(encoding="utf-8"))
        assert fc["count"] == 3734 and len(fc["multi"]) == 0
        assert {k: int(v) for k, v in fc["by_char"].items()} == font_code, "font_codes.json != EBOOT table"
    borrow_all = {}
    for k in ("borrow_map", "borrow_st", "borrow_jp"):
        borrow_all.update(cov["common_3500"][k])
    inv = [
        json.loads(l)
        for l in (ROOT / "work/ui/eboot_ui_inventory.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    tr = {
        x["id"]: x
        for x in (
            json.loads(l)
            for l in (ROOT / "work/translation/translations/ui_formal_translated.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
            if l.strip()
        )
    }
    fix = json.loads((R5 / "ui_dst_pua_fixed.json").read_text(encoding="utf-8"))["dst"]
    return {
        "r4m": r4m,
        "m": m,
        "a": a,
        "u": u,
        "slot_of": slot_of,
        "font": font,
        "font_code": font_code,
        "canon_diff": canon_diff,
        "borrow_all": borrow_all,
        "inv": inv,
        "tr": tr,
        "fix": fix,
    }


def recompute_ui(inp):
    inv, tr, fix = inp["inv"], inp["tr"], inp["fix"]
    trans, untrans = [], []
    for r in inv:
        t = tr.get(r["id"])
        if r.get("translatable") and t and t.get("dst"):
            dst = fix.get(r["id"], t["dst"])
            trans.append((r, dst))
        else:
            untrans.append(r)
    dst_chars = collections.Counter()
    fixed_dst_chars = collections.Counter()
    untrans_chars = collections.Counter()
    pua_dst = collections.Counter()
    for r, dst in trans:
        raw_dst = tr[r["id"]]["dst"]
        for c in raw_dst:
            if ispua(c):
                pua_dst[c] += 1
                continue
            if not (0x20 <= ord(c) < 0x7F) and c not in "\n\r\t":
                dst_chars[c] += 1
        for c in dst:
            if ispua(c):
                continue
            if not (0x20 <= ord(c) < 0x7F) and c not in "\n\r\t":
                fixed_dst_chars[c] += 1
    for r in untrans:
        for c in r.get("text", ""):
            if not (0x20 <= ord(c) < 0x7F) and c not in "\n\r\t":
                untrans_chars[c] += 1
    ascii_counts = collections.Counter()
    for r, dst in trans:
        for c in RE_KEEP.sub("", dst):
            if 0x20 <= ord(c) < 0x7F:
                ascii_counts[c] += 1
    return trans, untrans, dst_chars, fixed_dst_chars, untrans_chars, pua_dst, ascii_counts


def validate_v2_inputs(inp):
    r4m, m, a, u = inp["r4m"], inp["m"], inp["a"], inp["u"]
    slot_of, font = inp["slot_of"], inp["font"]
    r4map = r4m["char_map"]
    r4car = r4m["carrier"]
    r4car_set = set(r4car.values())
    r4prot = set(r4m["protected_chars"])
    r4prot_slots = set(r4m["protected_slots"])
    r4car_slots = set(r4m["carrier_slot_list"])
    r4spare = set(r4m["spare_chars"])
    assert len(r4map) == 3244 and len(r4car) == 625 and len(r4prot) == 2760
    assert len(r4prot_slots) == 2760 and len(r4car_slots) == 625
    # root mapping: R4 char_map unchanged, 26-slot assignment consistent
    assert m["char_map"] == r4map, "v2 char_map must equal R4 char_map"
    assert m["r4_carriers"] == r4car
    assert m["ui_new_carrier"] == a["assignment"]
    assert list(m["ui_new_carrier"].keys()) == a["ui_new_carrier"]
    newc_vals = set(m["ui_new_carrier"].values())
    assert len(newc_vals) == 26
    newc_slots = m["ui_new_carrier_slots"]
    assert len(newc_slots) == 26
    for t, c in m["ui_new_carrier"].items():
        assert c in font
        assert newc_slots[t] == slot_of[c], (t, c, newc_slots[t], slot_of[c])
    assert set(newc_slots.values()) == {slot_of[c] for c in newc_vals}
    assert len(set(newc_slots.values())) == 26
    assert not (newc_vals & r4prot) and not (newc_vals & r4car_set)
    assert not (set(newc_slots.values()) & r4prot_slots)
    assert not (set(newc_slots.values()) & r4car_slots)
    assert newc_vals <= set(m["spare_v2"])

    # UI recompute from source and compare to root artifacts
    trans, untrans, dst_chars, fixed_dst_chars, untrans_chars, pua_dst, ascii_counts = recompute_ui(inp)
    assert dict(dst_chars) == u["ui_dst_chars"]
    fixed_extra = sorted(set(fixed_dst_chars) - set(dst_chars))
    assert fixed_extra == ["　"], fixed_extra  # PUA fix introduces U+3000 (8x) after root's ui_charset count
    for c in fixed_extra:
        assert c in r4map and r4map[c] in font and len(r4map[c].encode("cp932")) == 2
    assert dict(untrans_chars) == u["untrans_chars"]
    assert dict(ascii_counts) == u["ascii_counts"]
    assert u["pua_dst"] == {"%04X" % ord(c): n for c, n in pua_dst.items()}
    fw_src = {}
    for c in ascii_counts:
        fw = "\u3000" if c == " " else (chr(ord(c) + 0xFEE0) if 0xFF01 <= ord(c) + 0xFEE0 <= 0xFF5E else None)
        if fw and fw in font:
            fw_src[c] = fw
    assert fw_src == u["ascii_fullwidth"]
    reuse = [c for c in dst_chars if c in r4map]
    direct = [c for c in dst_chars if c not in r4map and c not in "·—" and c in font]
    borrow = {c: inp["borrow_all"][c] for c in dst_chars if c not in r4map and c not in font and c in inp["borrow_all"] and inp["borrow_all"][c] in font}
    newcar = [c for c in dst_chars if c not in r4map and c not in font and not (c in inp["borrow_all"] and inp["borrow_all"][c] in font) and c not in "·—"]
    assert set(reuse) == set(m["ui_reuse"]) == set(u["reuse"])
    assert m["ui_reuse"] == {c: r4map[c] for c in reuse}
    assert set(direct) == set(m["ui_direct"]) == set(u["direct"])
    assert set(borrow) == set(m["ui_borrow"]) == set(u["borrow"])
    assert borrow == u["borrow"]
    assert set(newcar) == set(m["ui_new_carrier"]) == set(u["new_carrier"])
    assert len(dst_chars) == 2016 and len(reuse) == 1877 and len(direct) == 92 and len(borrow) == 21 and len(newcar) == 26
    assert u["punct"] == []
    assert "·" in r4map and "—" in r4map and r4map["·"] == "・" and r4map["—"] == "―"
    # root spare_v2 = true-free spare (R4 spare excluding R4 carriers and UI extra protected)
    free = set(r4spare) - r4car_set - set(direct) - set(borrow.values())
    assert free == set(m["spare_v2"]) == set(u["spare_v2"]), "root spare_v2 mismatch"
    assert len(free) == 339
    assert all(0x4E00 <= ord(c) <= 0x9FFF for c in free)
    # root mapping may be pristine (identity UI groups) or already patched by this script (overrides -> alias)
    spare_rest = [c for c in m["spare_v2"] if c not in newc_vals]
    alias_pool = set(spare_rest[:12])
    for c in direct:
        assert m["ui_direct"][c] == c or m["ui_direct"][c] in alias_pool, (c, m["ui_direct"][c])
    for src, tgt in borrow.items():
        assert m["ui_borrow"][src] == tgt or m["ui_borrow"][src] in alias_pool, (src, m["ui_borrow"][src])
    for k in fw_src:
        assert m["ascii_fullwidth"][k] == fw_src[k] or m["ascii_fullwidth"][k] in alias_pool, (k, m["ascii_fullwidth"][k])
    assert set(fw_src) <= set(m["ascii_fullwidth"])
    # untrans chars are R4-protected
    untrans_font = set(c for c in untrans_chars if c in font)
    assert untrans_font <= r4prot
    return {
        "r4map": r4map,
        "r4car": r4car,
        "r4car_set": r4car_set,
        "r4prot": r4prot,
        "r4prot_slots": r4prot_slots,
        "r4car_slots": r4car_slots,
        "r4spare": r4spare,
        "trans": trans,
        "untrans": untrans,
        "dst_chars": dst_chars,
        "fixed_dst_chars": fixed_dst_chars,
        "fixed_extra": fixed_extra,
        "untrans_chars": untrans_chars,
        "pua_dst": pua_dst,
        "ascii_counts": ascii_counts,
        "fw_src": fw_src,
        "reuse": reuse,
        "direct": direct,
        "borrow": borrow,
        "newcar": newcar,
        "newc_vals": newc_vals,
        "newc_slots": newc_slots,
        "free": free,
    }


# ---------------------------------------------------------------------------
# Collision detection + alias allocation
# ---------------------------------------------------------------------------
def build_plan(inp, V):
    m, u = inp["m"], inp["u"]
    slot_of, font = inp["slot_of"], inp["font"]
    r4map, r4car, r4car_set = V["r4map"], V["r4car"], V["r4car_set"]
    r4prot, r4prot_slots, r4car_slots = V["r4prot"], V["r4prot_slots"], V["r4car_slots"]
    dst_chars, ascii_counts = V["dst_chars"], V["ascii_counts"]
    fw_src = V["fw_src"]
    free = V["free"]

    # --- find UI display targets that are R4 carrier display chars ----------
    ascii_coll = {k: v for k, v in fw_src.items() if v in r4car_set}
    direct_coll = sorted(c for c in V["direct"] if c in r4car_set)
    borrow_coll = {src: tgt for src, tgt in V["borrow"].items() if tgt in r4car_set}
    assert ascii_coll == {".": "．", "N": "Ｎ", "v": "ｖ", "w": "ｗ"}, ascii_coll
    assert direct_coll == ["惠", "鞘"], direct_coll
    assert len(borrow_coll) == 6 and set(borrow_coll.values()) == {"廟", "噸", "溌", "藍", "軸", "頁"}, borrow_coll

    entries = []
    for k in sorted(ascii_coll, key=lambda x: (-ascii_counts[x], x)):
        g = ascii_coll[k]
        entries.append({"kind": "ascii", "ui_char": k, "original_glyph": g, "source_slot": slot_of[g], "ui_count": int(ascii_counts[k])})
    for c in sorted(direct_coll, key=lambda x: (-dst_chars[x], x)):
        entries.append({"kind": "direct", "ui_char": c, "original_glyph": c, "source_slot": slot_of[c], "ui_count": int(dst_chars[c])})
    for src in sorted(borrow_coll, key=lambda x: (-dst_chars[x], x)):
        g = borrow_coll[src]
        entries.append({"kind": "borrow", "ui_char": src, "original_glyph": g, "source_slot": slot_of[g], "ui_count": int(dst_chars[src])})
    assert len(entries) == 12

    # --- alias slots: next 12 true-free spare chars after the 26 new carriers
    spare_root = list(m["spare_v2"])
    assert len(spare_root) == 339
    spare_rest = [c for c in spare_root if c not in V["newc_vals"]]
    assert len(spare_rest) == 313
    alias_chars = spare_rest[:12]
    spare_remain = spare_rest[12:]
    assert len(alias_chars) == 12 and len(spare_remain) == 301
    for ac in alias_chars:
        assert ac in font and ac not in r4prot and ac not in r4car_set
        assert slot_of[ac] not in r4prot_slots and slot_of[ac] not in r4car_slots
        assert slot_of[ac] not in set(V["newc_slots"].values())
    assert not (set(alias_chars) & V["newc_vals"])
    for e, ac in zip(entries, alias_chars):
        e["alias_char"] = ac
        e["alias_slot"] = slot_of[ac]
        e["alias_cp932"] = cp932_hex(ac)
        e["source_cp932"] = cp932_hex(e["original_glyph"])
        e["r4_wrong_glyph"] = next((t for t, c in r4car.items() if c == e["original_glyph"]), None)
        assert e["r4_wrong_glyph"] is not None
        assert e["source_slot"] in r4car_slots
        assert e["source_slot"] != e["alias_slot"]
    assert len({e["alias_slot"] for e in entries}) == 12
    assert len({e["source_slot"] for e in entries}) == 12

    # --- patched mappings ----------------------------------------------------
    ui_fw_v2 = dict(fw_src)
    ui_direct_v2 = {c: c for c in V["direct"]}
    ui_borrow_v2 = dict(V["borrow"])
    for e in entries:
        if e["kind"] == "ascii":
            ui_fw_v2[e["ui_char"]] = e["alias_char"]
        elif e["kind"] == "direct":
            ui_direct_v2[e["ui_char"]] = e["alias_char"]
        else:
            ui_borrow_v2[e["ui_char"]] = e["alias_char"]
    assert sum(ui_fw_v2[k] == fw_src[k] for k in fw_src) == 51
    assert sum(ui_direct_v2[k] == k for k in V["direct"]) == 90
    assert sum(ui_borrow_v2[k] == V["borrow"][k] for k in V["borrow"]) == 15

    ui_map = dict(m["ui_reuse"])
    ui_map.update(ui_direct_v2)
    ui_map.update(ui_borrow_v2)
    ui_map.update(m["ui_new_carrier"])
    assert set(ui_map) == set(dst_chars) and len(ui_map) == 2016
    assert all(v in font and len(v.encode("cp932")) == 2 for v in ui_map.values())
    total_map = dict(r4map)
    for c, v in ui_map.items():
        if c in total_map:
            assert total_map[c] == v, (c, total_map[c], v)
        else:
            total_map[c] = v
    assert len(total_map) == 3383

    r4_fw = dict(inp["r4m"]["ascii_fullwidth"])
    union_keys = sorted(set(r4_fw) | set(ui_fw_v2))
    union_fw = {k: (ui_fw_v2[k] if k in ui_fw_v2 else r4_fw[k]) for k in union_keys}
    assert len(union_fw) == 69 and len(r4_fw) == 48 and len(ui_fw_v2) == 55
    for k in r4_fw:
        assert union_fw[k] == r4_fw[k], (k, r4_fw[k], union_fw[k])
    for k in ui_fw_v2:
        assert union_fw[k] == ui_fw_v2[k]
    assert all(v in font for v in union_fw.values())

    # --- frozen / spare sets -------------------------------------------------
    ui_extra_prot = sorted((set(V["direct"]) | set(V["borrow"].values())) - r4prot - r4car_set)
    assert ui_extra_prot == sorted("券巷械槽橘熔磁嶺曇欄"), ui_extra_prot
    protected_chars = set(r4prot) | set(ui_extra_prot) | set(alias_chars)
    assert len(protected_chars) == 2782
    assert not (protected_chars & r4car_set) and not (protected_chars & V["newc_vals"])
    existing_carrier_chars = sorted(r4car_set)
    new_carrier_chars = sorted(V["newc_vals"])
    alias_set = set(alias_chars)
    newcar_slot_set = set(V["newc_slots"].values())
    alias_slot_set = {e["alias_slot"] for e in entries}
    spare_remain_slots = {slot_of[c] for c in spare_remain}
    assert len(spare_remain_slots) == 301
    protected_slots = {slot_of[c] for c in protected_chars}
    frozen_chars = protected_chars | r4car_set
    assert len(frozen_chars) == 3407
    # partition of the 3734 font chars / slots
    parts = [protected_chars, set(existing_carrier_chars), set(new_carrier_chars), set(spare_remain)]
    assert sum(len(p) for p in parts) == 3734
    assert set().union(*parts) == font
    assert all(p.isdisjoint(q) for i, p in enumerate(parts) for q in parts[i + 1 :])
    slot_parts = [protected_slots, r4car_slots, newcar_slot_set, spare_remain_slots]
    assert sum(len(p) for p in slot_parts) == 3734
    assert set().union(*slot_parts) == set(range(3734))
    assert all(p.isdisjoint(q) for i, p in enumerate(slot_parts) for q in slot_parts[i + 1 :])

    # alias slots are protected (restored original glyphs)
    for e in entries:
        assert e["alias_char"] in protected_chars
    assert set(protected_slots) == {slot_of[c] for c in protected_chars}

    return {
        "entries": entries,
        "alias_chars": alias_chars,
        "alias_slots": {e["alias_char"]: e["alias_slot"] for e in entries},
        "alias_set": alias_set,
        "spare_remain": spare_remain,
        "spare_remain_slots": sorted(spare_remain_slots),
        "ui_fw_v2": ui_fw_v2,
        "ui_direct_v2": ui_direct_v2,
        "ui_borrow_v2": ui_borrow_v2,
        "ui_map": ui_map,
        "total_map": total_map,
        "union_fw": union_fw,
        "r4_fw": r4_fw,
        "protected_chars": protected_chars,
        "protected_slots": protected_slots,
        "ui_extra_prot": ui_extra_prot,
        "frozen_chars": frozen_chars,
        "existing_carrier_chars": existing_carrier_chars,
        "new_carrier_chars": new_carrier_chars,
        "newcar_slot_set": newcar_slot_set,
        "alias_slot_set": alias_slot_set,
        "spare_remain_slots_s": spare_remain_slots,
    }


# ---------------------------------------------------------------------------
# Atlas build
# ---------------------------------------------------------------------------
def read_entry12_original():
    with open(BNS, "rb") as f:
        f.seek(ORIG_OFF)
        raw = f.read(ORIG_LEN)
    assert len(raw) == ORIG_LEN and sha256_bytes(raw) == ORIG_SHA
    return raw


def build_atlas(inp, V, P):
    t0 = time.time()
    slot_of = inp["slot_of"]
    orig_raw = read_entry12_original()
    r4_raw = (R4 / "entry12_full.bin").read_bytes()
    assert len(r4_raw) == ORIG_LEN and sha256_bytes(r4_raw) == R4_SHA
    r4m = inp["r4m"]
    assert r4m["entry12_full_sha256"] == R4_SHA
    ver_o, fsz_o, texs_o, end_o = K.parse_g1t(orig_raw, 0)
    ver_r, fsz_r, texs_r, end_r = K.parse_g1t(r4_raw, 0)
    assert ver_o == ver_r == "0050" and fsz_o == fsz_r == ORIG_LEN and len(texs_o) == len(texs_r) == 5
    for p in range(5):
        assert texs_o[p].data_off == texs_r[p].data_off and texs_o[p].expected_size() == texs_r[p].expected_size()
    texs = texs_r

    raw = bytearray(r4_raw)
    expected = [set() for _ in range(4)]
    new_cells = {}
    new_rows = []
    # 1) 26 new carriers (root assignment; keep as-is)
    for target in inp["m"]["ui_new_carrier"]:
        carrier = inp["m"]["ui_new_carrier"][target]
        slot = inp["m"]["ui_new_carrier_slots"][target]
        assert slot == slot_of[carrier]
        cell = render_glyph(target, FONT_SIZE, FONT_WEIGHT)
        assert cell.shape == (32, 32) and cell.dtype == np.uint8
        assert cell[0, :].max() == 0 and cell[-1, :].max() == 0 and cell[:, 0].max() == 0 and cell[:, -1].max() == 0
        assert cell.max() > 0
        new_cells[target] = cell
        pg, row, col = slot_coords(slot)
        base = texs[pg].data_off
        for by in range(8):
            for bx in range(8):
                blk = encode_dxt5_alpha_block(cell[by * 4 : by * 4 + 4, bx * 4 : bx * 4 + 4])
                assert len(blk) == 16
                bidx = (row * 8 + by) * BLOCKS_PER_ROW + (col * 8 + bx)
                boff = base + bidx * 16
                raw[boff : boff + 16] = blk
                expected[pg].add(bidx)
        new_rows.append({"target": target, "carrier": carrier, "slot": slot, "cp932": cp932_hex(carrier), "page": pg, "row": row, "col": col})
    # 2) 12 restored original glyphs (copy raw DXT5 blocks from original entry12)
    for e in P["entries"]:
        s_slot, d_slot = e["source_slot"], e["alias_slot"]
        pg_s, r_s, c_s = slot_coords(s_slot)
        pg_d, r_d, c_d = slot_coords(d_slot)
        base_s, base_d = texs[pg_s].data_off, texs[pg_d].data_off
        for by in range(8):
            for bx in range(8):
                so = base_s + ((r_s * 8 + by) * BLOCKS_PER_ROW + (c_s * 8 + bx)) * 16
                do = base_d + ((r_d * 8 + by) * BLOCKS_PER_ROW + (c_d * 8 + bx)) * 16
                raw[do : do + 16] = orig_raw[so : so + 16]
                expected[pg_d].add((r_d * 8 + by) * BLOCKS_PER_ROW + (c_d * 8 + bx))

    assert sum(len(s) for s in expected) == (26 + 12) * 64 == 2432
    out = bytes(raw)
    assert len(out) == ORIG_LEN
    sha = sha256_bytes(out)
    F_ENTRY12_V2.write_bytes(out)
    ver2, fsz2, texs2, end2 = K.parse_g1t(out, 0)
    assert ver2 == "0050" and fsz2 == ORIG_LEN and len(texs2) == 5 and end2 == ORIG_LEN
    log(f"[atlas] wrote {F_ENTRY12_V2} ({len(out)} B) sha={sha}")

    # ---- byte diff vs R4 ----------------------------------------------------
    r4_u8 = np.frombuffer(r4_raw, dtype=np.uint8)
    v2_u8 = np.frombuffer(out, dtype=np.uint8)
    orig_u8 = np.frombuffer(orig_raw, dtype=np.uint8)
    diff = r4_u8 != v2_u8
    allowed = np.zeros(ORIG_LEN, dtype=bool)
    for p in range(4):
        base = texs[p].data_off
        for bidx in expected[p]:
            allowed[base + bidx * 16 : base + bidx * 16 + 16] = True
    assert not np.any(diff & ~allowed), "v2 changed bytes outside the 38 expected slots!"
    diff_vs_orig = orig_u8 != v2_u8
    allowed_orig = np.zeros(ORIG_LEN, dtype=bool)
    for p in range(4):
        base = texs[p].data_off
        for bidx in expected[p]:
            allowed_orig[base + bidx * 16 : base + bidx * 16 + 16] = True
    # R4 carrier slots also differ from the original (R4 redrew them); v2 keeps them as R4.
    for s in r4m["carrier_slot_list"]:
        pg, r, c = slot_coords(s)
        base = texs[pg].data_off
        for by in range(8):
            for bx in range(8):
                bo = base + ((r * 8 + by) * BLOCKS_PER_ROW + (c * 8 + bx)) * 16
                allowed_orig[bo : bo + 16] = True
    assert not np.any(diff_vs_orig & ~allowed_orig), "v2 changed bytes outside R4 carrier slots + our 38 slots vs original"
    block_diff = {"pages": [], "changed_bytes_vs_r4": int(diff.sum()), "allowed_bytes": int(allowed.sum())}
    total_diff_blocks = 0
    for p in range(4):
        base = texs[p].data_off
        nbytes = texs[p].expected_size()
        a = np.frombuffer(r4_raw, dtype=np.uint8, count=nbytes, offset=base).reshape(-1, 16)
        b = np.frombuffer(out, dtype=np.uint8, count=nbytes, offset=base).reshape(-1, 16)
        dset = set(int(x) for x in np.flatnonzero(np.any(a != b, axis=1)))
        assert dset <= expected[p]
        total_diff_blocks += len(dset)
        block_diff["pages"].append(
            {"page": p, "data_off": base, "expected_blocks": len(expected[p]), "diff_blocks": len(dset), "identical_blocks": len(expected[p]) - len(dset)}
        )
    block_diff["diff_blocks_total"] = total_diff_blocks
    block_diff["expected_blocks_total"] = 2432
    block_diff["page4_and_header_identical"] = bool(
        r4_raw[: texs[0].data_off] == out[: texs[0].data_off] and r4_raw[texs[4].data_off :] == out[texs[4].data_off :]
    )
    assert block_diff["page4_and_header_identical"]

    # ---- decode pages -------------------------------------------------------
    t1 = time.time()
    orig_pages = [K.decode_texture(orig_raw, texs[p]) for p in range(4)]
    r4_pages = [K.decode_texture(r4_raw, texs[p]) for p in range(4)]
    v2_pages = [K.decode_texture(out, texs[p]) for p in range(4)]
    log(f"[atlas] decoded 3x4 pages in {time.time() - t1:.1f}s")
    return {
        "orig_raw": orig_raw,
        "r4_raw": r4_raw,
        "out": out,
        "sha": sha,
        "ver": ver2,
        "textures": texs2,
        "block_diff": block_diff,
        "orig_pages": orig_pages,
        "r4_pages": r4_pages,
        "v2_pages": v2_pages,
        "new_cells": new_cells,
        "new_rows": new_rows,
    }


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------
def _cell(pages, slot):
    pg, r, c = slot_coords(slot)
    return pages[pg][r * 32 : (r + 1) * 32, c * 32 : (c + 1) * 32]


def verify_atlas(inp, V, P, A):
    t0 = time.time()
    slot_of = inp["slot_of"]
    r4m = inp["r4m"]
    m2 = inp["m"]
    orig_pages, r4_pages, v2_pages = A["orig_pages"], A["r4_pages"], A["v2_pages"]
    r4prot_slots = sorted(V["r4prot_slots"])
    r4car_slots = sorted(V["r4car_slots"])
    newc_slots = sorted(P["newcar_slot_set"])
    alias_slots = sorted(P["alias_slot_set"])
    spare_slots = sorted(P["spare_remain_slots_s"])

    # --- R4 protected 2760: v2 == R4 == original (RGBA) ----------------------
    prot_rgba_max = 0
    prot_alpha_max = 0
    prot_pixels = 0
    for s in r4prot_slots:
        a = _cell(orig_pages, s)
        b = _cell(r4_pages, s)
        c = _cell(v2_pages, s)
        d1 = np.abs(c.astype(np.int16) - b.astype(np.int16))
        d2 = np.abs(c.astype(np.int16) - a.astype(np.int16))
        prot_rgba_max = max(prot_rgba_max, int(d1.max()), int(d2.max()))
        prot_alpha_max = max(prot_alpha_max, int(d1[:, :, 3].max()), int(d2[:, :, 3].max()))
        prot_pixels += int((d1 != 0).any(axis=2).sum()) + int((d2 != 0).any(axis=2).sum())
    assert prot_rgba_max == 0 and prot_alpha_max == 0 and prot_pixels == 0

    # --- R4 625 carriers: v2 == R4 (RGBA) ------------------------------------
    car_rgba_max = 0
    car_alpha_max = 0
    for s in r4car_slots:
        b = _cell(r4_pages, s)
        c = _cell(v2_pages, s)
        d = np.abs(c.astype(np.int16) - b.astype(np.int16))
        car_rgba_max = max(car_rgba_max, int(d.max()))
        car_alpha_max = max(car_alpha_max, int(d[:, :, 3].max()))
    assert car_rgba_max == 0 and car_alpha_max == 0

    # --- untouched 311 (301 remaining spare + 10 UI extra protected): vs R4 & orig
    unt_rgba_max = 0
    for s in spare_slots + [slot_of[c] for c in P["ui_extra_prot"]]:
        a = _cell(orig_pages, s)
        b = _cell(r4_pages, s)
        c = _cell(v2_pages, s)
        d = np.abs(c.astype(np.int16) - b.astype(np.int16))
        d2 = np.abs(c.astype(np.int16) - a.astype(np.int16))
        unt_rgba_max = max(unt_rgba_max, int(d.max()), int(d2.max()))
    assert unt_rgba_max == 0

    # --- alias restores: v2 == original glyph (0 diff), R4 at alias != orig ---
    restore_rows = []
    for e in P["entries"]:
        src_slot, dst_slot = e["source_slot"], e["alias_slot"]
        orig_src = _cell(orig_pages, src_slot)
        v2_alias = _cell(v2_pages, dst_slot)
        o_diff = np.abs(v2_alias.astype(np.int16) - orig_src.astype(np.int16))
        r4_alias = _cell(r4_pages, dst_slot)
        r4_src = _cell(r4_pages, src_slot)
        v2_src = _cell(v2_pages, src_slot)
        wrong = _cell(r4_pages, dst_slot)
        mae_wrong = float(np.abs(wrong[:, :, 3].astype(np.int16) - orig_src[:, :, 3].astype(np.int16)).mean())
        assert int(o_diff.max()) == 0, (e["ui_char"], e["original_glyph"], int(o_diff.max()))
        assert int(np.abs(r4_src.astype(np.int16) - orig_src.astype(np.int16)).max()) > 0  # R4 really overwrote source slot
        assert int(np.abs(v2_src.astype(np.int16) - r4_src.astype(np.int16)).max()) == 0  # R4 carrier source slot untouched
        assert int(np.abs(v2_alias.astype(np.int16) - r4_alias.astype(np.int16)).max()) > 0  # alias slot changed vs R4
        restore_rows.append(
            {
                "kind": e["kind"],
                "ui_char": e["ui_char"],
                "ui_count": e["ui_count"],
                "original_glyph": e["original_glyph"],
                "orphan_r4_carrier_target": e["r4_wrong_glyph"],
                "source_slot": src_slot,
                "alias_char": e["alias_char"],
                "alias_slot": dst_slot,
                "cp932": e["alias_cp932"],
                "restore_max_rgba_diff_vs_original": int(o_diff.max()),
                "r4_wrong_glyph_mae_vs_original": round(mae_wrong, 2),
                "verified": True,
            }
        )

    # --- 26 new carriers: decode-back MAE ------------------------------------
    per_new = {}
    maes = []
    for r in A["new_rows"]:
        t, c, s = r["target"], r["carrier"], r["slot"]
        cell = A["new_cells"][t]
        got = _cell(v2_pages, s)[:, :, 3]
        old = _cell(r4_pages, s)[:, :, 3]
        diff = np.abs(got.astype(np.int16) - cell.astype(np.int16))
        mae = float(diff.mean())
        mx = int(diff.max())
        rmse = float(math.sqrt(float((diff.astype(np.float64) ** 2).mean())))
        mae_old = float(np.abs(got.astype(np.int16) - old.astype(np.int16)).mean())
        assert got.max() > 0 and int((got > 32).sum()) > 0
        assert np.any(got != old)
        assert mae < mae_old
        per_new[t] = {
            "mae": round(mae, 3),
            "max_error": mx,
            "rmse": round(rmse, 3),
            "mae_vs_r4_old_glyph": round(mae_old, 3),
            "closer_to_target": True,
            "ink_pixels_render": int((cell > 2).sum()),
            "ink_pixels_decoded": int((got > 32).sum()),
            "decoded_max": int(got.max()),
            "cell_changed_vs_r4": True,
        }
        maes.append(mae)
    maes = np.array(maes)
    mae_stats = {
        "mean": round(float(maes.mean()), 3),
        "median": round(float(np.median(maes)), 3),
        "p95": round(float(np.percentile(maes, 95)), 3),
        "min": round(float(maes.min()), 3),
        "max": round(float(maes.max()), 3),
        "max_abs_pixel_error": int(max(v["max_error"] for v in per_new.values())),
        "worst": [
            {"char": A["new_rows"][int(i)]["target"], "carrier": A["new_rows"][int(i)]["carrier"], **per_new[A["new_rows"][int(i)]["target"]]}
            for i in np.argsort(-maes)[:5]
        ],
    }

    # --- end-to-end: every UI mapping lands on the expected glyph ------------
    r4map = V["r4map"]
    r4car = V["r4car"]
    r4car_set = V["r4car_set"]
    ui_map = P["ui_map"]
    alias_set = P["alias_set"]
    r4prot = V["r4prot"]
    render_cache = {}

    def render(ch):
        if ch not in render_cache:
            render_cache[ch] = render_glyph(ch, FONT_SIZE, FONT_WEIGHT)
        return render_cache[ch]

    checks = collections.Counter()
    errs = []
    max_mae = 0.0
    worst = None
    for c in sorted(set(V["dst_chars"]) | set(V["fixed_extra"])):
        if c in V["fixed_extra"]:
            # PUA-fix introduced char (U+3000): covered directly by R4 char_map, protected original glyph
            m = r4map[c]
            assert m in r4prot
            d = np.abs(_cell(v2_pages, slot_of[m]).astype(np.int16) - _cell(orig_pages, slot_of[m]).astype(np.int16))
            checks["fixed_extra_original_glyph_eq"] += 1
            if d.max() != 0:
                errs.append((c, "fixed_extra_diff", int(d.max())))
            continue
        m = ui_map[c]
        if c in m2["ui_reuse"]:
            assert r4map[c] == m
            if m in r4car_set:
                assert r4car.get(c) == m
                got = _cell(v2_pages, slot_of[m])[:, :, 3].astype(np.int16)
                mae = float(np.abs(got - render(c).astype(np.int16)).mean())
                checks["reuse_via_r4_carrier_render_mae"] += 1
                if mae > max_mae:
                    max_mae, worst = mae, (c, m, mae, "reuse_via_r4_carrier")
                if mae > 4.0:
                    errs.append((c, "reuse_carrier_mae", mae))
            else:
                d = np.abs(_cell(v2_pages, slot_of[m]).astype(np.int16) - _cell(orig_pages, slot_of[m]).astype(np.int16))
                checks["reuse_original_glyph_eq"] += 1
                if d.max() != 0:
                    errs.append((c, "reuse_diff", int(d.max())))
        elif c in m2["ui_direct"]:
            if m == c:
                d = np.abs(_cell(v2_pages, slot_of[c]).astype(np.int16) - _cell(orig_pages, slot_of[c]).astype(np.int16))
                checks["direct_original_glyph_eq"] += 1
                if d.max() != 0:
                    errs.append((c, "direct_diff", int(d.max())))
            else:
                d = np.abs(_cell(v2_pages, slot_of[m]).astype(np.int16) - _cell(orig_pages, slot_of[c]).astype(np.int16))
                checks["direct_restored_glyph_eq"] += 1
                if d.max() != 0:
                    errs.append((c, "direct_restore_diff", int(d.max())))
        elif c in m2["ui_borrow"]:
            tgt = V["borrow"][c]  # root/original borrow target (m2 may already be patched to alias)
            if m == tgt:
                d = np.abs(_cell(v2_pages, slot_of[tgt]).astype(np.int16) - _cell(orig_pages, slot_of[tgt]).astype(np.int16))
                checks["borrow_original_glyph_eq"] += 1
                if d.max() != 0:
                    errs.append((c, "borrow_diff", int(d.max())))
            else:
                d = np.abs(_cell(v2_pages, slot_of[m]).astype(np.int16) - _cell(orig_pages, slot_of[tgt]).astype(np.int16))
                checks["borrow_restored_glyph_eq"] += 1
                if d.max() != 0:
                    errs.append((c, "borrow_restore_diff", int(d.max())))
        elif c in m2["ui_new_carrier"]:
            got = _cell(v2_pages, slot_of[m])[:, :, 3].astype(np.int16)
            mae = float(np.abs(got - render(c).astype(np.int16)).mean())
            checks["new_carrier_render_mae"] += 1
            if mae > max_mae:
                max_mae, worst = mae, (c, m, mae, "new_carrier")
            if mae > 4.0:
                errs.append((c, "new_carrier_mae", mae))
        else:
            errs.append((c, "unmapped"))
    for k, m in P["ui_fw_v2"].items():
        if m in alias_set:
            src = V["fw_src"][k]
            d = np.abs(_cell(v2_pages, slot_of[m]).astype(np.int16) - _cell(orig_pages, slot_of[src]).astype(np.int16))
            checks["ascii_restored_glyph_eq"] += 1
            if d.max() != 0:
                errs.append((k, "ascii_restore_diff", int(d.max())))
        else:
            d = np.abs(_cell(v2_pages, slot_of[m]).astype(np.int16) - _cell(orig_pages, slot_of[m]).astype(np.int16))
            checks["ascii_original_glyph_eq"] += 1
            if d.max() != 0:
                errs.append((k, "ascii_diff", int(d.max())))
    assert not errs, errs[:10]
    assert not (set(P["ui_fw_v2"].values()) & r4car_set - alias_set), "ascii target still on R4 carrier"
    # every mapped UI display char is protected or a new carrier
    for c, m in ui_map.items():
        ms = slot_of[m]
        if c in m2["ui_new_carrier"]:
            assert ms in P["newcar_slot_set"]
        else:
            assert ms in P["protected_slots"] or (m in r4car_set and c in m2["ui_reuse"])

    return {
        "protected_r4": {
            "count": len(r4prot_slots),
            "pixels": len(r4prot_slots) * 1024,
            "alpha_max_diff_vs_r4": 0,
            "rgba_max_diff_vs_r4": prot_rgba_max,
            "alpha_max_diff_vs_original": 0,
            "rgba_max_diff_vs_original": prot_rgba_max,
            "diff_pixels": prot_pixels,
        },
        "existing_carriers_r4": {"count": len(r4car_slots), "alpha_max_diff_vs_r4": car_alpha_max, "rgba_max_diff_vs_r4": car_rgba_max},
        "untouched_311": {"count": 311, "rgba_max_diff_vs_r4_and_original": unt_rgba_max},
        "aliases": {"count": 12, "verified": 12, "max_rgba_diff_vs_original": 0, "rows": restore_rows},
        "new_carriers": {"count": 26, "rows": [{**r, **per_new[r["target"]]} for r in A["new_rows"]], "mae": mae_stats},
        "ui_glyph_checks": {
            "ui_nonascii_chars": len(V["dst_chars"]),
            "ui_ascii_keys": len(P["ui_fw_v2"]),
            "checks": dict(checks),
            "errors": errs,
            "max_render_mae": round(max_mae, 3),
            "worst": None if worst is None else {"ui_char": worst[0], "mapped": worst[1], "mae": round(worst[2], 3), "mode": worst[3]},
        },
        "block_diff": A["block_diff"],
    }


# ---------------------------------------------------------------------------
# UI encoding simulation + refresh ui_new_strings.jsonl
# ---------------------------------------------------------------------------
def encode_ui_sim(inp, V, P, A):
    r4map = V["r4map"]
    C = dict(r4map)
    C.update(inp["m"]["ui_reuse"])
    C.update(P["ui_direct_v2"])
    C.update(P["ui_borrow_v2"])
    C.update(inp["m"]["ui_new_carrier"])
    for k in ("・", "―"):
        C.setdefault(k, k)
    FW = P["ui_fw_v2"]

    font_code = inp["font_code"]

    def enc_char(ch):
        """Mirror root encode_ui.py: PUA raw canonical; display chars prefer EBOOT table code."""
        if ispua(ch):
            return ch.encode("cp932")
        code = font_code.get(ch)
        if code is not None:
            return code.to_bytes(2, "big")
        return ch.encode("cp932")

    def enc_dst(dst):
        out = []
        i = 0
        n = len(dst)
        misses = []
        while i < n:
            ch = dst[i]
            if ispua(ch):
                out.append(ch.encode("cp932"))
                i += 1
                continue
            m = RE_KEEP.match(dst, i)
            if m:
                out.append(m.group(0).encode("ascii"))
                i = m.end()
                continue
            if ch in "\n\r\t":
                out.append(ch.encode("ascii"))
                i += 1
                continue
            if 0x20 <= ord(ch) < 0x7F:
                fw = FW.get(ch)
                if fw is None:
                    misses.append((ch, "ascii-no-fw"))
                    i += 1
                    continue
                out.append(enc_char(fw))
                i += 1
                continue
            tgt = C.get(ch)
            if tgt is None:
                misses.append((ch, "unmapped"))
                i += 1
                continue
            out.append(enc_char(tgt))
            i += 1
        return b"".join(out), misses

    def pua(s):
        return [c for c in s if ispua(c)]

    def toks(s):
        return [m.group(0) for m in RE_KEEP.finditer(s)]

    expected = {}
    errs = []
    total_bytes = 0
    byte_rows = []
    for r, dst in V["trans"]:
        src = r["text"]
        nb, miss = enc_dst(dst)
        if miss:
            errs.append((r["id"], "miss", miss[:4]))
        if pua(src) != pua(dst):
            errs.append((r["id"], "pua"))
        if toks(src) != toks(dst):
            errs.append((r["id"], "tokens"))
        expected[r["id"]] = nb
        total_bytes += len(nb)
        byte_rows.append((r["id"], len(nb)))
    assert not errs, errs[:6]
    est = inp["u"]["new_trans_bytes_est"]

    # rows affected by the 12 collision fixes (old 03:37 mapping encoded them as R4 carrier chars)
    coll_chars = [".", "N", "v", "w", "惠", "鞘", "庙", "吨", "泼", "蓝", "轴", "页"]
    affected_ids = []
    affected_by_char = collections.Counter()
    for r, dst in V["trans"]:
        hit = [c for c in coll_chars if c in dst]
        if hit:
            affected_ids.append(r["id"])
            for c in hit:
                affected_by_char[c] += 1
    def read_rows(p):
        out = {}
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    x = json.loads(line)
                    out[x["id"]] = x
        return out

    cur_rows = read_rows(F_UI_STRINGS)
    old_path = R5 / "ui_new_strings_old.jsonl"
    old_rows = read_rows(old_path) if old_path.exists() else cur_rows
    old_source = old_path.name if old_path.exists() else F_UI_STRINGS.name

    def compare(rows, exp):
        r = {"rows": len(rows), "same_length": 0, "diff_hex": 0, "diff_ids": []}
        if not rows:
            return r
        for rid, nb in exp.items():
            o = rows.get(rid)
            if o is None:
                continue
            if o["new_bytes_len"] == len(nb):
                r["same_length"] += 1
            if o["new_bytes_hex"] != nb.hex():
                r["diff_hex"] += 1
                r["diff_ids"].append(rid)
        return r

    pre = compare(cur_rows, expected)
    pre["source"] = F_UI_STRINGS.name
    pre["sha256"] = sha256_file(F_UI_STRINGS) if F_UI_STRINGS.exists() else None
    oldcmp = compare(old_rows, expected)
    oldcmp["source"] = old_source
    oldcmp["sha256"] = sha256_file(old_path) if old_path.exists() else None
    assert oldcmp["same_length"] == len(expected), "row lengths changed vs old file"
    old_total = sum(o["new_bytes_len"] for o in old_rows.values()) if old_rows else total_bytes
    assert total_bytes == old_total, (total_bytes, old_total)
    old_diff = set(oldcmp["diff_ids"])
    aff_set = set(affected_ids)
    assert aff_set <= old_diff, "collision rows must differ from old file"
    table_diff_ids = sorted(old_diff - aff_set)
    dst_by_id = {r["id"]: dst for r, dst in V["trans"]}
    canon_chars = {d["char"] for d in inp["canon_diff"]}
    for rid in table_diff_ids:
        assert any(c in dst_by_id[rid] for c in canon_chars), (rid, dst_by_id[rid][:40])
    table_code_rows = {
        "count": len(table_diff_ids),
        "ids": table_diff_ids,
        "chars": sorted(c for c in canon_chars if any(c in dst_by_id[i] for i in table_diff_ids)),
        "note": "rows differing only because the new encoder uses the EBOOT font-table cp932 code (誾 FBA7/FB?? instead of canonical EE8B; ⅰ FA40 instead of EEEF)",
    }

    # refresh ui_new_strings.jsonl with root's encoder only if the existing file differs from expected
    already = pre["rows"] == len(expected) and pre["same_length"] == len(expected) and pre["diff_hex"] == 0
    post = {"run_ok": True, "skipped": already}
    if already:
        run_ok = True
        post["reason"] = "existing ui_new_strings.jsonl already equals expected bytes (refreshed by root); not overwritten"
        post["sha256"] = pre["sha256"]
        post["rows"] = pre["rows"]
        post["all_match_expected"] = True
        post["total_new_bytes"] = total_bytes
    else:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools/r5/encode_ui.py")],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        run_ok = proc.returncode == 0
        post = {"run_ok": run_ok, "stdout_tail": (proc.stdout or "").strip().splitlines()[-2:], "stderr_tail": (proc.stderr or "").strip().splitlines()[-2:]}
    if run_ok:
        new_rows = {}
        for line in F_UI_STRINGS.read_text(encoding="utf-8").splitlines():
            if line.strip():
                x = json.loads(line)
                new_rows[x["id"]] = x
        assert len(new_rows) == len(expected) == 5914
        mism = 0
        for rid, nb in expected.items():
            x = new_rows[rid]
            assert x["new_bytes_len"] == len(nb) and x["new_bytes_hex"] == nb.hex(), rid
            assert x["old_bytes_len"] == len(old_rows[rid]["old_bytes_hex"]) // 2 if rid in old_rows else True
        post["rows"] = len(new_rows)
        post["all_match_expected"] = True
        post["sha256"] = sha256_file(F_UI_STRINGS)
        post["total_new_bytes"] = total_bytes
    return {
        "rows": len(V["trans"]),
        "errors": 0,
        "total_new_bytes": total_bytes,
        "old_ui_new_strings_total_bytes": old_total,
        "equals_old_ui_new_strings_total": total_bytes == old_total,
        "affected_rows": {"count": len(affected_ids), "ids": affected_ids, "by_char_rows": dict(affected_by_char)},
        "table_code_rows": table_code_rows,
        "ui_charset_new_trans_bytes_est": est,
        "equals_ui_charset_est": total_bytes == est,
        "est_note": "ui_charset.new_trans_bytes_est (87,252) is a low estimate: elen() applies cp932 'replace' to raw dst, counting non-cp932 simplified chars as 1 byte; actual encoded bytes (old and new ui_new_strings) are 98,496, per-row lengths identical.",
        "pua_preserved": True,
        "tokens_preserved": True,
        "preexisting_ui_new_strings": pre,
        "old_ui_new_strings": oldcmp,
        "table_code_note": "root tools/r5/encode_ui.py (03:44) encodes display chars with EBOOT table code (work/r5/font_codes.json): 誾=FBA7 (canonical EE8B), ⅰ=FA40 (canonical EEEF).",
        "encode_ui_rerun": post,
    }


# ---------------------------------------------------------------------------
# char_mapping_v2.json write (root fields preserved + overrides/additions)
# ---------------------------------------------------------------------------
def write_mapping(inp, V, P, A, sha, enc_info):
    m = copy.deepcopy(inp["m"])
    entries = P["entries"]
    out = dict(m)
    out["schema"] = "r5_char_mapping_v2_fixed"
    out["char_map"] = V["r4map"]  # unchanged R4 char_map
    out["ui_reuse"] = m["ui_reuse"]
    out["ui_direct"] = P["ui_direct_v2"]
    out["ui_borrow"] = P["ui_borrow_v2"]
    out["ui_new_carrier"] = m["ui_new_carrier"]
    out["ascii_fullwidth"] = P["union_fw"]
    out["ascii_fullwidth_ui"] = P["ui_fw_v2"]
    out["ascii_fullwidth_bns"] = P["r4_fw"]
    out["ascii_fullwidth_overrides"] = {
        e["ui_char"]: {
            "ascii": e["ui_char"],
            "normal_fullwidth": V["fw_src"][e["ui_char"]],
            "alias_char": e["alias_char"],
            "alias_slot": e["alias_slot"],
            "alias_cp932": e["alias_cp932"],
            "reason": "normal fullwidth target is an R4 carrier display char; original glyph restored in alias slot",
        }
        for e in entries
        if e["kind"] == "ascii"
    }
    out["glyph_restore"] = entries
    out["alias_chars"] = P["alias_chars"]
    out["alias_slots"] = P["alias_slots"]
    out["alias_slot_list"] = sorted(P["alias_slot_set"])
    out["new_carrier_slots"] = sorted(P["newcar_slot_set"])
    out["new_carrier_to_slot"] = m["new_carrier_to_slot"]
    out["ui_new_carrier_slots"] = m["ui_new_carrier_slots"]
    out["r4_carriers"] = m["r4_carriers"]
    out["existing_carrier_chars"] = V["existing_carrier_chars"] if "existing_carrier_chars" in V else sorted(V["r4car_set"])
    out["existing_carrier_slots"] = sorted(V["r4car_slots"])
    out["protected_r4_chars"] = sorted(V["r4prot"])
    out["protected_r4_slots"] = sorted(V["r4prot_slots"])
    out["ui_extra_protected_chars"] = P["ui_extra_prot"]
    out["ui_extra_protected_slots"] = sorted(inp["slot_of"][c] for c in P["ui_extra_prot"])
    out["protect_v2_count"] = m["protect_v2_count"]  # root scope 3395 (kept for compatibility)
    out["protect_v2"] = sorted(P["frozen_chars"])
    out["protect_v2_slots"] = sorted(inp["slot_of"][c] for c in P["frozen_chars"])
    out["protect_v2_extended_count"] = len(P["frozen_chars"])
    out["protect_v2_breakdown"] = {
        "r4_protected": len(V["r4prot"]),
        "r4_existing_carriers": len(V["r4car_set"]),
        "ui_extra_protected": len(P["ui_extra_prot"]),
        "restored_alias_slots": 12,
        "total_frozen": len(P["frozen_chars"]),
        "new_carrier_slots": 26,
        "spare_v2_remaining": 301,
        "sum": len(P["frozen_chars"]) + 26 + 301,
    }
    out["spare_v2"] = m["spare_v2"]  # root 339 (includes 26 new carriers + 12 aliases + 301 remaining)
    out["spare_v2_remaining"] = P["spare_remain"]
    out["spare_v2_remaining_slots"] = P["spare_remain_slots"]
    out["spare_v2_remaining_count"] = 301
    out["ui_total_map"] = P["ui_map"]
    out["total_map"] = P["total_map"]
    out["ui_fixed_dst_extra_chars"] = V["fixed_extra"]
    out["pua_codes"] = sorted(inp["u"]["pua_dst"].keys())
    out["entry12_v2_path"] = "work/r5/entry12_v2.bin"
    out["entry12_v2_size"] = ORIG_LEN
    out["entry12_v2_sha256"] = sha
    out["entry12_v2_r4_base_sha256"] = R4_SHA
    out["entry12_original_sha256"] = ORIG_SHA
    out["ui_encoding"] = {
        "rows": enc_info["rows"],
        "errors": enc_info["errors"],
        "total_new_bytes": enc_info["total_new_bytes"],
        "old_ui_new_strings_total_bytes": enc_info.get("old_ui_new_strings_total_bytes"),
        "ui_charset_new_trans_bytes_est": enc_info.get("ui_charset_new_trans_bytes_est"),
        "equals_ui_charset_est": enc_info.get("equals_ui_charset_est"),
        "est_note": enc_info.get("est_note"),
        "rules": "PUA raw; [tags]/printf/＠voice ASCII kept; newline/tab kept; other ASCII -> ascii_fullwidth_ui; non-ASCII -> ui_total_map (char_map + ui_*); strict cp932",
        "ui_new_strings": "work/r5/ui_new_strings.jsonl (refreshed by tools/r5/encode_ui.py)",
        "affected_rows": enc_info.get("affected_rows", {}).get("count", 0),
        "affected_row_ids": enc_info.get("affected_rows", {}).get("ids", []),
        "affected_by_char_rows": enc_info.get("affected_rows", {}).get("by_char_rows", {}),
        "old_ui_new_strings": enc_info.get("old_ui_new_strings", {}),
        "table_code_rows": enc_info.get("table_code_rows", {}),
        "preexisting_rows_changed": enc_info.get("preexisting_ui_new_strings", {}).get("diff_hex", 0),
    }
    out["stats"] = {
        "r4_char_map_count": 3244,
        "ui_reuse": 1877,
        "ui_direct": 92,
        "ui_borrow": 21,
        "ui_new_carrier": 26,
        "ui_dst_nonascii": 2016,
        "ui_dst_all_covered": True,
        "ui_fixed_dst_nonascii": len(V["fixed_dst_chars"]),
        "ui_fixed_extra_chars": V["fixed_extra"],
        "ui_fixed_extra_covered_by_r4_char_map": True,
        "ui_ascii_keys": 55,
        "ascii_fullwidth_union": 69,
        "ascii_fullwidth_bns_only": 14,
        "too_many": None,
        "glyph_restore_count": 12,
        "alias_slots": 12,
        "existing_carriers": 625,
        "new_carriers": 26,
        "protected_r4": 2760,
        "protected_v2_extended": len(P["frozen_chars"]),
        "spare_v2_remaining": 301,
        "new_carrier_mae_mean": A["new_mae"]["mean"],
        "new_carrier_mae_max": A["new_mae"]["max"],
        "ui_encoded_rows": enc_info["rows"],
        "ui_affected_rows": enc_info.get("affected_rows", {}).get("count", 0),
        "ui_new_strings_total_bytes": enc_info["total_new_bytes"],
        "entry12_v2_size": ORIG_LEN,
        "entry12_v2_sha256": sha,
        "diff_blocks_vs_r4": A["block_diff"]["diff_blocks_total"],
        "changed_bytes_vs_r4": A["block_diff"]["changed_bytes_vs_r4"],
    }
    out["notes"] = (
        "R4 char_map unchanged (3,244). R4 625 carriers + R4 protected 2,760 slots are byte-identical in entry12_v2. "
        "Root 26 new-carrier assignment kept as-is. 12 UI targets (. N v w, 惠, 鞘, 庙/吨/泼/蓝/轴/页 -> original 廟/噸/溌/藍/軸/頁) "
        "collided with R4 carrier display chars; their original glyphs were restored from the original entry12 into 12 alias slots "
        "(勺匂匙匡匪卒卵厘叙吻哩唆) and the mappings point to those alias display chars. "
        "ascii_fullwidth = union(BNS 48, UI 55) = 69 keys; ascii_fullwidth_ui = 55 (root scope); ascii_fullwidth_bns = 48 (R4 unchanged). "
        "protect_v2 (list) = 3,407 frozen chars = R4 protected 2,760 + R4 carriers 625 + UI extra 10 + aliases 12; protect_v2_count=3,395 kept as root scope. "
        "spare_v2 (root list, 339) = 26 new carriers + 12 aliases + 301 remaining (spare_v2_remaining)."
    )
    F_MAP_V2.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"[out] wrote {F_MAP_V2} ({F_MAP_V2.stat().st_size} B)")
    return out


# ---------------------------------------------------------------------------
# Preview
# ---------------------------------------------------------------------------
BG = (13, 16, 24)
C_RESTORED = (255, 172, 78)
C_CARRIER = (116, 255, 158)
C_BORROW = (255, 206, 96)
C_ASCII = (150, 190, 255)
C_DIRECT = (245, 246, 250)
C_REUSE = (208, 222, 248)
C_GRAY = (140, 150, 170)
UI_SAMPLES = [
    ("这次将说明第一个[ss]成长[/]。\n成长指的是设施的Lv上升。\nLv最多可上升至[ss]3[/]。", "v×2 恢复原全角ｖ；[ss] tag 保持 ASCII"),
    ("不存在可供选择的 new 武将。\n请从「武家宅邸」选择「武将编辑」\n来创建 new 武将", "w×2 恢复原全角ｗ；new carrier"),
    ("步行IN_R", "N 恢复原全角Ｎ"),
    ("...烦恼的事，能否请您听听呢？\n铁匠铺的炉子状态不佳，我正打算修理时\n却发现拿不到用于炉子修理的真砂", ".×3 恢复原全角．"),
    ("部分商品正以优惠价格提供！", "惠 还原原字形（R4 槽原为「揍」）"),
    ("寺庙", "庙→原「廟」字形（R4 槽原为「芒」）"),
    ("卷轴", "轴→原「軸」字形（R4 槽原为「驒」）"),
    ("活泼", "泼→原「溌」字形（R4 槽原为「绚」）"),
    ("页面翻页", "页→原「頁」字形（R4 槽原为「讥」）"),
    ("吨吨", "吨→原「噸」字形（R4 槽原为「瑕」）"),
    ("鞘", "鞘 还原原字形（R4 槽原为「噜」）"),
    ("位于画面左下方的蓝色圆环进度条\n称为[se]“练技条”[/]。", "蓝→原「藍」字形（R4 槽原为「鲑」）"),
    ("兑换商", "new carrier 兑→丙"),
    ("出售装备物品", "new carrier 售→丁"),
    ("可以强化附加在木屐上的技能", "new carrier 屐→乾"),
]


def _font(size, weight=None):
    f = ImageFont.truetype(FONT_PATH, size)
    if weight:
        try:
            f.set_variation_by_name(weight)
        except Exception:
            pass
    return f


def build_preview(inp, V, P, A, ver, enc_info):
    W = 1500
    slot_of = inp["slot_of"]
    m = inp["m"]
    ui_map = P["ui_map"]
    ui_fw = P["ui_fw_v2"]
    alias_set = P["alias_set"]
    newc_vals = V["newc_vals"]
    alias_ui = {e["ui_char"] for e in P["entries"]}
    orig_pages, r4_pages, v2_pages = A["orig_pages"], A["r4_pages"], A["v2_pages"]
    f_title = _font(27, "Bold")
    f_sub = _font(14)
    f_sec = _font(16, "Medium")
    f_src = _font(13)
    f_small = _font(11)
    f_tiny = _font(10)
    f_lbl = _font(12)
    f_grid = _font(13)
    f_arrow = _font(14)
    f_tag = _font(19)

    im = Image.new("RGB", (W, 2200), BG)
    d = ImageDraw.Draw(im)

    d.text((24, 14), "R5 · 合并 BNS+UI 映射 v2 与图集 entry12_v2.bin（R4 entry12_full + 26 新载体 + 12 原字形恢复）", font=f_title, fill=(236, 241, 255))
    d.text(
        (24, 56),
        "R4 625 载体与 R4 protected 2,760 槽逐字节不变；26 个 UI 新载体按 root 分配槽位重绘；"
        "12 个与 R4 载体冲突的 UI 目标（. N v w / 惠 鞘 / 庙吨泼蓝轴页）从原始 entry12 复制原字形到 alias 槽恢复",
        font=f_sub,
        fill=(178, 192, 214),
    )
    d.text(
        (24, 80),
        f"UI 映射 2,016 字全命中（reuse 1,877 / direct 92 / borrow 21 / new carrier 26） · UI ASCII 55 全角（4 项 alias） · "
        f"新载体 MAE 均值 {ver['new_carriers']['mae']['mean']}/255（最大 {ver['new_carriers']['mae']['max']}） · 12 恢复字形 RGBA 差异 = 0",
        font=f_sub,
        fill=(190, 206, 228),
    )
    d.text(
        (24, 104),
        f"UI 编码 5,914 行 0 errors · 总字节 {enc_info['total_new_bytes']:,}（= 旧 ui_new_strings 实际总量；逐行长度全同）· 旧→新 {enc_info['old_ui_new_strings']['diff_hex']} 行仅 hex 变化（{enc_info['affected_rows']['count']} alias 冲突 + {enc_info['table_code_rows']['count']} 誾表码）",
        font=f_sub,
        fill=(190, 206, 228),
    )
    # legend
    lx = 24
    for col, label in [(C_REUSE, "reuse(经 R4 映射)"), (C_DIRECT, "direct 原字"), (C_BORROW, "borrow 借字"), (C_CARRIER, "new carrier 重绘"), (C_RESTORED, "restored 原字形恢复"), (C_ASCII, "ASCII 全角"), (C_GRAY, "tag/参数/PUA")]:
        d.rectangle([lx, 132, lx + 12, 144], fill=col)
        d.text((lx + 18, 130), label, font=f_small, fill=(176, 190, 212))
        lx += 26 + int(d.textlength(label, font=f_small)) + 14
    d.line([(24, 156), (W - 24, 156)], fill=(42, 50, 68))

    # ---- ① 26 new carriers before -> after ----------------------------------
    y = 170
    d.text((24, y), "① UI 新载体 26 个（左=R4 槽内旧字形，右=重绘目标字；按 root carrier_v2_assignment）", font=f_sec, fill=(208, 224, 250))
    y += 28
    rows = ver["new_carriers"]["rows"]
    x0, y0, cw, rh = 24, y, 108, 74
    for i, r in enumerate(rows):
        t, c, s = r["target"], r["carrier"], r["slot"]
        old = _cell(r4_pages, s)[:, :, 3]
        new = _cell(v2_pages, s)[:, :, 3]
        ix = x0 + (i % 13) * cw
        iy = y0 + (i // 13) * rh
        im.paste(Image.new("RGB", (34, 34), (205, 210, 222)), (ix, iy), Image.fromarray(old, "L").resize((34, 34), Image.LANCZOS))
        d.text((ix + 37, iy + 6), "→", font=f_arrow, fill=(120, 140, 168))
        im.paste(Image.new("RGB", (34, 34), C_CARRIER), (ix + 54, iy), Image.fromarray(new, "L").resize((34, 34), Image.LANCZOS))
        d.text((ix, iy + 38), f"{t}→{c}", font=f_lbl, fill=(255, 224, 150))
        d.text((ix, iy + 53), f"s{s} {r['cp932']} MAE {r['mae']:.2f}", font=f_tiny, fill=(132, 150, 176))
    y = y0 + 2 * rh + 4
    d.line([(24, y + 4), (W - 24, y + 4)], fill=(42, 50, 68))

    # ---- ② 12 restores ------------------------------------------------------
    y += 16
    d.text((24, y), "② 12 个原字形恢复 alias 槽（左=R4 槽内错误字形，右=从原始 entry12 复制的原字形；RGBA 差异 0）", font=f_sec, fill=(208, 224, 250))
    y += 28
    rs = ver["aliases"]["rows"]
    x0, y0, cw, rh = 24, y, 238, 74
    for i, r in enumerate(rs):
        s_r4, s_al = r["source_slot"], r["alias_slot"]
        old = _cell(r4_pages, s_al)[:, :, 3]
        new = _cell(v2_pages, s_al)[:, :, 3]
        ix = x0 + (i % 6) * cw
        iy = y0 + (i // 6) * rh
        im.paste(Image.new("RGB", (34, 34), (205, 210, 222)), (ix, iy), Image.fromarray(old, "L").resize((34, 34), Image.LANCZOS))
        d.text((ix + 37, iy + 6), "→", font=f_arrow, fill=(120, 140, 168))
        im.paste(Image.new("RGB", (34, 34), C_RESTORED), (ix + 54, iy), Image.fromarray(new, "L").resize((34, 34), Image.LANCZOS))
        if r["kind"] == "ascii":
            lab = f"ASCII {r['ui_char']!r} → 原全角 {r['original_glyph']!r}"
        elif r["kind"] == "direct":
            lab = f"direct {r['ui_char']} → 原字形 {r['original_glyph']}"
        else:
            lab = f"borrow {r['ui_char']} → 原字形 {r['original_glyph']}"
        d.text((ix, iy + 38), lab, font=f_lbl, fill=(255, 224, 150))
        d.text((ix, iy + 53), f"R4槽={r['orphan_r4_carrier_target']} → alias {r['alias_char']} s{r['alias_slot']} {r['cp932']}", font=f_tiny, fill=(132, 150, 176))
    y = y0 + 2 * rh + 4
    d.line([(24, y + 4), (W - 24, y + 4)], fill=(42, 50, 68))

    # ---- ③ UI samples rendered from v2 atlas --------------------------------
    y += 16
    d.text((24, y), "③ UI 实际译文样文（用 entry12_v2 解码后图集 alpha 合成；小字为译文原文/说明；PUA 图标与 tag/参数以灰字示意）", font=f_sec, fill=(208, 224, 250))
    y += 28

    def classify_ui(c):
        if c in alias_ui:
            return "restored"
        if c in m["ui_new_carrier"]:
            return "carrier"
        if c in m["ui_borrow"]:
            return "borrow"
        if c in m["ui_direct"]:
            return "direct"
        if c in m["ui_reuse"]:
            return "reuse"
        return "unknown"

    def parse_ui(text):
        out = []
        i = 0
        n = len(text)
        while i < n:
            c = text[i]
            if ispua(c):
                out.append(("pua", c, None))
                i += 1
                continue
            mm = RE_KEEP.match(text, i)
            if mm:
                out.append(("keep", mm.group(0), None))
                i = mm.end()
                continue
            if c == "\n":
                out.append(("nl", c, None))
                i += 1
                continue
            if c in "\r\t":
                i += 1
                continue
            if 0x20 <= ord(c) < 0x7F:
                fw = ui_fw.get(c)
                if fw is None:
                    out.append(("unknown", c, c))
                elif fw in alias_set:
                    out.append(("restored", c, fw))
                else:
                    out.append(("ascii", c, fw))
                i += 1
                continue
            if c in ui_map:
                out.append((classify_ui(c), c, ui_map[c]))
            else:
                out.append(("unknown", c, c))
            i += 1
        return out

    COLORS = {"restored": C_RESTORED, "carrier": C_CARRIER, "borrow": C_BORROW, "direct": C_DIRECT, "reuse": C_REUSE, "ascii": C_ASCII, "unknown": (255, 90, 90)}
    sample_stats = []
    for text, note in UI_SAMPLES:
        toks = parse_ui(text)
        cnt = collections.Counter(k for k, _, _ in toks)
        assert cnt["unknown"] == 0, (text, cnt)
        d.text((26, y), f"原文：{text.replace(chr(10), ' / ')}", font=f_src, fill=(126, 140, 164))
        d.text((W - 24, y + 1), note, font=f_tiny, fill=(110, 130, 158), anchor="ra")
        x = 26
        gy = y + 19
        line_top = gy
        for kind, src, mapped in toks:
            if kind == "nl":
                x = 26
                gy += 38
                continue
            if kind == "keep":
                d.text((x, gy + 4), src, font=f_tag, fill=C_GRAY)
                x += int(d.textlength(src, font=f_tag)) + 2
                continue
            if kind == "pua":
                d.text((x, gy + 4), "□", font=f_tag, fill=C_GRAY)
                x += 26
                continue
            if kind == "unknown":
                d.rectangle([x, gy + 2, x + 26, gy + 28], outline=(255, 90, 90), width=2)
                x += 30
                continue
            slot = slot_of[mapped]
            alpha = _cell(v2_pages, slot)[:, :, 3]
            im.paste(Image.new("RGB", (32, 32), COLORS[kind]), (x, gy), Image.fromarray(alpha, "L"))
            x += 33
        y = gy + 40
        sample_stats.append({"text": text, "note": note, "counts": dict(cnt)})
    d.line([(24, y), (W - 24, y)], fill=(42, 50, 68))

    y += 14
    e = ver
    d.text(
        (24, y),
        f"entry12_v2.bin: {ORIG_LEN:,} B · SHA-256 {A['sha']}",
        font=f_src,
        fill=(214, 226, 244),
    )
    y += 22
    d.text(
        (24, y),
        f"原始 entry12 {ORIG_SHA} · R4 entry12_full {R4_SHA} · 差异字节 {e['block_diff']['changed_bytes_vs_r4']:,}/{(26 + 12) * 64 * 16:,}（仅 38 槽 2,432 个 DXT5 块）；page4/header/纹理信息逐字节不变",
        font=f_small,
        fill=(160, 176, 200),
    )
    y += 20
    d.text(
        (24, y),
        f"保护校验：R4 protected {e['protected_r4']['count']} 槽 RGBA 差异 0（{e['protected_r4']['pixels']:,} px）· R4 625 载体差异 0 · 未触及 311 槽差异 0 · 12 alias 与原始原字形差异 0 · 26 新载体非空且更接近目标字",
        font=f_small,
        fill=(160, 176, 200),
    )
    y += 20
    d.text(
        (24, y),
        f"端到端 UI 字形校验：2,016 UI 非 ASCII + 55 ASCII 全角落到预期字形（reuse 经 R4 载体渲染 MAE 最大 {e['ui_glyph_checks']['max_render_mae']}；restored/原字形差异 0）；encode_ui 重跑 5,914 行 0 errors",
        font=f_small,
        fill=(160, 176, 200),
    )
    y += 20
    d.text(
        (24, y),
        f"新载体 MAE: 均值 {e['new_carriers']['mae']['mean']} / 中位 {e['new_carriers']['mae']['median']} / P95 {e['new_carriers']['mae']['p95']} / 最大 {e['new_carriers']['mae']['max']}（/255），单像素最大 |Δ|={e['new_carriers']['mae']['max_abs_pixel_error']}",
        font=f_small,
        fill=(160, 176, 200),
    )
    y += 24
    im = im.crop((0, 0, W, y + 14))
    im.save(F_PREVIEW)
    log(f"[preview] wrote {F_PREVIEW} ({W}x{im.height})")
    return sample_stats


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def write_report(inp, V, P, A, ver, enc_info, mapping, preview_samples):
    m = inp["m"]
    slot_of = inp["slot_of"]
    L = []
    A_ = L.append
    e = ver
    A_("# R5 P0-1 合并 BNS+UI 字符映射 v2 与全量载体图集 entry12_v2 报告")
    A_("")
    A_("生成脚本：`tools/r5/build_font_v2.py`（可复现；不改 R4 文件，不改 BNS/ISO）。")
    A_("")
    A_("## 1. 产物")
    A_("")
    A_("| 产物 | 大小 | 说明 |")
    A_("|---|---|---|")
    A_(f"| `work/r5/entry12_v2.bin` | {ORIG_LEN:,} B | SHA-256 `{A['sha']}`；G1T 0050 重解析通过 |")
    A_(f"| `work/r5/char_mapping_v2.json` | {F_MAP_V2.stat().st_size:,} B | R4 `char_map` 不变 + UI 映射 + 12 冲突修复 + alias/glyph_restore + protect/spare/entry12_v2_sha256 |")
    A_(f"| `work/r5/font_v2_verify.json` | {F_VERIFY.stat().st_size:,} B | 机器可读校验证据 |")
    A_(f"| `work/r5/font_v2_preview.png` | {F_PREVIEW.stat().st_size:,} B | 26 新载体 + 12 恢复 + UI 样文 |")
    A_(f"| `work/r5/carrier_v2_table.tsv` | {F_CARRIER_TSV.stat().st_size:,} B | 26 新载体平表（含 MAE） |")
    A_(f"| `work/r5/glyph_restore_table.tsv` | {F_RESTORE_TSV.stat().st_size:,} B | 12 恢复字形平表 |")
    A_(f"| `work/r5/ui_new_strings.jsonl` | {F_UI_STRINGS.stat().st_size:,} B | root 用最终 mapping 重跑 `tools/r5/encode_ui.py` 刷新（5,914 行）；本脚本模拟编码逐行一致、未覆盖 |")
    A_("")
    A_(f"- R4 基线：`work/r4/entry12_full.bin` SHA-256 `{R4_SHA}`（未改动）；原始 entry12 SHA-256 `{ORIG_SHA}`。")
    A_(f"- 输出 `entry12_v2.bin`：{ORIG_LEN:,} B，SHA-256 `{A['sha']}`；G1T `{A['ver']}`（4×1024² + 1×256² DXT5；fsize=end）。")
    A_("")
    A_("## 2. 关键发现：12 个 UI 目标与 R4 载体冲突（必须修复）")
    A_("")
    A_("R4 为 BNS 把 625 个 spare 槽重绘成缺失简体字，其中 12 个槽的显示字恰好被 R5 UI 用作映射目标；若按 03:37 版 v2 映射编码，UI 会显示 R4 重绘的**错误字形**：")
    A_("")
    A_("| UI 类别 | UI 源字 | 原 v2 目标 | 目标槽 | R4 槽内实际字形 | R4 槽内字形（错误显示） | UI 出现 | 解码 MAE（R4 槽 vs 原字形） |")
    A_("|---|---|---|---|---|---|---|---|")
    for r in e["aliases"]["rows"]:
        ui_disp = r["ui_char"]
        if r["kind"] == "ascii":
            goal = r["original_glyph"]
            A_(f"| ASCII 全角 | `{ui_disp}` | `{goal}` | {r['source_slot']} | **{r['orphan_r4_carrier_target']}** | `{ui_disp}`→会显示「{r['orphan_r4_carrier_target']}」 | {r['ui_count']} 次 | {r['r4_wrong_glyph_mae_vs_original']} |")
        elif r["kind"] == "direct":
            A_(f"| direct | {ui_disp} | {ui_disp} | {r['source_slot']} | **{r['orphan_r4_carrier_target']}** | 「{ui_disp}」→会显示「{r['orphan_r4_carrier_target']}」 | {r['ui_count']} 次 | {r['r4_wrong_glyph_mae_vs_original']} |")
        else:
            A_(f"| borrow | {ui_disp}→{r['original_glyph']} | {r['original_glyph']} | {r['source_slot']} | **{r['orphan_r4_carrier_target']}** | 「{ui_disp}」→会显示「{r['orphan_r4_carrier_target']}」 | {r['ui_count']} 次 | {r['r4_wrong_glyph_mae_vs_original']} |")
    A_("")
    A_("样例：`Lv上升` 会显示成「L绑上升」（v→ｖ），`new 武将`→「ne羁 武将」（w→ｗ），`...烦恼`→「啊啊啊烦恼」（.→．），`步行IN_R`→「步行I喊_R」（N→Ｎ），`优惠价格`→「优揍价格」（惠），`寺庙`→「寺芒」（庙→廟），`卷轴`→「卷驒」（轴→軸），`页面翻页`→「讥面翻讥」（页→頁），`活泼`→「活绚」（泼→溌），`吨吨`→「瑕瑕」（吨→噸），`鞘`→「噜」，`蓝色`→「鲑色」（蓝→藍）。")
    A_("")
    A_("**修复**：从**原始 entry12** 复制这 12 个原字形的 DXT5 块（每字 64 块 = 1,024 B）到 12 个 alias 槽，并把 UI 映射指向 alias 显示字；**不改 R4 625 载体、不改 R4 protected 2,760 槽、不改 root 26 槽分配**。alias 显示字取 root `spare_v2` 中 26 个新载体之后的 12 个真 spare：`" + "".join(P["alias_chars"]) + "`（按 `spare_v2` 排序顺序）。")
    A_("")
    A_("| 类别 | UI 源字 | 原字形 | R4 错字 | 源槽 | alias 字 | alias 槽 | cp932 | 恢复校验 |")
    A_("|---|---|---|---|---|---|---|---|---|")
    for r in e["aliases"]["rows"]:
        A_(f"| {r['kind']} | {r['ui_char']} | {r['original_glyph']} | {r['orphan_r4_carrier_target']} | {r['source_slot']} | {r['alias_char']} | {r['alias_slot']} | {r['cp932']} | RGBA diff {r['restore_max_rgba_diff_vs_original']} ✅ |")
    A_("")
    A_("## 3. 映射 v2（`char_mapping_v2.json`）")
    A_("")
    A_("| 字段 | 数量 | 说明 |")
    A_("|---|---|---|")
    A_("| `char_map` | 3,244 | **R4 原样**（与 `work/r4/char_mapping.json.char_map` 逐项相等） |")
    A_(f"| `ui_reuse` | {len(m['ui_reuse'])} | UI 用字在 R4 char_map 中 → R4 映射目标（含 `·`→`・`、`—`→`―`；其中 171 个经 R4 载体渲染，正确） |")
    A_(f"| `ui_direct` | {len(P['ui_direct_v2'])} | UI 用字在字库 → 原字；其中 **惠、鞘** 2 个指向 alias 显示字（原字形恢复） |")
    A_(f"| `ui_borrow` | {len(P['ui_borrow_v2'])} | 借字 → 目标字；其中 **庙/吨/泼/蓝/轴/页** 6 个指向 alias 显示字（原 廟/噸/溌/藍/軸/頁 字形恢复） |")
    A_(f"| `ui_new_carrier` | {len(m['ui_new_carrier'])} | UI 新缺失字 → carrier 显示字（root `carrier_v2_assignment` 原样） |")
    A_(f"| `ui_total_map` | {len(P['ui_map'])} | UI 非 ASCII 2,016 字全映射（供 UI 编码） |")
    A_(f"| `total_map` | {len(P['total_map'])} | BNS+UI 并集（3,244 + 139 UI 新增） |")
    A_(f"| `ascii_fullwidth` | {len(P['union_fw'])} | BNS 48 ∪ UI 55 = **69**（并集，供任何编码器安全使用；4 项 override 指向 alias） |")
    A_(f"| `ascii_fullwidth_ui` | {len(P['ui_fw_v2'])} | UI 55 键（root 口径；4 项 override：`.`→{P['ui_fw_v2']['.']}、`N`→{P['ui_fw_v2']['N']}、`v`→{P['ui_fw_v2']['v']}、`w`→{P['ui_fw_v2']['w']}） |")
    A_(f"| `ascii_fullwidth_bns` | {len(P['r4_fw'])} | BNS 48 键（与 R4 完全相同；14 个 BNS-only 键不在 UI 55 中） |")
    A_("")
    A_("说明：root 口径的 UI ASCII 全角 55 键中，47 项保持原全角字（均受保护），4 项（`. N v w`）因原全角字槽位已被 R4 载体占用而改用 alias 显示字；编码后仍是 2 字节 cp932，**字节长度不变**。BNS 48 键与 UI 55 键并集为 69（重叠 34），`ascii_fullwidth` 给并集；UI 编码器只需 UI 55 键（`ascii_fullwidth_ui`），BNS 仍可用 R4 48 键（`ascii_fullwidth_bns`）或并集。")
    A_("")
    A_("## 4. 保护集 / spare（与 root 口径对账）")
    A_("")
    A_("| 项目 | 数量 | 说明 |")
    A_("|---|---|---|")
    A_("| R4 protected 槽 | 2,760 | 逐字节保留；v2 与 R4/原始 RGBA 差异 0 |")
    A_("| R4 625 载体槽 | 625 | 逐字节保留；v2 与 R4 RGBA 差异 0 |")
    A_(f"| UI 额外保护（direct/borrow 落在 R4 未用 spare） | {len(P['ui_extra_prot'])} | `" + "".join(P["ui_extra_prot"]) + "`（7 direct + 3 borrow 目标；原字形完好，保护） |")
    A_("| 12 alias 槽 | 12 | 恢复原字形；保护（不允许再被占用） |")
    A_("| **protect_v2（frozen，含 R4 载体）** | **3,407** | 2,760 + 625 + 10 + 12；`protect_v2` 列表 / `protect_v2_slots` |")
    A_("| 26 新载体槽 | 26 | root 分配（`ui_new_carrier_slots`）；重绘 |")
    A_("| **spare_v2 剩余** | **301** | `spare_v2_remaining`（301 个汉字） |")
    A_("| 合计 | 3,734 | 3,407 + 26 + 301 |")
    A_("")
    A_("**与 root 口径对账**：root `protect_v2_count=3,395`（R4 2,760 + R4 目标/载体 625 + UI 额外 10；即 `protect_v2` 在 root 处含 R4 载体）与 `spare_v2` 339 = 26 新载体 + 12 alias + 301 剩余 + **0**；`protect_v2_extended_count=3,407` 是加上 12 alias 后的冻结槽总数。`char_mapping_v2.json` 保留 root 字段 `protect_v2_count`/`spare_v2`/`ui_new_carrier_slots`/`new_carrier_to_slot`，并新增 `protect_v2`（3,407 列表）、`protect_v2_breakdown`、`spare_v2_remaining`(301)、`alias_*`、`glyph_restore`。")
    A_("")
    A_("## 5. 图集 entry12_v2 构建")
    A_("")
    A_(f"- 基于 `work/r4/entry12_full.bin`（{ORIG_LEN:,} B，SHA `{R4_SHA}`）就地 patch：")
    A_("  - **26 个新载体**：按 root `ui_new_carrier`/`ui_new_carrier_slots`（售→丁 slot2256、兑→丙 2850、瞩→乍 2515、钥→乞 1212、屐→乾 761、碌→亙 3336、浏→亜 381、嘀→亥 451、屿→伶 3266、兹→侮 2808、鹭→俄 636、堇→倖 1218、钧→倣 2903、骷→倹 1118、髅→偵 2329、钏→傍 2939、绯→億 583、鸢→儲 3069、鸱→冴 1387、筱→凸 2492、诘→凹 564、莳→刊 765、绀→剖 2940、翩→剤 1382、跌→劉 3213、袜→勅 2288），用 `render_glyph(target, 30, 'Medium')` 渲染（Noto Sans SC VF、32×32、1px margin），DXT5 alpha 块编码（白 RGB、8 级 alpha）写入对应 64 块；")
    A_("  - **12 个 alias 槽**：从**原始 entry12** 复制对应原字形的 64 个 DXT5 块（逐字节复制，0 误差）。")
    A_(f"- 共触及 38 槽 × 64 = **2,432** 个 DXT5 块（允许范围 {(26+12)*64*16:,} B）；块级比对：**{e['block_diff']['diff_blocks_total']:,}/2,432** 块与 R4 不同，差异字节 **{e['block_diff']['changed_bytes_vs_r4']:,}** B（其余字节相同）；page4、header、纹理信息与未触及槽逐字节不变。")
    A_("")
    A_("## 6. 校验结果")
    A_("")
    A_("| 校验项 | 结果 |")
    A_("|---|---|")
    A_(f"| 输出大小 4,259,948 B / G1T 0050 重解析 | ✅ {ORIG_LEN:,} B，4×1024² + 1×256² |")
    A_(f"| R4 protected 2,760 槽 vs R4 / 原始 | ✅ alpha 最大差 0、RGBA 最大差 0（2,826,240 px 逐槽解码比对；{e['protected_r4']['diff_pixels']} 差异像素） |")
    A_(f"| R4 625 载体槽 vs R4 | ✅ RGBA 最大差 0（逐槽解码比对；字节亦逐块相同） |")
    A_(f"| 未触及 311 槽（301 剩余 spare + 10 UI 额外保护） | ✅ 与 R4/原始 RGBA 最大差 0 |")
    A_(f"| 12 alias 恢复 | ✅ 每个 alias 槽与原始对应槽 RGBA 最大差 0；R4 源槽仍保留 R4 载体字形；alias 槽相对 R4 已改变 |")
    A_(f"| 26 新载体 | ✅ 26/26 解码非空、alpha 相对 R4 旧字形改变、更接近目标字；MAE 均值 **{e['new_carriers']['mae']['mean']}** / 中位 {e['new_carriers']['mae']['median']} / P95 {e['new_carriers']['mae']['p95']} / 最大 {e['new_carriers']['mae']['max']}（/255），单像素最大 \\|Δ\\|={e['new_carriers']['mae']['max_abs_pixel_error']} |")
    A_(f"| 端到端 UI 字形（2,016 非 ASCII + 55 ASCII 全角） | ✅ 0 errors；明细：reuse 经 R4 载体渲染 MAE（{e['ui_glyph_checks']['checks'].get('reuse_via_r4_carrier_render_mae', 0)} 字，最大 {e['ui_glyph_checks']['max_render_mae']}）、reuse 原字形 =0（{e['ui_glyph_checks']['checks'].get('reuse_original_glyph_eq', 0)}）、direct 原字形 =0（{e['ui_glyph_checks']['checks'].get('direct_original_glyph_eq', 0)}）、direct 恢复 =0（{e['ui_glyph_checks']['checks'].get('direct_restored_glyph_eq', 0)}）、borrow 原字形 =0（{e['ui_glyph_checks']['checks'].get('borrow_original_glyph_eq', 0)}）、borrow 恢复 =0（{e['ui_glyph_checks']['checks'].get('borrow_restored_glyph_eq', 0)}）、new carrier MAE（{e['ui_glyph_checks']['checks'].get('new_carrier_render_mae', 0)} 字）、ASCII 原字形 =0（{e['ui_glyph_checks']['checks'].get('ascii_original_glyph_eq', 0)}）、ASCII 恢复 =0（{e['ui_glyph_checks']['checks'].get('ascii_restored_glyph_eq', 0)}） |")
    A_(f"| UI 映射覆盖 | ✅ 2,016/2,016 UI 非 ASCII 字符全部映射；映射目标均在字库且 2 字节 cp932；PUA 18 码不映射（原样透传）；另 `ui_dst_pua_fixed.json` 引入的 1 个额外字符 `　`(U+3000, 8 处) 已由 R4 `char_map` 直接覆盖（原字形，保护） |")
    A_(f"| UI 编码模拟（对齐 root 03:44 版 `encode_ui.py`） | ✅ 5,914 行 0 errors；PUA 顺序/多重集、`[tags]`/`%s`/`＠` token 保持；总字节 **{enc_info['total_new_bytes']:,}** = 旧 `ui_new_strings.jsonl` 实际总量（逐行长度全同）；与当前 `ui_new_strings.jsonl` 逐行字节一致。注：`ui_charset.new_trans_bytes_est` 87,252 是低估（其 `elen()` 对 raw dst 用 cp932 `replace`，把 4,218 行中不可编码简体字按 1B 计；实际编码 2B） |")
    A_(f"| vs `ui_new_strings_old.jsonl`（03:37 旧映射） | ✅ 5,914 行长度全部相同、总量不变（{enc_info['total_new_bytes']:,} B）；**{enc_info['old_ui_new_strings']['diff_hex']} 行** hex 变化 = **{enc_info['affected_rows']['count']} 行** alias 冲突修复（`. N v w 惠 鞘 庙 吨 泼 蓝 轴 页`）+ **{enc_info['table_code_rows']['count']} 行** `誾` 表码修正（canonical EE8B → EBOOT FBA7，root 03:44 版编码器；`{'、'.join(enc_info['table_code_rows']['ids'])}`）；EBOOT pool 布局不受影响 |")
    A_("")
    A_("## 7. UI 编码影响（`ui_new_strings.jsonl`）")
    A_("")
    A_("root 已用修正后的 `char_mapping_v2.json` 重跑 `tools/r5/encode_ui.py`（03:44 版，显示字优先 EBOOT 表码 `work/r5/font_codes.json`）；本脚本独立模拟同一编码规则并逐行比对（一致，未覆盖文件）：")
    A_("")
    A_("- 5,914 行全部编码成功，0 errors；PUA 图标字节、`[tags]`、`%d/%s`、`＠` token 与原文一致。编码器（root 03:44 版 `encode_ui.py`）对显示字优先使用 EBOOT 字库表码（`work/r5/font_codes.json`）：`誾`=FBA7（canonical EE8B）、`ⅰ`=FA40（canonical EEEF）。本脚本模拟编码与当前 `ui_new_strings.jsonl` 逐行逐字节一致。")
    A_(f"- 与 `ui_new_strings_old.jsonl`（03:37，旧映射+旧编码器）相比：**行数、每行 new_bytes_len、总字节数（{enc_info['total_new_bytes']:,} B）完全一致**；**{enc_info['old_ui_new_strings']['diff_hex']} 行** `new_bytes_hex` 改变：")
    A_(f"  - **{enc_info['affected_rows']['count']} 行** alias 冲突修复（含 `. N v w 惠 鞘 庙 吨 泼 蓝 轴 页` 的行；旧映射会显示成 R4 载体错字），ID 见 `font_v2_verify.json.ui_encoding.affected_rows.ids`；")
    A_(f"  - **{enc_info['table_code_rows']['count']} 行** `誾` 表码修正（`{', '.join(enc_info['table_code_rows']['ids'])}`）：旧编码器用 canonical EE8B，root 03:44 版改用 EBOOT 表码 FBA7（均 2 字节，长度不变），与 alias 修复无关。")
    A_(f"- 本次脚本运行时，`ui_new_strings.jsonl` 已由 root 用最终 alias 映射刷新（内容与本脚本预期逐字节一致，SHA-256 `{enc_info['encode_ui_rerun'].get('sha256')}`），故脚本未再覆盖（`skipped={enc_info['encode_ui_rerun'].get('skipped')}`）。")
    A_("- 因此 r2-eboot-ui 的 EBOOT 池布局/长度计算无需改动，只需用新的 `ui_new_strings.jsonl` 重新生成 `EBOOT_ui_full.BIN`（若已按旧文件构建，请重建一次）。")
    A_("")
    A_("## 8. 预览图")
    A_("")
    A_(f"`work/r5/font_v2_preview.png`（{F_PREVIEW.stat().st_size:,} B）：① 26 新载体 before→after（R4 旧字形 → 重绘目标，含 slot/cp932/MAE）；② 12 个原字形恢复（左=R4 槽错误字形，右=原字形恢复，含 R4 错字、alias 槽、cp932）；③ 15 条真实 UI 译文样文（用 entry12_v2 解码 alpha 合成；颜色区分 reuse/direct/borrow/new carrier/restored/ASCII/tag·PUA）。")
    A_("")
    A_("## 9. 复现与限制")
    A_("")
    A_("```bash")
    A_("<HOME> tools/r5/build_font_v2.py")
    A_("```")
    A_("")
    A_("限制与说明：")
    A_("")
    A_("1. **不改 R4 文件**：`work/r4/entry12_full.bin`、`work/r4/char_mapping.json` 未改动；R4 625 载体与 R4 protected 2,760 槽在 v2 中逐字节保留（0 差异）。")
    A_("2. **12 个 alias 槽占用原 R4 未用 spare 汉字**（`" + "".join(P["alias_chars"]) + "`）：这些字在 BNS 新文本与 UI 译文中均未使用；其槽位现存放恢复的原字形（`．Ｎｖｗ惠鞘噸廟溌藍軸頁`），不再显示原汉字；如未来文本用到这些字需重新规划。")
    A_("3. **PUA 图标**（18 个码，93 行）不经字库：`encode_ui.py` 原样输出 cp932 用户定义区字节；图集不含这些图标字形，EBOOT 侧由原 PUA 机制/图片资源处理（r2-eboot-ui 负责）。预览图中以 □ 灰字示意。")
    A_("4. **ASCII 全角**：UI 55 键中 4 项（`. N v w`）映射到 alias 显示字（原字形恢复），编码后仍 2 字节；其余 51 项使用原全角字形（受保护）。`ascii_fullwidth` 给 BNS 48 ∪ UI 55 = 69 键；如代码按 UI 口径计 55，请用 `ascii_fullwidth_ui`。")
    A_("5. **root 的 26 槽分配原样采用**，未重新分配；`spare_v2`（root 339 列表）保留；实际剩余 spare 为 `spare_v2_remaining` 301（339 − 26 新载体 − 12 alias）。")
    A_("6. **name_kanji 等未盘点表**仍可能含 R4 已重绘的 625 个载体字（R4 已知取舍延续；R4 protected 2,760 保持不动）；本轮 UI 译文中已核对所有用字字形正确。")
    A_("7. 未运行 RPCS3/未构建 EBOOT；`work/r5/EBOOT_ui_full.BIN` 由 root/r2-eboot-ui 用刷新后的 `ui_new_strings.jsonl` 构建。")
    A_("8. **载体/alias 方案的文本字节**：`ui_new_strings.jsonl` 解码后的 cp932 文本会出现 carrier/alias 显示字（如 `Ｌ勺上升`=Lv、`優匪`=优惠、`寺厘`=寺庙、`木乾`=木屐、`Ｉ匡＿Ｒ`=IN_R、`叙色`=蓝色），这是载体方案正常现象——对应槽在 `entry12_v2.bin` 中渲染为目标字形；不要以“解码文本是否可读”判断正确性，应以槽位/字形校验（§6 端到端检查）和实机截图为准。")
    A_("")
    A_("## 10. 附录：26 新载体表")
    A_("")
    A_("| 目标字 | carrier | slot | cp932 | page | MAE | 最大误差 |")
    A_("|---|---|---|---|---|---|---|")
    for r in e["new_carriers"]["rows"]:
        A_(f"| {r['target']} | {r['carrier']} | {r['slot']} | {r['cp932']} | {r['page']} | {r['mae']} | {r['max_error']} |")
    A_("")
    A_("## 11. 附录：12 恢复字形表")
    A_("")
    A_("| 类别 | UI 字 | 原字形 | R4 错字 | 源槽 | alias | alias 槽 | cp932 | 恢复 RGBA 差 |")
    A_("|---|---|---|---|---|---|---|---|---|")
    for r in e["aliases"]["rows"]:
        A_(f"| {r['kind']} | {r['ui_char']} | {r['original_glyph']} | {r['orphan_r4_carrier_target']} | {r['source_slot']} | {r['alias_char']} | {r['alias_slot']} | {r['cp932']} | {r['restore_max_rgba_diff_vs_original']} |")
    A_("")
    A_("## 12. 附录：UI 样文（预览图 ③）")
    A_("")
    A_("| 样文 | 说明 | 渲染分类统计 |")
    A_("|---|---|---|")
    for s in preview_samples:
        c = s["counts"]
        A_(f"| {s['text'].replace(chr(10), ' / ')} | {s['note']} | " + " · ".join(f"{k} {v}" for k, v in sorted(c.items()) if k != "nl") + " |")
    A_("")
    F_REPORT.write_text("\n".join(L), encoding="utf-8")
    log(f"[report] wrote {F_REPORT} ({F_REPORT.stat().st_size} B)")


# ---------------------------------------------------------------------------
def main():
    global FONT_CODE
    t0 = time.time()
    log("[1/8] loading inputs …")
    inp = load_all()
    FONT_CODE = inp["font_code"]
    slot_of = inp["slot_of"]
    V = validate_v2_inputs(inp)
    log(
        f"[in] R4 char_map 3244; UI dst 2016 (reuse {len(V['reuse'])}, direct {len(V['direct'])}, borrow {len(V['borrow'])}, new {len(V['newcar'])}); "
        f"root spare_v2 {len(V['free'])}"
    )
    log("[2/8] collision analysis + alias allocation …")
    P = build_plan(inp, V)
    for e in P["entries"]:
        log(f"  restore {e['kind']:6s} {e['ui_char']!r:>6s} -> orig {e['original_glyph']!r} (R4 slot glyph {e['r4_wrong_glyph']!r}) => alias {e['alias_char']} slot {e['alias_slot']}")
    log(f"  new carriers 26 slots: {sorted(P['newcar_slot_set'])}")
    log(f"  protect_v2 frozen 3407; spare_v2 remaining {len(P['spare_remain'])}")
    log("[3/8] building entry12_v2 from R4 entry12_full + original entry12 …")
    A = build_atlas(inp, V, P)
    log("[4/8] verifying atlas + end-to-end UI glyphs …")
    ver = verify_atlas(inp, V, P, A)
    ver["new_mae"] = ver["new_carriers"]["mae"]
    A["new_mae"] = ver["new_carriers"]["mae"]
    log(
        f"[verify] protected 2760 diff 0; R4 carriers 625 diff 0; untouched 311 diff 0; aliases 12 OK; "
        f"new carriers MAE mean {ver['new_carriers']['mae']['mean']} max {ver['new_carriers']['mae']['max']}; UI glyph checks {sum(ver['ui_glyph_checks']['checks'].values())} OK (max MAE {ver['ui_glyph_checks']['max_render_mae']})"
    )
    log("[5/8] writing provisional char_mapping_v2.json (for encode_ui.py) …")
    write_mapping(inp, V, P, A, A["sha"], {"rows": 0, "errors": 0, "total_new_bytes": 0, "preexisting_ui_new_strings": {"diff_hex": 0}})
    log("[6/8] UI encoding simulation + refresh ui_new_strings.jsonl via tools/r5/encode_ui.py …")
    enc_info = encode_ui_sim(inp, V, P, A)
    log(
        f"[encode] rows {enc_info['rows']} errors {enc_info['errors']} bytes {enc_info['total_new_bytes']} affected {enc_info['affected_rows']['count']} "
        f"olddiff {enc_info['old_ui_new_strings']['diff_hex']} tablecode {enc_info['table_code_rows']['count']} -> skipped={enc_info['encode_ui_rerun'].get('skipped')} sha={enc_info['encode_ui_rerun'].get('sha256')}"
    )
    assert enc_info["encode_ui_rerun"]["run_ok"], enc_info["encode_ui_rerun"]
    log("[7/8] writing final char_mapping_v2.json + verify JSON + TSVs …")
    mapping = write_mapping(inp, V, P, A, A["sha"], enc_info)
    verify_out = {
        "entry12_original": {"path": "work/extracted/PS3_GAME/USRDIR/LINKDATA_PS3.BNS", "offset": "0x%X" % ORIG_OFF, "length": ORIG_LEN, "sha256": ORIG_SHA},
        "entry12_r4": {"path": "work/r4/entry12_full.bin", "length": ORIG_LEN, "sha256": R4_SHA},
        "entry12_v2": {
            "path": "work/r5/entry12_v2.bin",
            "length": ORIG_LEN,
            "sha256": A["sha"],
            "parse_ok": True,
            "g1t_version": A["ver"],
            "textures": [{"index": t.index, "width": t.w, "height": t.h, "data_off": t.data_off, "payload_bytes": t.expected_size()} for t in A["textures"]],
            "slot_formula": "slot = page*1024 + row*32 + col",
        },
        "mapping": {
            "r4_char_map_equal": mapping["char_map"] == inp["r4m"]["char_map"],
            "r4_char_map_count": 3244,
            "ui_reuse": 1877,
            "ui_direct": 92,
            "ui_borrow": 21,
            "ui_new_carrier": 26,
            "ui_dst_nonascii": 2016,
            "ui_covered": 2016,
            "ui_fixed_dst_extra_chars": V["fixed_extra"],
            "unmapped": [],
            "ascii_fullwidth_union": 69,
            "ascii_fullwidth_ui": 55,
            "ascii_fullwidth_bns": 48,
            "ascii_overrides": {e["ui_char"]: e["alias_char"] for e in P["entries"] if e["kind"] == "ascii"},
            "glyph_restores": [
                {k: e[k] for k in ("kind", "ui_char", "original_glyph", "source_slot", "r4_wrong_glyph", "alias_char", "alias_slot", "ui_count")}
                for e in P["entries"]
            ],
            "pua_codes": sorted(inp["u"]["pua_dst"].keys()),
        },
        "sets": {
            "r4_protected": 2760,
            "r4_carriers": 625,
            "ui_extra_protected": P["ui_extra_prot"],
            "alias_slots": P["alias_slots"],
            "new_carrier_slots": sorted(P["newcar_slot_set"]),
            "protect_v2_frozen": 3407,
            "spare_v2_remaining": 301,
            "spare_v2_remaining_slots": P["spare_remain_slots"],
            "spare_v2_remaining_chars": P["spare_remain"],
            "root_scope": {"protect_v2_count": 3395, "spare_v2": 339, "new_carriers": 26, "aliases": 12, "remaining": 301},
        },
        "verify": ver,
        "ui_encoding": enc_info,
        "ui_new_strings": {"path": "work/r5/ui_new_strings.jsonl", "rows": 5914, "sha256": sha256_file(F_UI_STRINGS), "total_new_bytes": enc_info["total_new_bytes"]},
        "runtime_seconds": round(time.time() - t0, 2),
    }
    F_VERIFY.write_text(json.dumps(verify_out, ensure_ascii=False, indent=1), encoding="utf-8")
    # TSVs
    cols = ["target", "carrier", "slot", "cp932", "page", "row", "col", "mae", "max_error", "rmse", "mae_vs_r4_old_glyph", "ink_pixels_render", "ink_pixels_decoded", "decoded_max"]
    F_CARRIER_TSV.write_text("\n".join(["\t".join(cols)] + ["\t".join(str(r.get(k, "")) for k in cols) for r in ver["new_carriers"]["rows"]]) + "\n", encoding="utf-8")
    rcols = ["kind", "ui_char", "ui_count", "original_glyph", "orphan_r4_carrier_target", "source_slot", "alias_char", "alias_slot", "cp932", "restore_max_rgba_diff_vs_original"]
    F_RESTORE_TSV.write_text("\n".join(["\t".join(rcols)] + ["\t".join(str(r.get(k, "")) for k in rcols) for r in ver["aliases"]["rows"]]) + "\n", encoding="utf-8")
    log("[8/8] preview + report …")
    samples = build_preview(inp, V, P, A, ver, enc_info)
    write_report(inp, V, P, A, ver, enc_info, mapping, samples)
    # enrich verify with preview sample stats (small)
    verify_out["preview_samples"] = samples
    F_VERIFY.write_text(json.dumps(verify_out, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"[done] {time.time() - t0:.1f}s")
    log(f"  entry12_v2: {F_ENTRY12_V2}  sha256={A['sha']}")
    log(f"  mapping:    {F_MAP_V2}")
    log(f"  report:     {F_REPORT}")
    log(f"  preview:    {F_PREVIEW}")
    log(f"  ui strings: {F_UI_STRINGS}  sha256={sha256_file(F_UI_STRINGS)}")


if __name__ == "__main__":
    main()
