#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Hold a key (or sequence of keys) for a duration in the RPCS3 game window.

Usage: python work/r6/hold_keys.py w 2.5
       python work/r6/hold_keys.py --seq "w:2.0,d:1.0" 
"""
import argparse, ctypes, sys, time, os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'rpcs3'))
sys.path.insert(0, os.path.join(ROOT, 'work', 'r4'))
import run_rpcs3_test as R
import send_keys as SK

VK = {'w':0x57,'a':0x41,'s':0x53,'d':0x44,'c':0x43,'x':0x58,'z':0x5a,'v':0x56,
      'up':0x26,'down':0x28,'left':0x25,'right':0x27,'return':0x0d,'space':0x20,
      'delete':0x2e,'end':0x23,'home':0x24,'pagedown':0x22,'pageup':0x21}

def keydown(vk):
    inp = R._INPUT(); inp.type = 1; inp.u.ki.wVk = vk; inp.u.ki.wScan = 0; inp.u.ki.dwFlags = 0
    R.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(R._INPUT))

def keyup(vk):
    inp = R._INPUT(); inp.type = 1; inp.u.ki.wVk = vk; inp.u.ki.wScan = 0; inp.u.ki.dwFlags = 2
    R.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(R._INPUT))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('key', nargs='?')
    ap.add_argument('duration', nargs='?', type=float, default=1.0)
    ap.add_argument('--seq', default='', help='key:seconds,key:seconds')
    args = ap.parse_args()
    w = SK.find_game_window()
    if not w:
        print('game window not found'); sys.exit(1)
    # bring to foreground
    try:
        R.user32.ShowWindow(w['hwnd'], 9)
        R.user32.SetForegroundWindow(w['hwnd'])
    except Exception:
        pass
    time.sleep(0.2)
    seq = []
    if args.seq:
        for p in args.seq.split(','):
            k, d = p.split(':'); seq.append((k.strip().lower(), float(d)))
    else:
        seq = [(args.key.lower(), args.duration)]
    for k, dur in seq:
        vk = VK[k]
        print(f'hold {k} ({hex(vk)}) for {dur}s', flush=True)
        keydown(vk); time.sleep(dur); keyup(vk); time.sleep(0.15)
    print('done', flush=True)

if __name__ == '__main__':
    main()
