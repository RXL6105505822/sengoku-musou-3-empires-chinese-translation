#!/usr/bin/env python3
"""Create a *test-only* copy of rpcs3.exe that skips the SetProcessWorkingSetSize()
memory-check at startup.

Why this exists
---------------
RPCS3 v0.0.44-20769 starts with:

    if (!SetProcessWorkingSetSize(GetCurrentProcess(), 0x80000000, 0xC0000000))
        report_fatal_error("Not enough memory for RPCS3 process.");

When run from a low-integrity / restricted token (e.g. inside the DSH tool sandbox),
SetProcessWorkingSetSize() fails with Win32 error 1314 (ERROR_PRIVILEGE_NOT_HELD)
even though plenty of RAM is free, and RPCS3 shows a modal "Fatal Error" dialog and
never starts.  In a normal interactive user session the unmodified exe works fine
(see the user's 2026-12-14 run in the old install).

This script patches exactly one call in the official binary:
    RVA 0x80a767  call qword ptr [rip+0x2a6117b]   (SetProcessWorkingSetSize)
to
    mov eax, 1 ; nop
so the following `test eax,eax / je fatal` always takes the success path.

It does NOT change any emulation logic.  The patched binary is only for local
baseline testing inside the sandbox; the untouched official rpcs3.exe remains in
place, and normal users should always use the official binary.

Usage:
    python make_sandbox_patch.py [--src rpcs3.exe] [--dst rpcs3_sandbox_workaround.exe]
"""
import argparse
import hashlib
import os
import sys

# File offset of RVA 0x80a767 in rpcs3.exe build 0.0.44-20769-33afa21f.
# .text: VirtualAddress=0x1000, PointerToRawData=0x400  => file_off = rva - 0xC00
PATCH_RVA = 0x80A767
PATCH_FILE_OFF = PATCH_RVA - 0xC00
ORIGINAL = bytes.fromhex('ff157b11a602')          # call qword ptr [rip + 0x2a6117b]
PATCHED = bytes.fromhex('b80100000090')           # mov eax, 1 ; nop
EXPECTED_OFFICIAL_SHA256 = '04c88a4ace157e2e800b79467a678b39b6e70ab79024ec83701fba5d01438693'


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def main() -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    default_dir = os.path.normpath(os.path.join(here, '..', '..', 'work', 'rpcs3', 'rpcs3-v0.0.44-20769'))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--src', default=os.path.join(default_dir, 'rpcs3.exe'))
    ap.add_argument('--dst', default=os.path.join(default_dir, 'rpcs3_sandbox_workaround.exe'))
    ap.add_argument('--force', action='store_true', help='overwrite destination if it exists')
    args = ap.parse_args()

    if not os.path.isfile(args.src):
        print(f'ERROR: source not found: {args.src}', file=sys.stderr)
        return 2
    src_hash = sha256(args.src)
    print(f'source : {args.src}')
    print(f'sha256 : {src_hash}')
    if src_hash != EXPECTED_OFFICIAL_SHA256:
        print('WARNING: source sha256 does not match the official 0.0.44-20769-33afa21f build; '
              'refusing to patch an unknown binary.', file=sys.stderr)
        return 3
    if os.path.exists(args.dst) and not args.force:
        if sha256(args.dst) == sha256(args.src):
            pass
        print(f'ERROR: destination exists: {args.dst} (use --force)', file=sys.stderr)
        return 4

    with open(args.src, 'rb') as f:
        data = bytearray(f.read())
    actual = bytes(data[PATCH_FILE_OFF:PATCH_FILE_OFF + len(ORIGINAL)])
    if actual != ORIGINAL:
        print(f'ERROR: unexpected bytes at file offset {PATCH_FILE_OFF:#x}: {actual.hex()} '
              f'(expected {ORIGINAL.hex()})', file=sys.stderr)
        return 5
    data[PATCH_FILE_OFF:PATCH_FILE_OFF + len(PATCHED)] = PATCHED
    with open(args.dst, 'wb') as f:
        f.write(data)
    os.utime(args.dst, (os.path.getatime(args.src), os.path.getmtime(args.src)))
    print(f'patched: {args.dst}')
    print(f'patch  : RVA {PATCH_RVA:#x} (file {PATCH_FILE_OFF:#x}): {ORIGINAL.hex()} -> {PATCHED.hex()}')
    print(f'sha256 : {sha256(args.dst)}')
    print('NOTE: test-only workaround for low-integrity sandboxes; official rpcs3.exe is unchanged.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
