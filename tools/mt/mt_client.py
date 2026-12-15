#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Minimal TokenHub (OpenAI-compatible) client for hy-mt3-plus.

Security: reads the API key from env TOKENHUB_API_KEY or from the caller-supplied
file path; never prints the key. Do not commit keys or raw auth headers.
"""
import argparse, json, os, sys, time, urllib.request, urllib.error

DEFAULT_BASE = "https://tokenhub.tencentmaas.com/v1"
DEFAULT_MODEL = "hy-mt3-plus"
DEFAULT_KEY_FILE = None  # set TOKENHUB_KEY_FILE or TOKENHUB_API_KEY env


def load_key(path=None):
    if os.environ.get("TOKENHUB_API_KEY"):
        return os.environ["TOKENHUB_API_KEY"].strip()
    p = path or os.environ.get("TOKENHUB_KEY_FILE") or DEFAULT_KEY_FILE
    if not p:
        raise RuntimeError("Set TOKENHUB_API_KEY or TOKENHUB_KEY_FILE (do not hardcode keys)")
    with open(p, "r", encoding="utf-8") as f:
        k = f.read().strip()
    if not k:
        raise RuntimeError("empty API key")
    return k


def redact(s, key=""):
    if key and key in s:
        s = s.replace(key, "<REDACTED_KEY>")
    return s


def request_json(url, method="GET", payload=None, key=None, timeout=90):
    data = None
    headers = {"Accept": "application/json", "User-Agent": "sm3e-mt-eval/0.1"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            status = r.status
            hdrs = dict(r.headers)
    except urllib.error.HTTPError as e:
        raw = e.read()
        status = e.code
        hdrs = dict(e.headers or {})
    except Exception as e:
        return {"ok": False, "status": None, "error": redact(repr(e), key or ""), "elapsed": time.time() - t0}
    txt = raw.decode("utf-8", "replace")
    try:
        js = json.loads(txt)
    except Exception:
        js = None
    return {"ok": 200 <= status < 300, "status": status, "elapsed": round(time.time() - t0, 2),
            "json": js, "text": None if js is not None else redact(txt[:2000], key or ""),
            "headers": {k: v for k, v in hdrs.items() if k.lower() in ("x-request-id", "content-type", "retry-after")}}


def chat(messages, model=DEFAULT_MODEL, base=None, key_file=None, max_tokens=None,
         temperature=None, timeout=90, extra=None, key=None):
    base = (base or os.environ.get("TOKENHUB_BASE_URL") or DEFAULT_BASE).rstrip("/")
    key = key or load_key(key_file)
    payload = {"model": model, "messages": messages, "stream": False}
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    if temperature is not None:
        payload["temperature"] = temperature
    if extra:
        payload.update(extra)
    res = request_json(base + "/chat/completions", "POST", payload, key, timeout)
    res["key"] = key
    return res


def summarize(res, key=""):
    if res.get("json") is not None:
        js = res["json"]
        out = {"status": res["status"], "ok": res["ok"], "elapsed": res["elapsed"],
               "model": js.get("model"), "id": js.get("id"),
               "usage": js.get("usage"), "finish_reason": None,
               "content": None, "error": js.get("error"), "headers": res.get("headers")}
        ch = js.get("choices")
        if ch:
            out["finish_reason"] = ch[0].get("finish_reason")
            out["content"] = (ch[0].get("message") or {}).get("content")
        return out
    return {"status": res.get("status"), "ok": res.get("ok"), "elapsed": res.get("elapsed"),
            "error": res.get("error") or res.get("text"), "headers": res.get("headers")}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=None)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--text", default=None)
    ap.add_argument("--prompt", default=None)
    ap.add_argument("--max-tokens", type=int, default=None)
    ap.add_argument("--list-models", action="store_true")
    ap.add_argument("--raw", action="store_true")
    a = ap.parse_args()
    key = load_key()
    if a.list_models:
        res = request_json((a.base or DEFAULT_BASE).rstrip("/") + "/models", "GET", None, key)
        print(json.dumps(res, ensure_ascii=False, indent=1)[:6000])
        sys.exit(0)
    if a.prompt is not None:
        msgs = [{"role": "user", "content": a.prompt}]
    else:
        text = a.text or "こんにちは。戦国時代の物語へようこそ。"
        prompt = ("Translate the following text into Simplified Chinese. "
                  "Only output the translated result, without any additional explanation:\n" + text)
        msgs = [{"role": "user", "content": prompt}]
    res = chat(msgs, model=a.model, base=a.base, key=key, max_tokens=a.max_tokens)
    if a.raw:
        print(json.dumps({k: v for k, v in res.items() if k != "key"}, ensure_ascii=False, indent=1)[:8000])
    else:
        print(json.dumps(summarize(res), ensure_ascii=False, indent=1))
