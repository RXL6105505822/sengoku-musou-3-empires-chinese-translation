#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Separator-format MT translator (fallback for long/many-item batches where JSON breaks).

Segments are joined with <<<SEP>>>; model must output translated segments separated by the
same marker. Robust for event scripts / multiline text. Same validation/resume/ledger/budget
semantics as translate_worklist.py.
"""
import argparse, collections, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mt_client as M
import translate_worklist as T

ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
SEP = "\n<<<SEP>>>\n"

def build_prompt(items, gloss):
    arr = [T.strip_fwspace(x.get("body") or x.get("src") or "") for x in items]
    terms = ""
    if gloss:
        terms = "；术语表（日→中）：" + "；".join(f"{a}→{b}" for a, b in gloss)
    prompt = ("你是日译中游戏本地化译者。将以下用 <<<SEP>>> 分隔的日文逐段翻译为简体中文。"
              "要求：1) 只输出译文；段与段之间必须保留完全相同的 <<<SEP>>> 分隔符（数量与顺序一致），不要解释；"
              "2) 保留原文中的换行、方括号占位符、%s/%d、数字与标点；3) 不要添加原文没有的方括号占位符、编号或标记；"
              "4) 人名/地名/专有名词按术语表统一" + terms + "。输入：\n" + SEP.join(arr))
    return prompt, arr

def parse_sep(content, n):
    c = (content or "").strip()
    for pat in (r"\s*<<<SEP>>>\s*", r"<<<SEP>>>"):
        parts = re.split(pat, c)
        if len(parts) == n:
            return [p.strip("\n") for p in parts]
    return None

def make_batches(items, batch_chars, max_items):
    batches, cur, n = [], [], 0
    for it in items:
        c = len(T.strip_fwspace(it.get("body") or it.get("src") or ""))
        if cur and (n + c > batch_chars or len(cur) >= max_items):
            batches.append(cur); cur, n = [], 0
        cur.append(it); n += c
    if cur: batches.append(cur)
    return batches

def call_batch(batch, gloss, model, key, retry_note="", batch_chars=1500):
    prompt, arr = build_prompt(batch, gloss)
    if retry_note: prompt += "\n" + retry_note
    total_chars = sum(len(a) for a in arr)
    max_tokens = min(3000, max(300, int(total_chars * 1.65) + 250))
    s = None
    for attempt in range(5):
        res = M.chat([{"role": "user", "content": prompt}], model=model, max_tokens=max_tokens,
                     temperature=0.1, key=key, timeout=240)
        s = M.summarize(res)
        st = s.get("status")
        if st == 200: return s, total_chars
        if st in (429, 500, 502, 503, 504, None):
            time.sleep(2 * (attempt + 1)); continue
        return s, total_chars
    return s, total_chars

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--worklist", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--summary", required=True)
    ap.add_argument("--glossary", default=os.path.join(ROOT, "work", "translation", "glossary_r3.json"))
    ap.add_argument("--model", default="hy-mt2-pro")
    ap.add_argument("--batch-chars", type=int, default=1500)
    ap.add_argument("--max-items", type=int, default=40)
    ap.add_argument("--retries", type=int, default=2)
    ap.add_argument("--budget", type=int, default=900000)
    ap.add_argument("--ledger", required=True)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    items = T.load_jsonl(a.worklist)
    if a.limit: items = items[:a.limit]
    gloss_all = T.load_glossary(a.glossary)
    chars = sum(len(T.strip_fwspace(x.get("body") or x.get("src") or "")) for x in items)
    est_batches = len(make_batches(items, a.batch_chars, a.max_items))
    print(f"items={len(items)} chars={chars} batches~{est_batches} est_tokens={int(chars*1.681+est_batches*222)} model={a.model}")
    done = {}
    if os.path.exists(a.out):
        for r in T.load_jsonl(a.out):
            if r.get("dst") and not r.get("blocking_issues"):
                done[r["id"]] = r
    todo = [x for x in items if x["id"] not in done]
    print(f"resume: done={len(done)} todo={len(todo)}")
    key = M.load_key()
    used_now = T.ledger_total(a.ledger)
    used_start = used_now
    out_lock = open(a.out, "a", encoding="utf-8") if done else open(a.out, "w", encoding="utf-8")
    calls = 0; stop_reason = "done"
    def save(rec):
        out_lock.write(json.dumps(rec, ensure_ascii=False) + "\n"); out_lock.flush()
    batches = make_batches(todo, a.batch_chars, a.max_items)
    for bi, batch in enumerate(batches):
        if used_now >= a.budget:
            stop_reason = f"budget:{used_now}>={a.budget}"; break
        pending = list(batch)
        final = {}
        for attempt in range(a.retries + 1):
            if not pending: break
            if used_now >= a.budget:
                stop_reason = f"budget:{used_now}>={a.budget}"; break
            # progressively smaller batches on retry
            chunks = [pending]
            if attempt > 0 and len(pending) > 8:
                k = max(4, len(pending) // (2 ** attempt))
                chunks = [pending[i:i+k] for i in range(0, len(pending), k)]
            new_pending = []
            for chunk in chunks:
                if used_now >= a.budget:
                    stop_reason = f"budget:{used_now}>={a.budget}"; break
                gloss = T.select_glossary(gloss_all, chunk, max_terms=40)
                note = ""
                if attempt == 1:
                    note = "注意：上次输出分隔符数量/格式不符；必须严格保留与输入相同数量的 <<<SEP>>>，只输出译文和分隔符。"
                elif attempt >= 2:
                    note = "最后一次重试：严格按段翻译，段间只放 <<<SEP>>>，保留换行、方括号占位符和数字，不要解释。"
                s, in_chars = call_batch(chunk, gloss, a.model, key, note)
                calls += 1
                usage = s.get("usage") or {}
                used_now += int(usage.get("total_tokens", 0) or 0)
                rec = {"ts": time.time(), "stage": "translate_sep", "model": a.model, "batch": bi, "attempt": attempt,
                       "n": len(chunk), "in_chars": in_chars, "status": s.get("status"), "usage": usage,
                       "request_id": s.get("id"), "elapsed": s.get("elapsed")}
                T.append_ledger(a.ledger, rec)
                arr = parse_sep(s.get("content"), len(chunk))
                for i, it in enumerate(chunk):
                    src = T.strip_fwspace(it.get("body") or it.get("src") or "")
                    dst = arr[i] if arr is not None else None
                    issues, warn = T.validate(src, dst, keep_fw=False)
                    if issues and attempt < a.retries:
                        new_pending.append(it); continue
                    final[it["id"]] = {"id": it["id"], "category": it.get("category"), "src": it.get("body") or it.get("src"),
                                       "src_norm": src, "dst": dst, "blocking_issues": issues, "warnings": warn,
                                       "attempts": attempt + 1, "model": a.model, "request_id": s.get("id"),
                                       "usage_batch": usage, "batch_n": len(chunk), "in_chars_batch": in_chars, "format": "sep"}
                    save(final[it["id"]])
            pending = new_pending
        if stop_reason != "done": break
        print(f"batch {bi+1}/{len(batches)}: done={len(final)}/{len(batch)} used={used_now}")
    out_lock.close()
    ok = [r for r in final.values() if r.get("dst") and not r.get("blocking_issues")] if batches else []
    summary = {"model": a.model, "worklist": a.worklist, "format": "sep", "items_total": len(items),
               "batches_total": len(batches), "resume_done": len(done), "calls": calls,
               "tokens_start": used_start, "tokens_end": used_now, "tokens_this_run": used_now - used_start,
               "budget": a.budget, "stop_reason": stop_reason}
    # aggregate from file (resume-safe)
    allr = T.load_jsonl(a.out)
    summary.update({"processed_ok": sum(1 for r in allr if r.get("dst") and not r.get("blocking_issues")),
                    "needs_review": sum(1 for r in allr if r.get("blocking_issues")),
                    "warnings": sum(1 for r in allr if r.get("warnings")),
                    "issue_counter": dict(collections.Counter(i.split(":")[0] for r in allr for i in (r.get("blocking_issues") or []))),
                    "warning_counter": dict(collections.Counter(w for r in allr for w in (r.get("warnings") or [])))})
    json.dump(summary, open(a.summary, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
