#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Post-processing for the BNS text inventory:
  - routing analysis (clean / simple tag-stripped / complex inline)
  - translation load estimate (excluding voice-cue table & pure dummy strings)
  - entry map CSV (all 2002 entries with type + extracted text count)
Usage: python bns_stats.py <inventory_dir> <bns_path>
"""
import sys, os, json, re, csv, collections

RE_SPK = re.compile(r"^\[[0-9]{4}\]")
RE_VOICE_END = re.compile(r"＠(?:[0-9]+|DummyVoice)$")
RE_ANY_TAG = re.compile(r"\[[^\[\]]{1,8}\]")
RE_RUBY = re.compile(r"#[^#\n]{1,20}#")
RE_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

NON_TRANSLATE_CATS = {"voice_cue_table"}
SYS_CATS = {"weapon_script", "reward_script", "weapon_names_inline",
            "reward_items_inline", "mission_rule_messages",
            "stage_rules_inline", "battle_system_messages"}


def routing(t):
    if t == "":
        return "empty"
    body = t
    simple = False
    if RE_SPK.match(body):
        body = RE_SPK.sub("", body, count=1)
        simple = True
    while body.startswith("\r"):
        body = body[1:]
        simple = True
    if RE_VOICE_END.search(body):
        body = RE_VOICE_END.sub("", body, count=1)
        simple = True
    body = body.rstrip("\r")
    if RE_CTRL.search(body) or RE_RUBY.search(body) or body.count("#") >= 2 or RE_ANY_TAG.search(body):
        return "complex_inline"
    return "simple_stripped" if simple else "clean"


def is_dummy(t):
    return ("ＤＵＭＭＹ" in t) or ("DummyVoice" in t) or t in ("ＭＭＥＳ００",)


def bucket(rs):
    c = collections.Counter(); ch = collections.Counter(); u = set()
    for r in rs:
        k = routing(r["text"]); c[k] += 1; ch[k] += r["char_len"]; u.add(r["text"])
    return {"strings": len(rs), "unique": len(u),
            "chars": sum(r["char_len"] for r in rs),
            "unique_chars": sum(len(x) for x in u),
            "by_routing": dict(c), "routing_chars": dict(ch)}


# entry types by index range (manually consolidated from magic probes)
def entry_type(i, head):
    if head[:4] == b"G1TG": return "G1TG_texture"
    if head[:4] == b"LZP2": return "LZP2_compressed"
    if head[:4] == b"RIFF": return "RIFF_wave"
    if head[:4] == b"@CSP": return "CSP"
    if head[:4] == b"WBH_": return "WBH_audio_bank"
    if i == 0: return "u16_table"
    if i == 1: return "small_table"
    if i == 4: return "small_table"
    if i == 5: return "text:chapter_intro"
    if i == 8: return "text:character_quotes"
    if i == 9: return "text:character_bio"
    if i == 10: return "text:battlefield_lore"
    if i == 1045: return "text:battle_system+quotes_b"
    if i == 1046: return "text:voice_cue_table"
    if i == 1047: return "text:battle_situation_quotes"
    if i == 1048: return "text:character_banter"
    if 1050 <= i <= 1058 and i != 1055: return "script:mission_rule"
    if i == 1055 or 1059 <= i <= 1113: return "script:stage_script"
    if 1055 <= i <= 1314: return "binary:stage_data"
    if 1315 <= i <= 1358: return "script:weapon_acquire"
    if 1359 <= i <= 1435: return "script:reward"
    if i == 1049: return "binary:stage_data"
    if 1466 <= i <= 1494: return "text:ruby"
    if 1436 <= i <= 1465: return "binary:asset"
    if 1495 <= i <= 1593: return "binary:asset"
    if 1594 <= i <= 2001: return "text:event_script"
    if 13 <= i <= 815: return "LZP2_compressed"
    if 816 <= i <= 846: return "binary:asset"
    if 846 <= i <= 874: return "H0002_asset"
    if 875 <= i <= 961: return "binary:asset"
    if 962 <= i <= 990: return "H0002_asset"
    if 991 <= i <= 1019: return "G1TG_texture"
    if 1020 <= i <= 1044: return "binary:asset"
    return "binary:other"


def main():
    inv_dir = sys.argv[1]
    bns = sys.argv[2]
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import bns_text as B
    toc = B.parse_toc(bns)
    recs = [json.loads(x) for x in open(os.path.join(inv_dir, "text_inventory.jsonl"), encoding="utf-8")]
    nonempty = [r for r in recs if r["text"]]
    byentry = collections.defaultdict(list)
    for r in nonempty:
        byentry[r["entry"]].append(r)

    # ---- routing + load
    allx = [r for r in nonempty if r["category"] not in NON_TRANSLATE_CATS]
    dummy = [r for r in allx if is_dummy(r["text"])]
    real = [r for r in allx if not is_dummy(r["text"])]
    sysreal = [r for r in real if r["category"] in SYS_CATS]
    narrative = [r for r in real if r["category"] not in SYS_CATS]
    catstats = {}
    for cat in sorted(set(r["category"] for r in nonempty)):
        rr = [r for r in real if r["category"] == cat]
        if rr:
            catstats[cat] = bucket(rr)
    out = {
        "nonempty_total": {"strings": len(nonempty), "chars": sum(r["char_len"] for r in nonempty)},
        "excl_voice_cue_table": {"strings": len(allx), "chars": sum(r["char_len"] for r in allx)},
        "dummy_only_excl_cue": {"strings": len(dummy), "chars": sum(r["char_len"] for r in dummy),
                                "unique": len(set(r["text"] for r in dummy))},
        "real_translatable": bucket(real),
        "real_narrative_lore_dialogue": bucket(narrative),
        "real_system_reward_weapon": bucket(sysreal),
        "per_category_real": catstats,
        "notes": {
            "routing": {
                "clean": "no tags/voice/control/ruby at all -> direct MT/human",
                "simple_stripped": "only leading [NNNN] speaker id and/or trailing ＠voiceID / leading \\r -> strip via regex, body plain -> MT-friendly",
                "complex_inline": "contains inline [AG]/[DC]/[DE]/[FS]/[PL]/[SD]/[WL]/[NNNN] tokens, \\x0c\\x10 control bytes, or #reading#kanji# ruby markup -> LLM/human + placeholder preservation",
            },
            "dummy_only": "strings that are only 'ＤＵＭＭＹ' / '＠DummyVoice' placeholders; keep unchanged.",
            "system_categories": sorted(SYS_CATS),
        },
    }
    with open(os.path.join(inv_dir, "routing_analysis.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    # ---- entry map
    with open(os.path.join(inv_dir, "entry_map.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["index", "block_offset", "offset", "size", "end", "type", "text_strings", "categories"])
        for e in toc["entries"]:
            i = e["index"]
            with open(bns, "rb") as fh:
                fh.seek(e["offset"])
                head = fh.read(8) if e["size"] else b""
            cats = sorted(set(r["category"] for r in byentry.get(i, [])))
            w.writerow([i, e["block_offset"], e["offset"], e["size"], e["end"],
                        entry_type(i, head), len(byentry.get(i, [])), "|".join(cats)])
    print("wrote routing_analysis.json and entry_map.csv")
    print(json.dumps({k: out[k] for k in ("real_translatable", "real_narrative_lore_dialogue",
                                          "real_system_reward_weapon", "dummy_only_excl_cue")},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
