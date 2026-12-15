#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Production-style MT batch translator for SM3E BNS worklist (hy-mt3-plus).

Features: JSON-array batching, selective glossary injection, structural validation,
targeted retries, resume, usage ledger, budget guard. Does not print the API key.

Usage:
  python tools/mt/translate_worklist.py --worklist work/translation/bns_mt_worklist.jsonl \
      --out work/translation/bns_mt_translated.jsonl --limit 20
  python tools/mt/translate_worklist.py --dry-run
"""
import argparse, collections, json, math, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mt_client as M

ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
DEFAULT_WORKLIST = os.path.join(ROOT, "work", "translation", "bns_mt_worklist.jsonl")
DEFAULT_OUT = os.path.join(ROOT, "work", "translation", "bns_mt_translated.jsonl")
DEFAULT_SUM = os.path.join(ROOT, "work", "mt", "translate_summary.json")
DEFAULT_GLOSS = os.path.join(ROOT, "work", "translation", "glossary_pilot.json")
LEDGER = os.path.join(ROOT, "work", "mt", "usage_ledger.jsonl")
DEFAULT_BUDGET = 950_000

RE_TAG = re.compile(r"\[[^\[\]]{1,8}\]")
RE_PCT = re.compile(r"%[sd]")
RE_LEAD4 = re.compile(r"^[0-9]{4}")
RE_KANA = re.compile(r"[\u3040-\u30ff]")
KANA_ALLOW = set("・ー")

def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]

def load_glossary(p):
    if not p or not os.path.exists(p):
        return []
    g = json.load(open(p, encoding="utf-8"))
    if isinstance(g, dict):
        return [(k, v) for k, v in g.items()]
    return [(x["src"], x["dst"]) for x in g]

def select_glossary(gloss, items, max_terms=40):
    text = "\n".join(x.get("body") or x.get("src") or "" for x in items)
    hit = [(a, b) for a, b in gloss if a in text]
    # Prefer longer matches first; cap.
    hit.sort(key=lambda ab: -len(ab[0]))
    return hit[:max_terms]

def strip_fwspace(s):
    return s.replace("\u3000", "")

def build_prompt(items, gloss):
    arr = [strip_fwspace(x.get("body") or x.get("src") or "") for x in items]
    terms = ""
    if gloss:
        terms = "；术语表（日→中）：" + "；".join(f"{a}→{b}" for a, b in gloss)
    prompt = ("你是日译中游戏本地化译者。将以下 JSON 数组中的日文逐项翻译为简体中文。"
              "要求：1) 返回同长度、同顺序的 JSON 字符串数组，只输出 JSON，不要解释；"
              "2) 保留原文中出现的所有方括号占位符、%s/%d、换行符\\n、数字与标点；"
              "3) 严格禁止添加原文没有的方括号占位符、编号或标记；4) 人名/地名/专有名词按术语表统一；"
              "5) 必须完整翻译为简体中文，禁止照抄日文原文（专有名词/拟声词可保留必要汉字或音译）" + terms + "。输入：\n"
              + json.dumps(arr, ensure_ascii=False))
    return prompt, arr

def parse_arr(content, n):
    s = re.sub(r"^```(?:json)?\s*", "", (content or "").strip())
    s = re.sub(r"\s*```$", "", s)
    for cand in (s, content or ""):
        try:
            v = json.loads(cand)
            if isinstance(v, list) and len(v) == n and all(isinstance(x, str) for x in v):
                return v
        except Exception:
            pass
    m = re.search(r"\[.*\]", content or "", re.S)
    if m:
        try:
            v = json.loads(m.group(0))
            if isinstance(v, list) and len(v) == n and all(isinstance(x, str) for x in v):
                return v
        except Exception:
            pass
    return None

def validate(src, dst, keep_fw=False, newline_blocking=True):
    """Return (blocking issues, warnings)."""
    issues, warn = [], []
    if dst is None:
        return ["parse_failed"], []
    if not dst.strip():
        issues.append("empty")
    s_tags = RE_TAG.findall(src); d_tags = RE_TAG.findall(dst)
    if s_tags != d_tags:
        issues.append(f"tag:{len(s_tags)}->{len(d_tags)}")
    if RE_PCT.findall(src) != RE_PCT.findall(dst):
        issues.append("pct")
    if src.count("\n") != dst.count("\n"):
        msg = f"newline:{src.count(chr(10))}->{dst.count(chr(10))}"
        if newline_blocking:
            issues.append(msg)
        else:
            warn.append(msg.split(":")[0])
    # Only enforce leading ASCII 4-digit preservation when the source itself has ASCII leading digits.
    # (Full-width digit years like １５８２年 are naturally rendered as 1582年; not an error.)
    # Leading 4-digit placeholders (e.g. "0000時間") may legitimately move inside the
    # translated sentence; only require that the 4-digit token still appears.
    if RE_LEAD4.match(src) and not re.search(r"[0-9]{4}", dst):
        issues.append("lead4")
    if len(dst) > len(src) * 2.2 + 12:
        issues.append(f"too_long:{len(src)}->{len(dst)}")
    if keep_fw and src.count("\u3000") != dst.count("\u3000"):
        warn.append("fullwidth_space")
    kana = "".join(ch for ch in RE_KANA.findall(dst) if ch not in KANA_ALLOW)
    if kana:
        warn.append("has_kana")
    return issues, warn

def ledger_total(path):
    tot = 0
    if os.path.exists(path):
        for l in open(path, encoding="utf-8"):
            try:
                tot += int((json.loads(l).get("usage") or {}).get("total_tokens", 0) or 0)
            except Exception:
                pass
    return tot

def append_ledger(path, rec):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")

def make_batches(items, batch_chars, max_items=80):
    batches, cur, n = [], [], 0
    for it in items:
        c = len(strip_fwspace(it.get("body") or it.get("src") or ""))
        if cur and (n + c > batch_chars or len(cur) >= max_items):
            batches.append(cur); cur, n = [], 0
        cur.append(it); n += c
    if cur:
        batches.append(cur)
    return batches

def call_batch(batch, gloss, model, key, retry_note=""):
    prompt, arr = build_prompt(batch, gloss)
    if retry_note:
        prompt += "\n" + retry_note
    total_chars = sum(len(a) for a in arr)
    max_tokens = min(3000, max(300, int(total_chars * 1.6) + 250))
    s = None
    for attempt in range(5):
        res = M.chat([{"role": "user", "content": prompt}], model=model, max_tokens=max_tokens,
                     temperature=0.1, key=key, timeout=240)
        s = M.summarize(res)
        st = s.get("status")
        if st == 200:
            return s, total_chars
        if st in (429, 500, 502, 503, 504, None):
            time.sleep(2 * (attempt + 1))
            continue
        return s, total_chars
    return s, total_chars

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--worklist", default=DEFAULT_WORKLIST)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--summary", default=DEFAULT_SUM)
    ap.add_argument("--glossary", default=DEFAULT_GLOSS)
    ap.add_argument("--model", default="hy-mt3-plus")
    ap.add_argument("--batch-chars", type=int, default=2000)
    ap.add_argument("--max-items", type=int, default=80)
    ap.add_argument("--retries", type=int, default=2)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--budget", type=int, default=DEFAULT_BUDGET)
    ap.add_argument("--ledger", default=LEDGER)
    ap.add_argument("--keep-fw", action="store_true")
    ap.add_argument("--newline-warning", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    items = load_jsonl(a.worklist)
    if a.limit:
        items = items[:a.limit]
    gloss_all = load_glossary(a.glossary)
    batches = make_batches(items, a.batch_chars, a.max_items)
    chars = sum(len(strip_fwspace(x.get("body") or x.get("src") or "")) for x in items)
    # Calibrated: prompt = 215 + 0.987*C, completion = 7 + 0.694*C => 222 + 1.681*C per batch.
    est = int(chars * 1.681 + len(batches) * 222)
    print(f"items={len(items)} chars={chars} batches={len(batches)} est_tokens={est} model={a.model}")
    if a.dry_run:
        print("dry-run; no API call")
        return

    # resume: load existing valid results
    done = {}
    if os.path.exists(a.out):
        for r in load_jsonl(a.out):
            if r.get("dst") and not r.get("blocking_issues"):
                done[r["id"]] = r
    todo = [x for x in items if x["id"] not in done]
    print(f"resume: already_done={len(done)} todo={len(todo)}")
    key = M.load_key()
    used_start = ledger_total(a.ledger)
    used_now = used_start
    results = list(done.values())
    calls = 0; stop_reason = "done"
    out_lock = open(a.out, "a", encoding="utf-8") if done else open(a.out, "w", encoding="utf-8")
    def save_result(rec):
        out_lock.write(json.dumps(rec, ensure_ascii=False) + "\n"); out_lock.flush()

    for bi, batch in enumerate(make_batches(todo, a.batch_chars, a.max_items)):
        if used_now >= a.budget:
            stop_reason = f"budget:{used_now}>={a.budget}"; break
        # per-batch state
        pending = list(batch)
        final = {}
        for attempt in range(0, a.retries + 1):
            if not pending:
                break
            if used_now >= a.budget:
                stop_reason = f"budget:{used_now}>={a.budget}"; break
            # On retries, split the pending set into smaller chunks so that one bad item
            # cannot poison an entire batch's JSON output.
            chunks = [pending]
            if attempt > 0 and len(pending) > 6:
                k = max(4, len(pending) // (2 ** attempt))
                chunks = [pending[i:i + k] for i in range(0, len(pending), k)]
            new_pending = []
            for chunk in chunks:
                if used_now >= a.budget:
                    stop_reason = f"budget:{used_now}>={a.budget}"; break
                gloss = select_glossary(gloss_all, chunk, max_terms=40 if attempt == 0 else 60)
                note = ""
                if attempt == 1:
                    note = "注意：上次输出未通过结构校验；必须保留方括号占位符、%s/%d、换行符和数字，禁止添加原文没有的方括号。"
                elif attempt >= 2:
                    note = "这是最后一次重试：务必按 JSON 字符串数组返回，严格保留所有占位符、换行符和数字，只输出 JSON。"
                s, in_chars = call_batch(chunk, gloss, a.model, key, note)
                calls += 1
                usage = s.get("usage") or {}
                used_now += int(usage.get("total_tokens", 0) or 0)
                rec = {"ts": time.time(), "stage": "translate", "model": a.model, "batch": bi, "attempt": attempt,
                       "n": len(chunk), "in_chars": in_chars, "status": s.get("status"),
                       "usage": usage, "request_id": s.get("id"), "elapsed": s.get("elapsed")}
                append_ledger(a.ledger, rec)
                arr = parse_arr(s.get("content"), len(chunk))
                for i, it in enumerate(chunk):
                    src = strip_fwspace(it.get("body") or it.get("src") or "")
                    dst = arr[i] if arr is not None else None
                    issues, warn = validate(src, dst, keep_fw=a.keep_fw, newline_blocking=not a.newline_warning)
                    if issues and attempt < a.retries:
                        new_pending.append(it); continue
                    final[it["id"]] = {"id": it["id"], "category": it.get("category"), "src": it.get("body") or it.get("src"),
                                       "src_norm": src, "dst": dst, "blocking_issues": issues, "warnings": warn,
                                       "attempts": attempt + 1, "model": a.model,
                                       "request_id": s.get("id"), "usage_batch": usage,
                                       "batch_n": len(chunk), "in_chars_batch": in_chars, "http_attempts": 1}
                    save_result(final[it["id"]])
            pending = new_pending
        if pending and stop_reason == "done":
            # leftover after retries: record as needs_review (shouldn't happen since last attempt records)
            for it in pending:
                final[it["id"]] = {"id": it["id"], "category": it.get("category"), "src": it.get("body") or it.get("src"),
                                   "src_norm": strip_fwspace(it.get("body") or it.get("src") or ""), "dst": None,
                                   "blocking_issues": ["exhausted"], "warnings": [], "attempts": a.retries + 1,
                                   "model": a.model}
                save_result(final[it["id"]])
        results.extend(final.values())
        print(f"batch {bi+1}/{len(make_batches(todo, a.batch_chars, a.max_items))}: done={len(final)}/{len(batch)} used={used_now}")
    out_lock.close()
    # summary
    ok = [r for r in results if r.get("dst") and not r.get("blocking_issues")]
    bad = [r for r in results if r.get("blocking_issues")]
    warn = [r for r in results if r.get("warnings")]
    summary = {"model": a.model, "worklist": a.worklist, "items_total": len(items), "batches_total": len(batches),
               "resume_done": len(done), "processed": len(results), "ok": len(ok), "needs_review": len(bad),
               "warnings": len(warn), "calls": calls, "tokens_start": used_start, "tokens_end": used_now,
               "tokens_this_run": used_now - used_start, "budget": a.budget, "stop_reason": stop_reason,
               "issue_counter": dict(collections.Counter(i.split(":")[0] for r in results for i in (r.get("blocking_issues") or []))),
               "warning_counter": dict(collections.Counter(w for r in results for w in (r.get("warnings") or []))),
               "criteria": "blocking: tag set, %s/%d order, newline count, lead4, empty, too_long, parse; warnings: has_kana, fullwidth_space (if keep-fw)"}
    json.dump(summary, open(a.summary, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
