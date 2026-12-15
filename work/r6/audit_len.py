import json, sys, struct
sys.stdout.reconfigure(encoding='utf-8')
root = r'<SM3E_ROOT>'
rows = {}
for l in open(root + r'\work\r5\ui_new_strings.jsonl', encoding='utf-8'):
    if l.strip():
        r = json.loads(l)
        rows[r['id']] = r
byold = {r['offset']: r for r in rows.values()}
old = open(root + r'\work\r6\old_ui.BIN', 'rb').read()
new = open(root + r'\work\r5\EBOOT_ui_full.BIN', 'rb').read()
for page in [0x7df000, 0x7e0000, 0x7e1000, 0x7e2000, 0x7f0000]:
    items = []
    for p in range(page, page + 0x1000, 4):
        ov = struct.unpack_from('>I', old, p)[0]
        nv = struct.unpack_from('>I', new, p)[0]
        if ov != nv and ov in byold:
            r = byold[ov]
            if r['new_bytes_len'] > r['old_bytes_len']:
                items.append((r['new_bytes_len'] - r['old_bytes_len'], p, r))
    items.sort(reverse=True)
    print('=== page', hex(page), 'new>orig count', len(items))
    for d, p, r in items[:14]:
        print('  +%d orig=%d new=%d %s %s %s' % (d, r['old_bytes_len'], r['new_bytes_len'], hex(p), r['class'] + '/' + r['subclass'], repr(r['new_text'][:44])))
