#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R5: repair PUA button-icon sequences in UI translations (32 rows; 23 auto + 9 manual)."""
import json, os, re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.environ.get("SM3E_ROOT", os.getcwd())
os.makedirs(os.path.join(ROOT, "work", "r5"), exist_ok=True)
inv = {r["id"]: r for r in (json.loads(l) for l in open(os.path.join(ROOT, "work", "ui", "eboot_ui_inventory.jsonl"), encoding="utf-8") if l.strip())}
tr = {r["id"]: r for r in (json.loads(l) for l in open(os.path.join(ROOT, "work", "translation", "translations", "ui_formal_translated.jsonl"), encoding="utf-8") if l.strip())}
def ispua(c): return 0xE000 <= ord(c) <= 0xF8FF
def pua(s): return [c for c in s if ispua(c)]
def leadpua(s):
    out = []
    for c in s:
        if ispua(c): out.append(c)
        else: break
    return out
def strip_lead_pua(s):
    i = 0
    while i < len(s) and ispua(s[i]): i += 1
    return s[i:]
def esc(s): return "".join(("<%04X>" % ord(c) if ispua(c) else c) for c in s)

auto = json.load(open(os.path.join(ROOT, "work", "r5", "pua_auto.json"), encoding="utf-8"))["auto"]
# manual fixes: placeholders @E000@ -> chr(0xE000)
MAN = {
 "EUI-00074": "若要移动武将，先使用@E000@选中武将，\n@E00E@再根据目标位置按下@E000@。不仅可以[ss]交换武将的位置[/]，还可以[ss]将武将移至武家宅邸[/]，\n按下@E001@则可返回政略界面",
 "EUI-00670": "已查看过的教程内容可通过\n@E00F@在[se]「信息画面」[/]中\n选择[se]「教程」[/]\n进行确认",
 "EUI-01235": "@E00C@选择　@E004@@E005@排序　@E002@详情",
 "EUI-01237": "@E00C@选择　@E004@@E005@排序",
 "EUI-01238": "@E00F@初始化　@E00E@选择",
 "EUI-01244": "@E004@@E005@设施旋转　@E002@移动模式　@E003@破坏模式",
 "EUI-01245": "@E00F@确定　@E002@详情",
 "EUI-01254": "@E004@@E005@设施旋转　@E003@破坏模式",
 "EUI-07672": "当除玩家以外的友军武将身处战场时\n@E00E@可根据情况下达指令\n\n@E008@[ss]全军突袭[/]\n全体武将攻击敌方据点",
}
def depua(s):
    return re.sub(r"@E([0-9A-F]{3})@", lambda m: chr(int("E" + m.group(1), 16)), s)
for k, v in list(MAN.items()): MAN[k] = depua(v)
for k, v in list(auto.items()): auto[k] = depua(v)
fixed = dict(auto); fixed.update(MAN)
out = {}
bad = []
for i, r in inv.items():
    t = r.get("text") or ""
    d = tr.get(i, {}).get("dst") or ""
    if i in fixed: d = fixed[i]
    if any(ispua(c) for c in t) or any(ispua(c) for c in d):
        if pua(t) != pua(d): bad.append((i, esc(t), esc(d)))
    out[i] = d
print("PUA rows fixed:", len(fixed), "bad remaining:", len(bad), bad[:5])
# audit all PUA rows count
pua_rows = sum(1 for i, r in inv.items() if any(ispua(c) for c in (r.get("text") or "")))
ok_rows = sum(1 for i, r in inv.items() if any(ispua(c) for c in (r.get("text") or "")) and pua(r.get("text") or "") == pua(out[i]))
print("PUA rows", pua_rows, "match", ok_rows)
json.dump({"fixed": fixed, "dst": out}, open(os.path.join(ROOT, "work", "r5", "ui_dst_pua_fixed.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
