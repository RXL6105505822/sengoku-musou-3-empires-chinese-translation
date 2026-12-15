# -*- coding: utf-8 -*-
"""Auto-shorten unfit translations to fit original byte budgets; report unresolved."""
import json, sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shorten_lib import try_fit, enc_dst, tokens, pua, is_compatible, ROOT

# safe phrase shortenings (longer -> shorter); only ordinary Chinese, no tags/PUA
PHRASES = [
    ("已经", "已"), ("可以", "可"), ("能够", "能"), ("这个", "此"), ("那个", "那"),
    ("一个", "一"), ("我们", "我"), ("你们", "你"), ("他们", "他"), ("自己", "己"),
    ("因为", "因"), ("所以", "故"), ("如果", "若"), ("但是", "但"), ("并且", "并"),
    ("而且", "且"), ("或者", "或"), ("还是", "或"), ("非常", "很"), ("十分", "很"),
    ("一定", "必"), ("为了", "为"), ("关于", "对"), ("对于", "对"), ("由于", "因"),
    ("所有", "全"), ("全部", "全"), ("大家", "众"), ("什么", "何"), ("怎么", "怎"),
    ("这样", "此"), ("那样", "彼"), ("这些", "此"), ("那些", "彼"), ("之后", "后"),
    ("之前", "前"), ("时候", "时"), ("起来", "起"), ("出来", "出"), ("下来", "下"),
    ("一样", "同"), ("一起", "共"), ("仍然", "仍"), ("只是", "仅"), ("不过", "但"),
    ("因此", "故"), ("然而", "但"), ("于是", "遂"), ("然后", "再"), ("接着", "接"),
    ("以及", "及"), ("即使", "纵"), ("虽然", "虽"), ("并不", "未"), ("没有", "无"),
    ("能够", "能"), ("变得", "变"), ("进行", "行"), ("使用", "用"), ("成为", "成"),
    ("出现", "现"), ("发现", "见"), ("知道", "知"), ("觉得", "觉"), ("认为", "认"),
    ("希望", "望"), ("需要", "需"), ("必须", "须"), ("应该", "应"), ("可能", "或"),
    ("也许", "或"), ("大约", "约"), ("左右", "余"), ("以上", "上"), ("以下", "下"),
    ("起来", "起"), ("下去", "下"), ("过来", "来"), ("出去", "出"), ("回来", "回"),
    ("地方", "处"), ("时候", "时"), ("东西", "物"), ("事情", "事"), ("人们", "人"),
    ("男子", "男"), ("女子", "女"), ("孩子", "子"), ("父亲", "父"), ("母亲", "母"),
    ("大人", "主"), ("主公", "主"), ("殿下", "殿"), ("将军", "将"), ("大人", "主"),
    ("战斗", "战"), ("战场", "战场"), ("合战", "合战"), ("进攻", "攻"), ("攻击", "攻"),
    ("防御", "防"), ("防卫", "防"), ("撤退", "退"), ("追击", "追"), ("移动", "移"),
    ("配置", "置"), ("获得", "得"), ("得到", "得"), ("提升", "升"), ("增加", "增"),
    ("减少", "减"), ("恢复", "复"), ("确认", "定"), ("选择", "选"), ("决定", "定"),
    ("开始", "始"), ("结束", "终"), ("完成", "成"), ("成功", "成"), ("失败", "败"),
    ("胜利", "胜"), ("败北", "败"), ("任务", "任"), ("委托", "托"), ("报酬", "酬"),
    ("奖励", "奖"), ("武器", "武"), ("铠甲", "甲"), ("道具", "具"), ("设施", "设施"),
    ("国家", "国"), ("势力", "势"), ("武将", "将"), ("人才", "才"), ("情报", "情"),
    ("信息", "息"), ("画面", "面"), ("界面", "面"), ("菜单", "单"), ("按钮", "钮"),
    ("显示", "示"), ("表示", "示"), ("确认", "定"), ("取消", "消"), ("返回", "返"),
    ("继续", "续"), ("中断", "断"), ("保存", "存"), ("读取", "读"), ("装载", "载"),
    ("故事", "事"), ("历史", "史"), ("世界", "世"), ("天下", "天下"), ("时代", "代"),
    ("战国", "战国"), ("乱世", "乱世"), ("公主", "姬"), ("王子", "子"), ("武士", "士"),
    ("忍者", "忍"), ("大名", "名"), ("家臣", "臣"), ("首领", "首"), ("队长", "队"),
    ("军师", "军师"), ("猛将", "将"), ("智将", "将"), ("美人", "姬"), ("美女", "姬"),
]
# order longest first for greedy application
PHRASES.sort(key=lambda kv: (-len(kv[0]), kv[0]))

def phrase_reduce(s):
    for a, b in PHRASES:
        if a in s:
            s = s.replace(a, b)
    return s

END_PARTICLES = "吧啊呢呀哦嘛啦哟"
def punct_reduce(s):
    s = s.replace("……", "…").replace("！！", "！").replace("？？", "？").replace("，，", "，")
    s = s.replace("。。", "。").replace("、、", "、")
    # drop trailing sentence particles before punctuation/newline/end
    s = re.sub(r"([" + END_PARTICLES + r"])(?=[。！？…\n]|$)", "", s)
    # drop trailing "了" before end/newline (only at line/clause end)
    s = re.sub(r"了(?=[。！？…\n]|$)", "", s)
    return s

def auto_candidates(old, new, budget):
    seen = set()
    def add(c):
        if c and c not in seen:
            seen.add(c); return c
        return None
    cands = []
    cur = new
    for fn in (lambda x: x, punct_reduce, phrase_reduce, lambda x: punct_reduce(phrase_reduce(x))):
        c = fn(cur)
        if add(c) is not None:
            cands.append(c)
    # iterative reductions on enriched result
    base = punct_reduce(phrase_reduce(new))
    for _ in range(8):
        nb, _m = enc_dst(base)
        if len(nb) <= budget:
            break
        nxt = phrase_reduce(base)
        nxt = punct_reduce(nxt)
        if nxt == base:
            break
        base = nxt
    if add(base) is not None:
        cands.append(base)
    # strip trailing punctuation groups from last line
    for c0 in [base, punct_reduce(new)]:
        c = c0
        for _ in range(12):
            if enc_dst(c)[0].__len__() <= budget:
                break
            # try remove trailing sentence punctuation
            c2 = re.sub(r"[。！？…，、]+$", "", c, count=1)
            if c2 == c:
                # remove last non-token char before newline
                m = re.search(r"([^\n])(?=\n?$)", c)
                if m and m.start() > 0:
                    c2 = c[:m.start()] + c[m.end():]
                else:
                    break
            c = c2
        if add(c) is not None:
            cands.append(c)
    return cands

def main():
    rows = [json.loads(l) for l in open(os.path.join(ROOT, "work", "r6", "unfit349.jsonl"), encoding="utf-8") if l.strip()]
    fit = []; nofit = []
    for r in rows:
        budget = r["old_bytes_len"]; old = r["old_text"]; new = r["new_text"]
        got = None; how = None
        # candidate: old text itself always fits (fallback)
        for c in auto_candidates(old, new, budget):
            nb = try_fit(old, budget, c)
            if nb is not None:
                got = (c, nb.hex()); how = "auto"; break
        if got is None:
            nb = try_fit(old, budget, old)
            if nb is not None:
                got = (old, nb.hex()); how = "old"; nofit.append(r)
            else:
                nofit.append(r)
        fit.append((r, got, how))
    print("fit:", sum(1 for _, g, _ in fit if g and g[0] != None), "auto:", sum(1 for _, g, h in fit if h == "auto"), "old-fallback:", sum(1 for _, g, h in fit if h == "old"), "nofit:", len(nofit))
    for r, g, h in fit:
        if h == "old":
            print("OLD", r["id"], r["class"] + "/" + r["subclass"], f"{r['old_bytes_len']}->{r['new_bytes_len']}", "| OLD:", r["old_text"], "| NEW:", r["new_text"])
    print("--- auto shortened samples ---")
    for r, g, h in fit[:0]:
        pass
    for r, g, h in fit:
        if h == "auto" and g and g[0] != r["new_text"]:
            print(r["id"], r["class"] + "/" + r["subclass"], f"{r['old_bytes_len']}->{r['new_bytes_len']}", "|", r["new_text"], "=>", g[0])
            if r["id"] > "EUI-03000":
                pass

if __name__ == "__main__":
    main()
