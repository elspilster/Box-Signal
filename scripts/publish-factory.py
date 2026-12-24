#!/usr/bin/env python3
"""Publish only Factory and add its links to the existing Box Signal homepage.
Run from the Box-Signal staging repository; no Caddy restart is needed.
"""
import argparse
import os
from pathlib import Path
import re
import shutil
import tempfile
from datetime import datetime

LINK = '<a href="/factory/">Factory</a>'
SECTION = '<section class="below" id="factory" style="background:#192324;padding:34px 0"><div class="wrap"><h2 style="font-size:clamp(28px,4vw,44px);margin:10px 0">FACTORY</h2><p>Watch a miniature 3D robot factory in motion, or explore the floor and control the production line.</p><p><a class="dino-button" href="/factory/">VISIT FACTORY →</a></p></div></section>'

def patch_home(html):
    for anchor in ('<a href="/games/">Games</a>', '<a href="/games/">GAMES</a>'):
        if anchor + LINK not in html:
            if html.count(anchor) != 1:
                raise ValueError("Could not locate exactly one " + anchor + " anchor. Homepage left unchanged.")
            html = html.replace(anchor, anchor + LINK, 1)
    if not re.search(r'<section\b[^>]*\bid=["\']factory["\']', html, re.I):
        match = re.search(r'<section\b[^>]*\bid=["\']mosswick-live["\'][^>]*>', html, re.I)
        if match:
            i = html.find('</section>', match.end())
            if i == -1:
                raise ValueError('Mosswick section is incomplete.')
            i += len('</section>')
        else:
            match = re.search(r'<nav\b[^>]*class=["\']mobilemenu["\'][^>]*>.*?</nav>', html, re.I|re.S)
            if not match:
                raise ValueError('Cannot find a safe location for the Factory section.')
            i = match.end()
        html = html[:i] + SECTION + html[i:]
    return html

def atomic_write(path, data, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.factory-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(data)
        os.chmod(name, mode)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=Path.home() / 'box-signal-preview')
    p.add_argument('--backup-dir', type=Path, default=Path.home() / 'box-signal-backups')
    args = p.parse_args()
    repo = Path(__file__).resolve().parents[1]
    root = args.root.expanduser().resolve()
    source = repo / 'factory' / 'index.html'
    home = root / 'index.html'
    dest = root / 'factory' / 'index.html'
    if not source.is_file() or not home.is_file():
        raise SystemExit('Factory source or the existing live homepage is missing. Nothing changed.')
    original = home.read_bytes()
    factory = source.read_bytes()
    if b'<title>Factory ' not in factory or b'const stations=' not in factory or len(factory)<20000:
        raise SystemExit('Factory source did not pass the content check. Nothing changed.')
    if dest.exists() and dest.read_bytes() != factory:
        raise SystemExit('A different factory/index.html already exists. Nothing overwritten.')
    try:
        changed = patch_home(original.decode('utf-8')).encode('utf-8')
    except (UnicodeError, ValueError) as e:
        raise SystemExit(str(e))
    if changed != original:
        args.backup_dir.mkdir(parents=True, exist_ok=True)
        backup = args.backup_dir / ('index-before-factory-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '.html')
        shutil.copy2(home, backup)
        print('Homepage backup:', backup)
    if not dest.exists():
        atomic_write(dest, factory, 0o644)
    if changed != original:
        atomic_write(home, changed, home.stat().st_mode & 0o777)
    print('Factory published at /factory/; homepage links present.')
    print('Only factory/index.html and the homepage were touched. No Caddy restart required.')

if __name__ == '__main__':
    main()
