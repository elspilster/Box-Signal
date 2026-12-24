#!/usr/bin/env python3
"""Publish the Animated Worlds gallery and its homepage links, preserving other live content."""
import argparse
from datetime import datetime
import os
from pathlib import Path
import shutil
import tempfile
import re
import hashlib

DESKTOP_ANCHOR = '<a href="https://mosswick.boxsignal.uk/">Mosswick Live</a>'
MOBILE_ANCHOR = '<a href="https://mosswick.boxsignal.uk/">MOSSWICK LIVE</a>'
DESKTOP_LINK = '<a href="/animated-worlds/">Animated Worlds</a>'
MOBILE_LINK = '<a href="/animated-worlds/">ANIMATED WORLDS</a>'
SECTION = ('<section class="below" id="animated-worlds" style="background:#182523;padding:34px 0">'
           '<div class="wrap"><h2 style="font-size:clamp(28px,4vw,44px);margin:10px 0">ANIMATED WORLDS</h2>'
           '<p>Watch three living model worlds: Mosswick Village, the City and the robot factory, all in continuous motion.</p>'
           '<p><a class="dino-button" href="/animated-worlds/">EXPLORE ANIMATED WORLDS →</a></p></div></section>')
FILES = ('index.html', 'media/mosswick.mp4', 'media/city.mp4', 'media/factory.mp4',
         'media/mosswick.webp', 'media/city.webp', 'media/factory.webp')

def patch_home(html):
    for anchor, link in ((DESKTOP_ANCHOR, DESKTOP_LINK), (MOBILE_ANCHOR, MOBILE_LINK)):
        if link not in html:
            if html.count(anchor) != 1:
                raise ValueError('Could not locate unique Mosswick navigation link. Homepage left unchanged.')
            html = html.replace(anchor, anchor + link, 1)
    if not re.search(r'<section\b[^>]*\bid=["\']animated-worlds["\']', html, re.I):
        match = re.search(r'<section\b[^>]*\bid=["\']factory["\'][^>]*>', html, re.I)
        if not match:
            match = re.search(r'<section\b[^>]*\bid=["\']mosswick-live["\'][^>]*>', html, re.I)
        if not match:
            raise ValueError('Could not identify a safe location for the gallery link.')
        end = html.find('</section>', match.end())
        if end == -1:
            raise ValueError('The existing section is incomplete; no changes made.')
        end += len('</section>')
        html = html[:end] + SECTION + html[end:]
    return html

def fingerprint(p):
    return hashlib.sha256(p.read_bytes()).digest()

def atomic_write(path, data, mode):
    fd, tmp = tempfile.mkstemp(prefix='.animated-worlds-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def validate(src):
    for name in FILES:
        f=src/name
        if not f.is_file() or f.stat().st_size<1000:
            raise ValueError('Missing/incomplete gallery asset: '+name)
        with f.open('rb') as stream:
            head=stream.read(16)
        if name.endswith('.mp4') and head[4:8]!=b'ftyp':
            raise ValueError('Not an MP4 video: '+name)
        if name.endswith('.webp') and not (head[:4]==b'RIFF' and head[8:12]==b'WEBP'):
            raise ValueError('Not a WebP image: '+name)
    if '<title>Animated Worlds — Box Signal</title>' not in (src/'index.html').read_text(encoding='utf-8'):
        raise ValueError('Invalid gallery HTML')

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,default=Path.home()/'box-signal-preview')
    ap.add_argument('--backup-dir',type=Path,default=Path.home()/'box-signal-backups')
    args=ap.parse_args()
    root=args.root.expanduser().resolve(); src=Path(__file__).resolve().parents[1]/'animated-worlds'
    home=root/'index.html'; dest=root/'animated-worlds'
    if not home.is_file():
        raise SystemExit('Live homepage not found. Nothing changed.')
    try:
        validate(src)
        original=home.read_bytes()
        changed=patch_home(original.decode('utf-8')).encode('utf-8')
        if dest.exists() and (not dest.is_dir() or any(not (dest/n).is_file() or fingerprint(dest/n)!=fingerprint(src/n) for n in FILES)):
            raise ValueError('A different Animated Worlds folder already exists; nothing overwritten.')
    except (OSError,UnicodeError,ValueError) as e:
        raise SystemExit(str(e))
    if changed!=original:
        args.backup_dir.mkdir(parents=True,exist_ok=True)
        backup=args.backup_dir/('index-before-animated-worlds-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.html')
        shutil.copy2(home,backup)
        print('Homepage backup:',backup)
    if not dest.exists():
        with tempfile.TemporaryDirectory(prefix='.animated-worlds-stage-',dir=root) as t:
            stage=Path(t)/'animated-worlds'; shutil.copytree(src,stage)
            stage.chmod(0o755)
            for x in stage.rglob('*'):
                x.chmod(0o755 if x.is_dir() else 0o644)
            stage.rename(dest)
    if changed!=original:
        atomic_write(home,changed,home.stat().st_mode&0o777)
    print('Animated Worlds published at https://boxsignal.uk/animated-worlds/')
    print('Only the new gallery and homepage links were added; no Caddy restart needed.')

if __name__=='__main__':
    main()
