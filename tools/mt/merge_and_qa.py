#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Merge all R3 translation outputs, build formal UI translations, compute QA stats."""
import collections, json, os, random, re, sys, time
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import translate_worklist as T
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
TR = os.path.join(ROOT, "work", "translation")
TRANS = os.path.join(TR, "translations")
QA = os.path.join(TR, "qa"); os.makedirs(QA, exist_ok=True)
OUT_SUM = os.path.join(ROOT, "work", "mt", "r3_translation_summary.json")
LEDGERS = {
    "pro": ["usage_ledger_pro.jsonl", "usage_ledger_pro2.jsonl", "usage_ledger_pro3.jsonl", "usage_ledger_pro4.jsonl", "usage_ledger_pro5.jsonl", "usage_ledger_pro_a.jsonl", "usage_ledger_pro_b.jsonl", "usage_ledger_fix1.jsonl", "usage_ledger_fix2.jsonl", "usage_ledger_ruby.jsonl"],
    "plus": ["usage_ledger_plus.jsonl", "usage_ledger_plus2.jsonl", "usage_ledger_plus3.jsonl", "usage_ledger_plus4.jsonl", "usage_ledger_ui.jsonl", "usage_ledger_ui2.jsonl", "usage_ledger_ui_a.jsonl", "usage_ledger_ui_b.jsonl"],
    "lite_failed": ["usage_ledger_lite.jsonl"],
    "master_tests": ["usage_ledger.jsonl", "usage_ledger_sep_test.jsonl"],
}
# Ordered outputs: base first, later/retry ones override if they have a valid dst.
FILES = ["pro.jsonl", "pro2.jsonl", "pro3.jsonl", "pro4.jsonl", "pro_a.jsonl", "pro_b.jsonl",
         "plus.jsonl", "plus2.jsonl", "plus3.jsonl", "plus4.jsonl", "ui_formal.jsonl", "ui_a.jsonl", "ui_b.jsonl",
         "ruby_base.jsonl", "fix1.jsonl", "fix2.jsonl"]

def load_jsonl(p):
    if not os.path.exists(p): return []
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]

def main():
    by_id = {}
    all_rows = []
    per_file = {}
    for fn in FILES:
        rs = load_jsonl(os.path.join(TRANS, fn))
        per_file[fn] = len(rs)
        for r in rs:
            r["_file"] = fn
            if r.get("category") == "ui":
                r["_group"] = "ui_coarse"
            elif r.get("category") == "ui_formal":
                r["_group"] = "ui_formal_out"
            elif r.get("category") == "ruby_text":
                r["_group"] = "ruby"
            else:
                r["_group"] = "bns"
            all_rows.append(r)
            rid = r.get("id")
            old = by_id.get(rid)
            if old is None:
                by_id[rid] = r
            else:
                old_ok = bool(old.get("dst")) and not old.get("blocking_issues")
                new_ok = bool(r.get("dst")) and not r.get("blocking_issues")
                if new_ok and not old_ok:
                    by_id[rid] = r
                elif new_ok and old_ok:
                    # later file (retry) wins
                    by_id[rid] = r
    bns_rows = [r for r in by_id.values() if r["_group"] in ("bns", "ruby")]
    coarse_ui = [r for r in by_id.values() if r["_group"] == "ui_coarse"]
    manual = {r["id"]: r for r in load_jsonl(os.path.join(TR, "manual_fixes.jsonl"))}
    REPS = [("中入り", "迂回突袭"), ("中入り战术", "迂回突袭战术"), ("中入战术", "迂回突袭战术"),
            ("中入れ", "迂回突袭"), ("中国大返し", "中国大返还"), ("砥石崩れ", "砥石崩"),
            ("大ふへんもの", "大不凡之物"), ("退き弾正", "退弹正")]
    def apply_manual_and_revalidate(rows, id_key, src_key, text_key=None):
        for r in rows:
            rid = r.get(id_key)
            if rid in manual:
                r["dst"] = manual[rid]["dst"]; r["_manual"] = True
            if r.get("dst"):
                for a, b in REPS:
                    r["dst"] = r["dst"].replace(a, b)
                r["dst"] = re.sub(r"中国大返(?!还)", "中国大返还", r["dst"])
                src = r.get(src_key) or (r.get(text_key) if text_key else "") or ""
                iss, warn = T.validate(src, r["dst"], keep_fw=False, newline_blocking=False)
                r["blocking_issues"] = iss
                r["warnings"] = warn
            else:
                r["blocking_issues"] = r.get("blocking_issues") or ["no_translation"]
    apply_manual_and_revalidate(bns_rows, "id", "src_norm")

    # ---- formal UI translations ----
    inv = load_jsonl(os.path.join(ROOT, "work", "ui", "eboot_ui_inventory.jsonl"))
    ftrans = [x for x in inv if x.get("translatable")]
    reuse = {r["text"]: r["dst"] for r in load_jsonl(os.path.join(TR, "splits", "ui_formal_reuse.jsonl"))}
    fout = {}
    for fn in ("ui_formal.jsonl", "ui_a.jsonl", "ui_b.jsonl", "fix1.jsonl", "fix2.jsonl"):
        for r in load_jsonl(os.path.join(TRANS, fn)):
            if r.get("dst") and not r.get("blocking_issues"):
                fout[r["id"]] = r
            else:
                fout.setdefault(r["id"], r)
    # map canonical ids from remaining worklist + dup ids
    rem = load_jsonl(os.path.join(TR, "splits", "ui_formal_remaining.jsonl"))
    canon_to_rows = {x["id"]: [x["id"]] + (x.get("dup_ids") or []) for x in rem}
    # map by text from output as a fallback
    out_by_text = {}
    for r in fout.values():
        if r.get("dst") and not r.get("blocking_issues"):
            out_by_text.setdefault(r.get("src"), r)
    ui_final = []
    for x in ftrans:
        t = x["text"]; dst = None; src = None; issues = []; warn = []
        if t in reuse:
            dst = reuse[t]; src = "reuse"
        elif t in out_by_text:
            rr = out_by_text[t]; dst = rr["dst"]; src = "ui_formal"; issues = rr.get("blocking_issues") or []; warn = rr.get("warnings") or []
        else:
            # try canonical id mapping
            for cid, ids in canon_to_rows.items():
                if x["id"] in ids:
                    rr = fout.get(cid)
                    if rr and rr.get("dst"):
                        dst = rr["dst"]; src = "ui_formal"; issues = rr.get("blocking_issues") or []; warn = rr.get("warnings") or []
                    break
        ui_final.append({"id": x["id"], "offset": x.get("offset"), "text": t, "dst": dst, "class": x.get("class"),
                         "subclass": x.get("subclass"), "source": src, "blocking_issues": issues, "warnings": warn})
    apply_manual_and_revalidate(ui_final, "id", "text")
    with open(os.path.join(TRANS, "ui_formal_translated.jsonl"), "w", encoding="utf-8") as f:
        for r in ui_final: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    ui_ok = [r for r in ui_final if r.get("dst") and not r.get("blocking_issues")]
    ui_bad = [r for r in ui_final if not (r.get("dst") and not r.get("blocking_issues"))]

    # ---- usage ----
    usage = {}
    for name, files in LEDGERS.items():
        u = collections.Counter(); calls = 0
        for fn in files:
            for r in load_jsonl(os.path.join(ROOT, "work", "mt", fn)):
                calls += 1
                uu = r.get("usage") or {}
                for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
                    u[k] += int(uu.get(k, 0) or 0)
        usage[name] = {"calls": calls, "prompt": u["prompt_tokens"], "completion": u["completion_tokens"], "total": u["total_tokens"]}

    # ---- merge BNS output ----
    with open(os.path.join(TRANS, "bns_translated.jsonl"), "w", encoding="utf-8") as f:
        for r in bns_rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    # coarse UI kept for reference (not final)
    with open(os.path.join(TRANS, "ui_coarse_translated.jsonl"), "w", encoding="utf-8") as f:
        for r in coarse_ui: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    all_final = bns_rows + ui_final
    with open(os.path.join(TRANS, "all_translated.jsonl"), "w", encoding="utf-8") as f:
        for r in all_final: f.write(json.dumps(r, ensure_ascii=False) + "\n")

    def stats(rs, chars_src_key="src", chars_dst_key="dst"):
        def get_src(r): return r.get("src_norm") or r.get("src") or r.get("text") or ""
        def get_dst(r): return r.get("dst") or ""
        return {"items": len(rs), "ok": sum(1 for r in rs if not r.get("blocking_issues") and get_dst(r)),
                "needs_review": sum(1 for r in rs if r.get("blocking_issues") or not get_dst(r)),
                "warnings": sum(1 for r in rs if r.get("warnings")),
                "chars_src": sum(len(get_src(r)) for r in rs), "chars_dst": sum(len(get_dst(r)) for r in rs),
                "by_category": dict(collections.Counter(r.get("category") or r.get("class") for r in rs))}
    bns_ok = [r for r in bns_rows if r.get("dst") and not r.get("blocking_issues")]
    bns_bad = [r for r in bns_rows if not (r.get("dst") and not r.get("blocking_issues"))]
    issue_counter = collections.Counter(i.split(":")[0] for r in bns_rows + ui_final for i in (r.get("blocking_issues") or []))
    warn_counter = collections.Counter(w for r in bns_rows + ui_final for w in (r.get("warnings") or []))

    # ---- QA samples ----
    rng = random.Random(20261215)
    def make_samples(rows, title, path, per_cat=4):
        bycat = collections.defaultdict(list)
        for r in rows:
            if r.get("dst") and not r.get("blocking_issues"):
                bycat[r.get("category") or r.get("class")].append(r)
        lines = [f"# {title}", "", f"- ok 条目：{sum(len(v) for v in bycat.values())}；类别：{len(bycat)}", ""]
        for cat in sorted(bycat):
            pool = bycat[cat]
            if len(pool) > per_cat:
                pool = sorted(pool, key=lambda r: (len(r.get("src") or r.get("text") or ""), r.get("id")))
                idx = [0, len(pool)//4, len(pool)//2, 3*len(pool)//4]
                pick = [pool[i] for i in sorted(set(idx))]
            else:
                pick = pool
            lines += [f"## {cat}", ""]
            for r in pick:
                s = r.get("src") or r.get("text") or ""
                t = r.get("dst") or ""
                lines += [f"- 原文：`{s.replace(chr(10), ' / ')}`", f"  - 译文：`{t.replace(chr(10), ' / ')}`"]
            lines += [""]
        open(path, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    make_samples(bns_rows, "R3 BNS 翻译 QA 抽样（MT 初译，未逐条精校）", os.path.join(QA, "qa_samples_bns.md"), 4)
    make_samples(ui_final, "R3 正式 UI 翻译 QA 抽样", os.path.join(QA, "qa_samples_ui.md"), 4)
    nl = ["# 需复核/重试条目（blocking/无译文）", ""]
    for r in sorted(bns_bad, key=lambda r: (r.get("category") or "", r.get("id") or ""))[:600]:
        nl += [f"- `{r.get('id')}` [{r.get('category')}] {r.get('blocking_issues')}",
               f"  - 源：`{((r.get('src') or r.get('src_norm') or '')[:200]).replace(chr(10), ' / ')}`",
               f"  - 译：`{((r.get('dst') or '')[:200]).replace(chr(10), ' / ')}`"]
    if ui_bad:
        nl += ["", "## UI 未完成/需复核", ""]
        for r in ui_bad[:100]:
            nl += [f"- `{r.get('id')}` [{r.get('class')}] `{(r.get('text') or '')[:100]}` dst={r.get('dst')} issues={r.get('blocking_issues')}"]
    open(os.path.join(QA, "needs_review.md"), "w", encoding="utf-8").write("\n".join(nl) + "\n")

    summary = {"time": time.time(), "bns": stats(bns_rows), "ui_formal": stats(ui_final), "coarse_ui": stats(coarse_ui),
               "ui_reuse_rows": len(reuse), "issue_counter": dict(issue_counter), "warning_counter": dict(warn_counter),
               "usage": usage, "per_file": per_file,
               "totals": {"bns_ok": len(bns_ok), "bns_bad": len(bns_bad), "ui_ok": len(ui_ok), "ui_bad": len(ui_bad)}}
    json.dump(summary, open(OUT_SUM, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("BNS merged:", len(bns_rows), "ok", len(bns_ok), "bad", len(bns_bad))
    print("UI formal:", len(ui_final), "ok", len(ui_ok), "bad", len(ui_bad), "reuse", len(reuse))
    print("issues:", dict(issue_counter), "warnings:", dict(warn_counter))
    print("usage:", json.dumps(usage, ensure_ascii=False))
    print("summary:", OUT_SUM)

if __name__ == "__main__":
    main()
