import json, sys, struct, re
sys.stdout.reconfigure(encoding='utf-8')
root = r'<SM3E_ROOT>'
rows = []
for l in open(root + r'\work\r5\ui_new_offsets.jsonl', encoding='utf-8'):
    if l.strip():
        rows.append(json.loads(l))
byold = {r['old_offset']: r for r in rows}
old = open(root + r'\work\r6\old_ui.BIN', 'rb').read()
new = open(root + r'\work\r5\EBOOT_ui_full.BIN', 'rb').read()
import collections
def tok(s):
    return {
        'pua': sorted(set(int(x, 16) for x in re.findall(r'\\ue[0-9a-fA-F]{3}', repr(s)))) if False else sorted(set(ord(ch) for ch in s if 0xE000 <= ord(ch) <= 0xF8FF)),
        'se': s.count('[se]'), 'ss': s.count('[ss]'), 'sa': s.count('[sa]'), 'cl': s.count('[/]'),
        'nl': s.count('\n'), 'cr': s.count('\r'), 'tab': s.count('\t'),
        'ctrl': sorted(set(hex(ord(ch)) for ch in s if ord(ch) < 0x20 and ch not in '\n\r\t')),
        'pct': re.findall(r'%[0-9\.\-\+ #]*[a-zA-Z%]', s),
    }
bad = []
for p in list(range(0x7de000, 0x7e3000, 4)) + list(range(0x7ef000, 0x7f1000, 4)):
    ov = struct.unpack_from('>I', old, p)[0]
    nv = struct.unpack_from('>I', new, p)[0]
    if ov != nv and ov in byold:
        r = byold[ov]
        a, b = tok(r['old_text']), tok(r['new_text'])
        if a != b:
            bad.append((hex(p), r['id'], r['class'] + '/' + r['subclass'], a, b, r['old_text'][:50], r['new_text'][:50]))
print('fileform target token mismatches:', len(bad))
for x in bad[:40]:
    print(x)
