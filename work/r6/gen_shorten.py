# -*- coding: utf-8 -*-
"""Generate tiered shortened candidates for 349 unfit rows; report and save."""
import json, sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shorten_lib import try_fit, enc_dst, ROOT
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from try_shorten import PHRASES, phrase_reduce, punct_reduce, END_PARTICLES

def tiers(old, new, budget):
    out = []
    def add(tag, c):
        if not c: return
        nb = try_fit(old, budget, c)
        if nb is not None:
            out.append((tag, c, nb.hex()))
            return True
        return False
    # T1 punct only
    c = punct_reduce(new)
    if c != new and add("punct", c): return out
    # T2 phrase + punct
    c = punct_reduce(phrase_reduce(new))
    if c != new and add("phrase", c): return out
    # T3 iterate phrase/punct
    c2 = c
    for _ in range(8):
        c2 = punct_reduce(phrase_reduce(c2))
        nb = try_fit(old, budget, c2)
        if nb is not None:
            if c2 != new: out.append(("phrase_iter", c2, nb.hex()))
            return out
        if c2 == c:
            break
        c = c2
    # T4 drop trailing punctuation
    c = punct_reduce(new)
    for _ in range(6):
        c = re.sub(r"[。！？…，、\s]+$", "", c)
        if add("trim_punct", c): return out
    # T5 remove trailing particles/了 at clause ends
    for base in (punct_reduce(new), punct_reduce(phrase_reduce(new))):
        c = base
        for _ in range(10):
            c2 = re.sub(r"([" + END_PARTICLES + r"了])(?=[。！？…\n，、]|$)", "", c)
            if c2 == c:
                break
            c = c2
            if add("drop_particle", c): return out
    # T6 remove trailing chars progressively (last line first)
    for base in (punct_reduce(phrase_reduce(new)), punct_reduce(new)):
        c = base
        for _ in range(40):
            # remove one non-structural char from end of last line, preferring punctuation/particles
            m = re.search(r"([^\n])(?=\n?$)", c)
            if not m or m.start() <= 0:
                break
            c = c[:m.start()] + c[m.end():]
            if add("trunc_end", c): return out
    # T7 remove a middle clause between ，/、 (from the end)
    c = punct_reduce(phrase_reduce(new))
    parts = re.split(r"([，、])", c)
    while len(parts) > 1:
        # drop last clause+separator (or separator+last)
        if parts[-1].strip() == "":
            parts = parts[:-2]
        else:
            parts = parts[:-2] + parts[-1:]
        c = "".join(parts)
        if add("drop_clause", c): return out
        if len(parts) <= 1:
            break
    return out

def main():
    rows = [json.loads(l) for l in open(os.path.join(ROOT, "work", "r6", "unfit349.jsonl"), encoding="utf-8") if l.strip()]
    res = {}
    for r in rows:
        ts = tiers(r["old_text"], r["new_text"], r["old_bytes_len"])
        res[r["id"]] = {"row": r, "tiers": ts}
    with open(os.path.join(ROOT, "work", "r6", "auto_tiers.json"), "w", encoding="utf-8") as f:
        json.dump({k: {"tiers": v["tiers"]} for k, v in res.items()}, f, ensure_ascii=False, indent=0)
    import collections
    cnt = collections.Counter(v["tiers"][0][0] if v["tiers"] else "none" for v in res.values())
    print("tier counts:", dict(cnt))
    for k, v in res.items():
        r = v["row"]; ts = v["tiers"]
        first = ts[0] if ts else None
        if not ts or first[0] in ("phrase_iter", "trim_punct", "drop_particle", "trunc_end", "drop_clause"):
            print(r["id"], r["class"] + "/" + r["subclass"], f"{r['old_bytes_len']}->{r['new_bytes_len']}+{r['new_bytes_len']-r['old_bytes_len']}", "|", first[0] if first else "NONE", "|", r["new_text"], "=>", (first[1] if first else ""))

if __name__ == "__main__":
    main()
