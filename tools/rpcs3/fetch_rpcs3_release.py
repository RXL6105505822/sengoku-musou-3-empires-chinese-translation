#!/usr/bin/env python3
"""Fetch and verify an official RPCS3 Windows build from RPCS3/rpcs3-binaries-win.

The v0.0.44-20769 baseline uses tag `build-33afa21ffc9df88724b54fe610661dff569353ef`
(asset `rpcs3-v0.0.44-20769-33afa21f_win64_msvc.7z`).  This script resolves the
commit / release via the GitHub API, downloads the .7z and its .sha256, verifies
the digest, and extracts it with Windows bsdtar (`tar.exe`, supports 7z).

Usage:
  python tools/rpcs3/fetch_rpcs3_release.py                 # pinned v0.0.44-20769-33afa21f
  python tools/rpcs3/fetch_rpcs3_release.py --version 20769  # search a build number
  python tools/rpcs3/fetch_rpcs3_release.py --list           # print latest 20 release names

Requires only Python stdlib + bsdtar (tar.exe on Windows) + network to GitHub.
`curl.exe` may fail with schannel in some sandboxes; urllib is used instead.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_OUT = os.path.join(ROOT, 'work', 'rpcs3')
PINNED_SHORT = '33afa21f'
PINNED_VER = '0.0.44-20769'
UA = {'User-Agent': 'Mozilla/5.0 (rpcs3 baseline study)', 'Accept': 'application/vnd.github+json'}


def api_json(url: str):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def download(url: str, path: str, label: str = ''):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    req = urllib.request.Request(url, headers={'User-Agent': UA['User-Agent']})
    h = hashlib.sha256()
    total = 0
    with urllib.request.urlopen(req, timeout=180) as r, open(path, 'wb') as f:
        clen = int(r.headers.get('Content-Length') or 0)
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            h.update(chunk)
            total += len(chunk)
            if label and total % (8 << 20) < (1 << 20):
                print(f'  {label}: {total/1048576:.1f}/{clen/1048576:.1f} MiB', flush=True)
    print(f'  {label or os.path.basename(path)}: {total} bytes -> {path}')
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--version', help='build number to search, e.g. 20769 (default: pinned 0.0.44-20769)')
    ap.add_argument('--outdir', default=DEFAULT_OUT, help='download root (default work/rpcs3)')
    ap.add_argument('--list', action='store_true', help='list latest release names and exit')
    ap.add_argument('--no-extract', action='store_true', help='download/verify only')
    args = ap.parse_args()

    if args.list:
        rels = api_json('https://api.github.com/repos/RPCS3/rpcs3-binaries-win/releases?per_page=20')
        for x in rels:
            print(x['name'], '|', x['published_at'], '|', x['tag_name'])
        return 0

    if args.version:
        # releases list is not chronological; search pages for the version string
        found = None
        for page in range(1, 20):
            rels = api_json(f'https://api.github.com/repos/RPCS3/rpcs3-binaries-win/releases?per_page=100&page={page}')
            if not rels:
                break
            for x in rels:
                if args.version in x.get('name', ''):
                    found = x
                    break
            if found:
                break
        if not found:
            print(f'ERROR: build {args.version} not found in first 1900 releases; pass --version 0.0.44-20769 or use the pinned commit', file=sys.stderr)
            return 2
        release = found
    else:
        commit = api_json(f'https://api.github.com/repos/RPCS3/rpcs3/commits/{PINNED_SHORT}')
        full = commit['sha']
        print(f'commit {full}: {commit["commit"]["message"].splitlines()[0]} ({commit["commit"]["committer"]["date"]})')
        release = api_json(f'https://api.github.com/repos/RPCS3/rpcs3-binaries-win/releases/tags/build-{full}')

    print(f'release: {release["name"]} | {release["published_at"]} | {release["html_url"]}')
    asset = next((a for a in release['assets'] if a['name'].endswith('.7z')), None)
    if not asset:
        print('ERROR: no .7z asset', file=sys.stderr)
        return 3
    sha_asset = next((a for a in release['assets'] if a['name'].endswith('.sha256')), None)
    dl_dir = os.path.join(os.path.abspath(args.outdir), 'downloads')
    os.makedirs(dl_dir, exist_ok=True)
    arc = os.path.join(dl_dir, asset['name'])
    print(f'asset: {asset["name"]} ({asset["size"]} bytes)')
    digest = download(asset['browser_download_url'], arc, asset['name'])
    expected = ''
    if sha_asset:
        sha_path = arc + '.sha256'
        download(sha_asset['browser_download_url'], sha_path, asset['name'] + '.sha256')
        expected = open(sha_path, 'r', encoding='utf-8', errors='replace').read().strip().split()[0].lower()
    print(f'sha256: {digest}  expected: {expected or "(none)"}')
    if expected and digest != expected:
        print('ERROR: sha256 mismatch', file=sys.stderr)
        return 4

    if args.no_extract:
        return 0
    stem = os.path.splitext(asset['name'])[0]
    target = os.path.join(os.path.abspath(args.outdir), stem)
    if os.path.isdir(target) and os.listdir(target):
        print(f'target exists, not overwriting: {target}')
        return 0
    os.makedirs(target, exist_ok=True)
    tar = shutil.which('tar')
    if not tar:
        print('ERROR: tar.exe (bsdtar) not found; extract manually', file=sys.stderr)
        return 5
    rc = subprocess.call([tar, '-xf', arc, '-C', target])
    print(f'extracted -> {target} (tar exit {rc})')
    return rc


if __name__ == '__main__':
    raise SystemExit(main())
