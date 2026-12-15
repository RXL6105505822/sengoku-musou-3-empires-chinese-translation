#!/usr/bin/env python3
"""Reusable RPCS3 v0.0.44-20769 baseline / regression test runner.

Supports:
  * original ISO (e.g. ".../Sengoku Musou 3 - Empires (Japan, Asia).iso")
  * extracted game folder (disc root containing PS3_GAME, or PS3_GAME itself)
  * headless mode (no window; RPCS3 auto-selects Null renderer) -> logs only
  * window mode (--no-gui, Vulkan game window) -> logs + periodic screenshots
  * decrypt mode (--decrypt EBOOT.BIN -> EBOOT.elf)

Examples:
  # headless baseline on the original ISO
  python tools/rpcs3/run_rpcs3_test.py "<SM3E_FILES>/Sengoku Musou 3 - Empires (Japan, Asia).iso" \
      --mode headless --duration 180 --outdir artifacts

  # windowed capture (Vulkan) to verify Intro/Title visually
  python tools/rpcs3/run_rpcs3_test.py "<SM3E_FILES>/Sengoku Musou 3 - Empires (Japan, Asia).iso" \
      --mode window --duration 240 --screenshot-start 20 --screenshot-interval 8 --outdir artifacts

  # re-test an extracted / patched game folder (extracted folder must contain PS3_GAME)
  python tools/rpcs3/run_rpcs3_test.py work/extracted --mode headless --duration 120 --outdir artifacts

  # decrypt EBOOT.BIN to EBOOT.elf (output next to input)
  python tools/rpcs3/run_rpcs3_test.py work/extracted/PS3_GAME/USRDIR/EBOOT.BIN --mode decrypt

Notes:
  * Writes only to the RPCS3 portable directory (config, cache, logs, dev_hdd*) and --outdir.
  * Never writes to the original ISO or <SM3E_FILES>.
  * In a low-integrity sandbox (e.g. DSH tool shell) the official rpcs3.exe cannot call
    SetProcessWorkingSetSize(); use --exe work/rpcs3/rpcs3-v0.0.44-20769/rpcs3_sandbox_workaround.exe
    (created by make_sandbox_patch.py; only skips that startup memory check).
  * RPCS3 keeps log/RPCS3.log open exclusively while running, so the log is parsed after
    the process has been stopped.  Milestone times below are RPCS3's emulator clock
    (0:00:00 at process start), read from the log lines themselves.
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_DIR = os.path.join(ROOT, 'work', 'rpcs3', 'rpcs3-v0.0.44-20769')
DEFAULT_EXE = os.path.join(DEFAULT_DIR, 'rpcs3.exe')
ORIGINAL_ISO = os.environ.get("SM3E_ORIG_ISO", "")

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

# label -> regex (first match wins; the first capture group, if any, is stored as 'text')
MILESTONES = [
    ('version', r'RPCS3 v([^\s]+)'),
    ('bootgame_call', r'Emulator::BootGame: path='),
    ('title', r'SYS: Title: ([^\r\n]+)'),
    ('serial', r'SYS: Serial: ([^\r\n]+)'),
    ('localized_title', r'Localized Title: ([^\r\n]+)'),
    ('loading_iso', r'Loading ISO '),
    ('first_ppu_compile', r'PPU: LLVM: Compiling module'),
    ('first_spu_build', r'SPU: Building function'),
    ('boot_successful', r'GUI: Boot successful\.'),
    ('rsx_context', r'RSX: Created context'),
    ('rsx_swapchain', r'RSX: Swapchain: present mode'),
    ('rsx_program_compiled', r'RSX: Program compiled successfully'),
    ('rsx_add_program', r'RSX: Add program'),
    ('sysutil_dialog', r'Opening message dialog with message:'),
    ('syscache_mount', r'cellSysCacheMount'),
    ('atrac_startseq', r'cellAtracXdec: _CellAdecCoreOpStartSeq'),
    ('audio_port_start', r'cellAudio: cellAudioPortStart'),
    ('first_ktsl_thread', r'KtslAt3Decoder'),
    ('video_config', r'Selected video configuration|cellVideoOutConfigure'),
    ('sysutil_unregister', r'cellSysutilUnregisterCallback'),
    ('closing_game_window', r'Closing game window'),
    ('quitting_headless', r'Quitting headless application'),
    ('quit_main_window', r'Quit with main_window'),
    ('rpcs3_terminated', r'RPCS3 terminated with exit code'),
]
COUNT_PATTERNS = [
    ('ppu_compile', r'PPU: LLVM: Compiling module'),
    ('rsx_program_compiled', r'RSX: Program compiled successfully'),
    ('rsx_add_program', r'RSX: Add program'),
    ('spu_build', r'SPU: Building function'),
    ('log_errors', r'^[·\S]\s*E\s'),
    ('log_warnings', r'^[·\S]\s*W\s'),
    ('log_success', r'^[·\S]\s*S\s'),
]
ERROR_PATTERNS = [
    r'Not enough memory for RPCS3', r'Fatal Error', r'Access violation', r'Unhandled exception',
    r'0xC0000005', r'Booting .* failed', r'Failed to boot', r'Failed to decrypt',
    r'Stopping emulator took too long', r'RPCS3 terminated with exit code',
]
INTERESTING = [
    r'Boot successful', r'SYS: Title:', r'SYS: Serial:', r'Loading ISO ', r'Opening message dialog',
    r'cellSysCacheMount', r'cellAtracXdec: _CellAdecCoreOpStartSeq', r'KtslAt3Decoder',
    r'cellAudio: cellAudioPortStart', r'RSX: Swapchain: present mode', r'RSX: Program compiled successfully',
    r'Shortcut pressed', r'Closing game window', r'Quitting headless', r'Quit with main_window',
    r'cellGameDataCheck\(\): directory', r'Trophy: Failed to copy', r'_sys_prx_get_module_id_by_name',
    r'cellSysutil: cellMsgDialogClose',
]
TSRE = re.compile(r'^[·\S]\s*([A-Z!WSE])\s+(\d+):(\d+):(\d+\.\d+)')


def log_seconds(line: str):
    m = TSRE.match(line)
    if not m:
        return None
    return int(m.group(2)) * 3600 + int(m.group(3)) * 60 + float(m.group(4))


def sha256_file(path: str, limit: int | None = None) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        left = limit
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            if left is not None:
                b = b[:left]
                left -= len(b)
            h.update(b)
            if left is not None and left <= 0:
                break
    return h.hexdigest()


# ------------------------- Windows window helpers -------------------------
user32 = ctypes.WinDLL('user32', use_last_error=True)
EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)


def get_pid_windows(pid: int):
    out = []
    def cb(hwnd, lparam):
        wpid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(wpid))
        if wpid.value == pid:
            n = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 2)
            user32.GetWindowTextW(hwnd, buf, n + 2)
            cn = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, cn, 256)
            r = wt.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            out.append({
                'hwnd': int(hwnd), 'title': buf.value, 'class': cn.value,
                'visible': bool(user32.IsWindowVisible(hwnd)),
                'rect': [r.left, r.top, r.right, r.bottom],
            })
        return True
    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return out


def pick_game_window(pid: int):
    wins = [w for w in get_pid_windows(pid) if w['visible'] and w['title']]
    if not wins:
        wins = [w for w in get_pid_windows(pid) if w['visible']]
    if not wins:
        return None
    def area(w):
        return max(0, w['rect'][2] - w['rect'][0]) * max(0, w['rect'][3] - w['rect'][1])
    return max(wins, key=area)


def bring_to_front(hwnd: int):
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    user32.SetWindowPos(hwnd, wt.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)  # NOSIZE|NOMOVE|SHOWWINDOW|TOPMOST
    try:
        user32.SetForegroundWindow(hwnd)
    except Exception:
        pass
    time.sleep(0.7)


# ---------------------------------------------------------------------------
# Optional keyboard injection for --mode window (mimics RPCS3 default keyboard
# pad handler: C=Circle/confirm, X=Cross, Space=Select, Return=Start, ...).
# Schedule format: "16:c,z,x;40:space,return" (seconds:comma-separated keys).
# ---------------------------------------------------------------------------
KEY_VK = {
    'space': 0x20, 'select': 0x20, 'return': 0x0D, 'enter': 0x0D, 'backspace': 0x08,
    'escape': 0x1B, 'tab': 0x09, 'shift': 0x10, 'ctrl': 0x11, 'alt': 0x12,
    'left': 0x25, 'up': 0x26, 'right': 0x27, 'down': 0x28,
    'z': 0x5A, 'x': 0x58, 'c': 0x43, 'v': 0x56,
    'a': 0x41, 's': 0x53, 'd': 0x44, 'w': 0x57,
    'q': 0x51, 'e': 0x45, 'r': 0x52, 't': 0x54, 'f': 0x46, 'g': 0x47,
}
KEY_SCAN = {
    0x20: 0x39, 0x0D: 0x1C, 0x08: 0x0E, 0x1B: 0x01, 0x09: 0x0F,
    0x25: 0x4B, 0x26: 0x48, 0x27: 0x4D, 0x28: 0x50,
    0x5A: 0x2C, 0x58: 0x2D, 0x43: 0x2E, 0x56: 0x2F,
    0x41: 0x1E, 0x53: 0x1F, 0x44: 0x20, 0x57: 0x11,
    0x51: 0x10, 0x45: 0x12, 0x52: 0x13, 0x54: 0x14, 0x46: 0x21, 0x47: 0x22,
}


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk', wt.WORD), ('wScan', wt.WORD), ('dwFlags', wt.DWORD),
                ('time', wt.DWORD), ('dwExtraInfo', ctypes.c_size_t)]


class _INPUT(ctypes.Structure):
    class _I(ctypes.Union):
        _fields_ = [('ki', _KEYBDINPUT), ('pad', ctypes.c_byte * 32)]
    _fields_ = [('type', wt.DWORD), ('u', _I)]


def send_key(vk: int, mode: str = 'sendinput', hwnd: int | None = None, hold: float = 0.08):
    """Send one key down/up via SendInput and/or PostMessage."""
    used = []
    if mode in ('sendinput', 'both'):
        ok_down = ok_up = 0
        for up in (False, True):
            inp = _INPUT()
            inp.type = 1  # INPUT_KEYBOARD
            inp.u.ki.wVk = vk
            inp.u.ki.wScan = 0
            inp.u.ki.dwFlags = 0x0002 if up else 0x0000  # KEYEVENTF_KEYUP
            r = user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))
            if up:
                ok_up = r
                time.sleep(hold)
            else:
                ok_down = r
                time.sleep(0.01)
        if ok_down and ok_up:
            used.append('sendinput')
        else:
            # legacy fallback
            user32.keybd_event(vk, 0, 0, 0)
            time.sleep(hold)
            user32.keybd_event(vk, 0, 2, 0)
            used.append('keybd_event')
        time.sleep(0.03)
    if mode in ('post', 'both') and hwnd:
        scan = KEY_SCAN.get(vk, 0)
        lp_down = 1 | (scan << 16) | (1 << 24)
        lp_up = lp_down | (1 << 30) | (1 << 31)
        user32.PostMessageW(hwnd, 0x0100, vk, lp_down)  # WM_KEYDOWN
        time.sleep(0.05)
        user32.PostMessageW(hwnd, 0x0101, vk, lp_up)    # WM_KEYUP
        used.append('post')
        time.sleep(0.05)
    return used


def parse_key_schedule(spec: str):
    """Parse '16:c,z,x;40:space,return' -> [(t, [keys...]), ...]."""
    batches = []
    for part in (spec or '').split(';'):
        part = part.strip()
        if not part:
            continue
        t_str, sep, keys_str = part.partition(':')
        if not sep:
            raise ValueError(f'bad key schedule entry (missing ":"): {part!r}')
        t = float(t_str)
        keys = [k.strip().lower() for k in keys_str.split(',') if k.strip()]
        if not keys:
            raise ValueError(f'bad key schedule entry (no keys): {part!r}')
        for k in keys:
            if k not in KEY_VK:
                raise ValueError(f'unknown key {k!r}; known: {", ".join(sorted(KEY_VK))}')
        batches.append((t, keys))
    batches.sort(key=lambda x: x[0])
    return batches


def send_key_batch(pid: int, keys: list[str], mode: str = 'sendinput', interval: float = 0.35,
                   bring: bool = True):
    """Bring the game window to front and send a key sequence; returns event log."""
    events = []
    w = pick_game_window(pid)
    hwnd = w['hwnd'] if w else None
    if bring and hwnd:
        try:
            bring_to_front(hwnd)
            time.sleep(0.25)
        except Exception:
            pass
    fg = user32.GetForegroundWindow()
    for k in keys:
        vk = KEY_VK[k]
        used = send_key(vk, mode=mode, hwnd=hwnd)
        events.append({'key': k, 'vk': hex(vk), 'methods': used,
                       'foreground': bool(hwnd and fg == hwnd)})
        time.sleep(interval)
    return {'hwnd': hwnd, 'title': w['title'] if w else None,
            'foreground_before': bool(hwnd and fg == hwnd),
            'keys': [e['key'] for e in events], 'events': events}


def capture_screen(path: str, crop=None):
    from PIL import ImageGrab
    img = ImageGrab.grab(all_screens=False)
    if crop:
        l, t, r, b = crop
        l = max(0, l); t = max(0, t)
        r = min(img.width, r); b = min(img.height, b)
        if r - l > 50 and b - t > 50:
            img = img.crop((l, t, r, b))
    img.save(path)


def parse_log(log_path: str, t0_iso: str):
    """Parse the finished RPCS3 log; times are RPCS3 emulator clock seconds."""
    text = ''
    if os.path.isfile(log_path):
        try:
            text = open(log_path, 'r', encoding='utf-8', errors='replace').read()
        except OSError:
            text = ''
    lines = text.splitlines()
    milestones = {}
    for label, pat in MILESTONES:
        for i, l in enumerate(lines):
            m = re.search(pat, l)
            if m:
                milestones[label] = {
                    't': log_seconds(l),
                    'line': i + 1,
                    'text': (m.group(1).strip() if m.groups() else m.group(0).strip())[:200],
                }
                break
    counts = {}
    for label, pat in COUNT_PATTERNS:
        counts[label] = len(re.findall(pat, text, re.M))
    compile_times = [log_seconds(l) for l in lines if 'PPU: LLVM: Compiling module' in l]
    compile_times = [t for t in compile_times if t is not None]
    first_compile = compile_times[0] if compile_times else None
    last_compile = compile_times[-1] if compile_times else None
    error_hits = []
    for pat in ERROR_PATTERNS:
        for m in re.finditer(pat, text):
            if m.group(0) not in error_hits:
                error_hits.append(m.group(0))
    interesting = []
    seen = set()
    for i, l in enumerate(lines):
        if any(re.search(p, l) for p in INTERESTING):
            key = l[:120]
            if key in seen:
                continue
            seen.add(key)
            interesting.append(l[:300])
    last_t = None
    for l in reversed(lines):
        last_t = log_seconds(l)
        if last_t is not None:
            break
    return {
        'line_count': len(lines), 'log_text': text, 'milestones': milestones, 'counts': counts,
        'first_ppu_compile': first_compile, 'last_ppu_compile': last_compile,
        'error_hits': error_hits, 'interesting_lines': interesting[:100], 'last_log_t': last_t,
    }


def stop_process(proc: subprocess.Popen, grace: float = 2.0):
    """No taskkill (can be denied in low-integrity tokens); TerminateProcess directly."""
    if proc.poll() is not None:
        return
    try:
        # try taskkill quickly; ignore denial
        subprocess.run(['taskkill', '/F', '/T', '/PID', str(proc.pid)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    except Exception:
        pass
    t = time.time()
    while proc.poll() is None and time.time() - t < grace:
        time.sleep(0.2)
    if proc.poll() is None:
        proc.kill()
    try:
        proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        pass


# --------------------------------- main -----------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('target', nargs='?', default=ORIGINAL_ISO,
                    help='ISO file, disc root folder (containing PS3_GAME), or PS3_GAME folder')
    ap.add_argument('--mode', choices=['headless', 'window', 'decrypt'], default='headless')
    ap.add_argument('--exe', default=DEFAULT_EXE, help='RPCS3 executable (default: official rpcs3.exe)')
    ap.add_argument('--duration', type=float, default=180.0, help='seconds to run before stopping (0 = until exit)')
    ap.add_argument('--screenshot-interval', type=float, default=10.0, help='window mode: seconds between screenshots')
    ap.add_argument('--screenshot-start', type=float, default=20.0, help='window mode: first screenshot at N seconds')
    ap.add_argument('--key-schedule', default='',
                    help='window mode: keyboard batches, e.g. "16:c,z,x;40:space,return" '
                         '(seconds:comma-separated keys; RPCS3 default keyboard pad mapping)')
    ap.add_argument('--key-interval', type=float, default=0.35, help='window mode: seconds between keys in a batch')
    ap.add_argument('--key-mode', choices=['sendinput', 'post', 'both'], default='sendinput',
                    help='window mode: key injection method (SendInput, PostMessage, or both)')
    ap.add_argument('--outdir', default=os.path.join(ROOT, 'artifacts'), help='output root (logs/ and screenshots/ subdirs)')
    ap.add_argument('--tag', default='', help='label prefix for output files (default: derived from mode+time)')
    args = ap.parse_args()

    try:
        key_batches = parse_key_schedule(args.key_schedule) if args.mode == 'window' else []
    except ValueError as e:
        print(f'ERROR: {e}', file=sys.stderr)
        return 2

    exe = os.path.abspath(args.exe)
    if not os.path.isfile(exe):
        print(f'ERROR: RPCS3 executable not found: {exe}', file=sys.stderr)
        return 2
    emu_dir = os.path.dirname(exe)
    log_path = os.path.join(emu_dir, 'log', 'RPCS3.log')
    stamp = dt.datetime.now().strftime('%Y%m%d_%H%M%S')
    tag = args.tag or f"{args.mode}_{stamp}"
    logdir = os.path.join(os.path.abspath(args.outdir), 'logs')
    shotdir = os.path.join(os.path.abspath(args.outdir), 'screenshots')
    os.makedirs(logdir, exist_ok=True)
    os.makedirs(shotdir, exist_ok=True)

    target = os.path.abspath(args.target)
    if args.mode != 'decrypt':
        if not os.path.exists(target):
            print(f'ERROR: target not found: {target}', file=sys.stderr)
            return 2
        if os.path.isdir(target):
            if os.path.basename(target.rstrip('\\/')).upper() == 'PS3_GAME':
                target = os.path.dirname(target.rstrip('\\/'))
            if not os.path.isdir(os.path.join(target, 'PS3_GAME')):
                print(f'ERROR: game folder must contain PS3_GAME: {target}', file=sys.stderr)
                return 2
            if not os.path.isfile(os.path.join(target, 'PS3_GAME', 'PARAM.SFO')):
                print(f'WARNING: PS3_GAME/PARAM.SFO not found in {target}', file=sys.stderr)

    # rotate old log into outdir before starting (so the new log only has this run)
    if os.path.isfile(log_path) and os.path.getsize(log_path) > 0:
        try:
            shutil.copy2(log_path, os.path.join(logdir, f'{tag}_previous_RPCS3.log'))
        except Exception:
            pass
    for p in (log_path, log_path + '.gz'):
        try:
            os.remove(p)
        except OSError:
            pass
    os.makedirs(os.path.join(emu_dir, 'log'), exist_ok=True)

    env = os.environ.copy()
    env.pop('RPCS3_CONFIG_DIR', None)

    info = {
        'tag': tag, 'mode': args.mode, 'target': target, 'exe': exe,
        'exe_sha256': sha256_file(exe), 'emu_dir': emu_dir,
        'config_sha256': sha256_file(os.path.join(emu_dir, 'config', 'config.yml'))
                          if os.path.isfile(os.path.join(emu_dir, 'config', 'config.yml')) else None,
        'started_at': dt.datetime.now().astimezone().isoformat(timespec='seconds'),
        'platform': 'Windows', 'hostname': os.environ.get('COMPUTERNAME', ''),
        'python': sys.version.split()[0],
    }
    if args.mode == 'headless':
        info['command'] = [exe, '--headless', target]
    elif args.mode == 'window':
        info['command'] = [exe, '--no-gui', target]
    else:
        info['command'] = [exe, '--decrypt', target]

    # ------------------------------ decrypt ------------------------------
    if args.mode == 'decrypt':
        t0 = time.time()
        proc = subprocess.Popen(info['command'], cwd=emu_dir, env=env,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        try:
            out, _ = proc.communicate(timeout=args.duration or 120)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, _ = proc.communicate()
            info['timed_out'] = True
        info['exit_code'] = proc.returncode
        info['elapsed_seconds'] = round(time.time() - t0, 2)
        outpath = os.path.join(logdir, f'{tag}_stdout.txt')
        with open(outpath, 'wb') as f:
            f.write(out or b'')
        base = os.path.splitext(target)[0]
        expect = base + ('.prx' if target.lower().endswith('.sprx') else '.elf')
        info['expected_output'] = expect
        info['output_exists'] = os.path.isfile(expect)
        if info['output_exists']:
            info['output_size'] = os.path.getsize(expect)
            info['output_sha256'] = sha256_file(expect)
            with open(expect, 'rb') as f:
                hdr = f.read(64)
            info['output_magic'] = hdr[:4].hex()
            if hdr[:4] == b'\x7fELF' and len(hdr) >= 20:
                import struct
                info['elf_class'] = hdr[4]
                info['elf_data'] = hdr[5]
                info['elf_machine'] = struct.unpack_from('>H', hdr, 18)[0]
                info['elf_entry'] = hex(struct.unpack_from('>Q', hdr, 24)[0])
        info['stdout_file'] = outpath
        p = parse_log(log_path, info['started_at'])
        info['log_tail'] = [l for l in p['log_text'].splitlines() if l.strip()][-12:]
        if os.path.isfile(log_path):
            dst = os.path.join(logdir, f'{tag}_RPCS3.log')
            shutil.copy2(log_path, dst)
            info['log_copy'] = dst
            info['log_sha256'] = sha256_file(dst)
        info['finished_at'] = dt.datetime.now().astimezone().isoformat(timespec='seconds')
        meta = os.path.join(logdir, f'{tag}_metadata.json')
        with open(meta, 'w', encoding='utf-8') as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0 if info.get('output_exists') else 1

    # --------------------------- game run --------------------------------
    t0 = time.time()
    stdout_path = os.path.join(logdir, f'{tag}_stdout.txt')
    stderr_path = os.path.join(logdir, f'{tag}_stderr.txt')
    fout = open(stdout_path, 'wb')
    ferr = open(stderr_path, 'wb')
    proc = subprocess.Popen(info['command'], cwd=emu_dir, env=env,
                            stdin=subprocess.DEVNULL, stdout=fout, stderr=ferr)
    info['pid'] = proc.pid
    print(f'[{time.strftime("%H:%M:%S")}] launched pid={proc.pid}: {" ".join(info["command"])}', flush=True)

    screenshots = []
    window_titles = []
    next_shot = args.screenshot_start if args.mode == 'window' else None
    shot_idx = 0
    key_results = []
    pending_keys = list(key_batches)
    stop_reason = 'duration'
    last_win = None
    while True:
        elapsed = time.time() - t0
        rc = proc.poll()
        if args.mode == 'window':
            w = pick_game_window(proc.pid)
            if w:
                last_win = w
                ttl = w['title']
                if not window_titles or window_titles[-1][1] != ttl:
                    window_titles.append([round(elapsed, 2), ttl])
                if next_shot is not None and elapsed >= next_shot:
                    try:
                        bring_to_front(w['hwnd'])
                        w2 = pick_game_window(proc.pid) or w
                        shot_idx += 1
                        p = os.path.join(shotdir, f'{tag}_{shot_idx:02d}_{int(elapsed):03d}s.png')
                        capture_screen(p, crop=w2['rect'])
                        screenshots.append({'t': round(elapsed, 2), 'file': p, 'title': w2['title'], 'rect': w2['rect']})
                        print(f'[{time.strftime("%H:%M:%S")}] screenshot {os.path.basename(p)} t={elapsed:.1f}s title={w2["title"]!r}', flush=True)
                    except Exception as e:
                        print(f'screenshot error: {e}', file=sys.stderr, flush=True)
                    next_shot += args.screenshot_interval
        if args.mode == 'window' and pending_keys and elapsed >= pending_keys[0][0]:
            kt, keys = pending_keys.pop(0)
            try:
                res = send_key_batch(proc.pid, keys, mode=args.key_mode, interval=args.key_interval)
                res['scheduled_t'] = kt
                res['sent_t'] = round(time.time() - t0, 2)
                key_results.append(res)
                print(f'[{time.strftime("%H:%M:%S")}] keys t={res["sent_t"]}s scheduled={kt}s '
                      f'fg={res["foreground_before"]} n={len(res["keys"])}', flush=True)
            except Exception as e:
                print(f'key send error: {e}', file=sys.stderr, flush=True)
        if rc is not None:
            stop_reason = 'process_exit'
            break
        if args.duration and elapsed >= args.duration:
            stop_reason = 'duration'
            break
        time.sleep(0.5)

    info['stop_reason'] = stop_reason
    info['window_at_stop'] = last_win
    stop_process(proc)
    info['exit_code'] = proc.returncode
    info['elapsed_seconds'] = round(time.time() - t0, 2)
    time.sleep(1.0)
    fout.close(); ferr.close()

    p = parse_log(log_path, info['started_at'])
    info['finished_at'] = dt.datetime.now().astimezone().isoformat(timespec='seconds')
    info['milestones'] = p['milestones']
    info['counts'] = p['counts']
    info['first_ppu_compile_t'] = p['first_ppu_compile']
    info['last_ppu_compile_t'] = p['last_ppu_compile']
    info['last_log_t'] = p['last_log_t']
    info['error_hits'] = p['error_hits']
    info['window_titles'] = window_titles
    info['screenshots'] = screenshots
    info['key_schedule'] = args.key_schedule
    info['key_mode'] = args.key_mode if args.mode == 'window' else None
    info['key_results'] = key_results
    info['interesting_lines'] = p['interesting_lines']
    info['stdout_file'] = stdout_path
    info['stderr_file'] = stderr_path
    if os.path.isfile(log_path):
        dst = os.path.join(logdir, f'{tag}_RPCS3.log')
        shutil.copy2(log_path, dst)
        info['log_copy'] = dst
        info['log_size'] = os.path.getsize(dst)
        info['log_sha256'] = sha256_file(dst)
    meta_path = os.path.join(logdir, f'{tag}_metadata.json')
    with open(meta_path, 'w', encoding='utf-8') as f:
        json.dump(info, f, ensure_ascii=False, indent=2)

    print('\n=== SUMMARY ===')
    print(f'  mode={args.mode} stop={stop_reason} elapsed={info["elapsed_seconds"]}s exit={info.get("exit_code")} last_log_t={p["last_log_t"]}s')
    for k in ('version', 'bootgame_call', 'title', 'serial', 'first_ppu_compile', 'first_spu_build', 'boot_successful',
              'rsx_context', 'rsx_swapchain', 'rsx_program_compiled', 'sysutil_dialog', 'syscache_mount',
              'atrac_startseq', 'first_ktsl_thread', 'audio_port_start', 'video_config', 'closing_game_window',
              'quitting_headless', 'quit_main_window', 'rpcs3_terminated'):
        if k in p['milestones']:
            m = p['milestones'][k]
            print(f'  {k:22s} t={m["t"]}  line={m["line"]}  {m["text"][:100]}')
    print(f'  counts: {p["counts"]}')
    print(f'  first_ppu_compile={p["first_ppu_compile"]}s last_ppu_compile={p["last_ppu_compile"]}s')
    if p['error_hits']:
        print(f'  error hits: {p["error_hits"]}')
    if screenshots:
        print('  screenshots:')
        for s in screenshots:
            print(f'    t={s["t"]:6.2f}s {s["file"]} title={s["title"]!r}')
    print(f'  log: {info.get("log_copy")}')
    print(f'  meta: {meta_path}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
