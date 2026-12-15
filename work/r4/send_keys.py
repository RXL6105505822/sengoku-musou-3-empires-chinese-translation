#!/usr/bin/env python3
"""Send keys to the running RPCS3 game window (for R4 navigation probing).

Usage:
  python work/r4/send_keys.py c                    # one key
  python work/r4/send_keys.py c c c                # several keys, 0.5s apart
  python work/r4/send_keys.py --delay 0.8 down c   # slower

Key names: same as tools/rpcs3/run_rpcs3_test.py (c=○, x=×, z=□, v=△, space=select,
return=start, up/down/left/right, ...).  Uses the same SendInput + PostMessage path as
the runner and brings the game window to the foreground first.
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'rpcs3'))
import run_rpcs3_test as R  # noqa: E402


def find_game_window():
    """Find the RPCS3 game window by title (FPS / BLJM60990)."""
    import ctypes
    import ctypes.wintypes as wt
    user32 = R.user32
    found = []

    def cb(hwnd, lparam):
        n = user32.GetWindowTextLengthW(hwnd)
        if n:
            buf = ctypes.create_unicode_buffer(n + 2)
            user32.GetWindowTextW(hwnd, buf, n + 2)
            t = buf.value
            if ('BLJM60990' in t or 'FPS:' in t) and user32.IsWindowVisible(hwnd):
                r = wt.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(r))
                found.append((int(hwnd), t, (r.right - r.left) * (r.bottom - r.top)))
        return True

    user32.EnumWindows(R.EnumWindowsProc(cb), 0)
    if not found:
        return None
    found.sort(key=lambda x: -x[2])
    hwnd, title, _ = found[0]
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return {'hwnd': hwnd, 'title': title, 'pid': int(pid.value)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('keys', nargs='+', help='key names (c, x, z, v, return, space, up, down, left, right, ...)')
    ap.add_argument('--delay', type=float, default=0.55, help='seconds between keys (default 0.55)')
    ap.add_argument('--mode', default='both', choices=['sendinput', 'post', 'both'])
    ap.add_argument('--title', action='store_true', help='print game window title before/after')
    args = ap.parse_args()
    w = find_game_window()
    if not w:
        print('ERROR: RPCS3 game window not found (is RPCS3 running?)', file=sys.stderr)
        return 2
    if args.title:
        print('before:', w['title'])
    ev = R.send_key_batch(w['pid'], [k.lower() for k in args.keys], mode=args.mode, interval=args.delay)
    print('sent:', ev['keys'], 'fg:', ev['foreground_before'], 'pid:', w['pid'])
    time.sleep(0.6)
    w2 = find_game_window()
    if args.title and w2:
        print('after :', w2['title'])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
