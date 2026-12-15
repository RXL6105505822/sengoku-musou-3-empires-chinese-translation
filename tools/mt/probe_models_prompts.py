#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Probe model aliases and prompt variants for hy-mt3-plus."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mt_client as M

OUT = r"<SM3E_ROOT>\work\mt\probe_models_prompts.json"
key = M.load_key()
SAMPLE = "敵が領内に侵攻してきました！\nこの[PL][0256]を滅ぼす好機です！"

def one(tag, model, prompt, max_tokens=300, temperature=None):
    res = M.chat([{"role": "user", "content": prompt}], model=model, max_tokens=max_tokens,
                 temperature=temperature, key=key)
    s = M.summarize(res)
    return {"tag": tag, "model_requested": model, "model_returned": s.get("model"),
            "status": s.get("status"), "ok": s.get("ok"), "elapsed": s.get("elapsed"),
            "usage": s.get("usage"), "finish_reason": s.get("finish_reason"),
            "content": s.get("content"), "error": s.get("error")}

out = []
# 1) model aliases
for model in ["hy-mt3-plus", "hy-mt2-plus", "hy-mt2-pro", "hy-mt2-lite"]:
    prompt = ("Translate the following Japanese text into Simplified Chinese. "
              "Only output the translated result, without any additional explanation:\n" + SAMPLE)
    out.append(one("model:" + model, model, prompt))
    time.sleep(0.4)

# 2) prompt variants on hy-mt3-plus
variants = {
    "en_simplified": "Translate the following Japanese text into Simplified Chinese. Only output the translated result, without any additional explanation:\n" + SAMPLE,
    "zh_simplified": "将以下日文翻译为简体中文，只输出译文，不要额外解释：\n" + SAMPLE,
    "zh_plain": "把下面的日文翻译成中文：\n" + SAMPLE,
    "en_chinese": "Translate the following Japanese text into Chinese. Only output the translated result, without any additional explanation:\n" + SAMPLE,
    "zh_keep_tokens": "将以下日文翻译为简体中文。要求：保留所有方括号占位符（如[PL][0256]）、换行和标点格式；只输出译文，不要解释：\n" + SAMPLE,
}
for tag, prompt in variants.items():
    out.append(one("prompt:" + tag, "hy-mt3-plus", prompt))
    time.sleep(0.4)

# 3) batch formats
batch = ["敵が領内に侵攻してきました！", "この[PL][0256]を滅ぼす好機です！", "我こそが、天下無双のもののふなり！", "よろしいですか？", "戦国時代の物語へようこそ。"]
b1 = "将以下日文逐条翻译为简体中文；保持编号与占位符，每条一行，只输出译文，不要解释：\n" + "\n".join(f"{i+1}. {t}" for i, t in enumerate(batch))
out.append(one("batch:numbered", "hy-mt3-plus", b1))
b2 = "将以下 JSON 数组中的日文逐项翻译为简体中文；返回同长度 JSON 字符串数组，只输出 JSON，不要解释：\n" + json.dumps(batch, ensure_ascii=False)
out.append(one("batch:json", "hy-mt3-plus", b2))
sep = "\n<<<SEP>>>\n"
b3 = "将以下用 <<<SEP>>> 分隔的日文逐段翻译为简体中文；保留同样的 <<<SEP>>> 分隔符和占位符，只输出译文，不要解释：\n" + sep.join(batch)
out.append(one("batch:sep", "hy-mt3-plus", b3))

json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for r in out:
    print(r["tag"], "| status", r["status"], "| model", r["model_returned"], "| usage", r["usage"], "| err", str(r["error"])[:120])
print("saved", OUT)
