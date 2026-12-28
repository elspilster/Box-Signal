#!/usr/bin/env python3
"""Publish the PDF and add a link to the installed album page, preserving local edits."""
import argparse, os, stat, tempfile
from pathlib import Path
from datetime import datetime
NAME='Like3-Mad-The-Way-of-Light-Press-Release.pdf'
LINK='<p class="album-download-note"><a href="'+NAME+'">Read the press release (PDF)</a></p>'
def atomic(path,data,mode):
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.'+path.name+'.')
    try:
        with os.fdopen(fd,'wb') as f: f.write(data)
        os.chmod(tmp,mode)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--box-root',type=Path,default=Path.home()/'box-signal-preview')
    parser.add_argument('--backup-root',type=Path,default=Path.home()/'.local/share/boxsignal/site-backups')
    args=parser.parse_args()
    root=args.box_root.resolve()
    backup_root=args.backup_root.resolve()
    album=root/'the-way-of-light'/'index.html'
    target=album.parent/NAME
    source=Path(__file__).resolve().parent.parent/'the-way-of-light'/NAME
    if not album.is_file() or album.is_symlink() or target.is_symlink() or album.parent.is_symlink():
        raise SystemExit('Expected installed album directory not found; nothing changed.')
    if backup_root.is_relative_to(root): raise SystemExit('Backup must be outside public site.')
    pdf=source.read_bytes()
    if not pdf.startswith(b'%PDF-') or b'%%EOF' not in pdf[-64:]: raise SystemExit('Invalid PDF.')
    original=album.read_bytes()
    html=original.decode('utf-8')
    if 'The Way of Light' not in html: raise SystemExit('Album title missing; nothing changed.')
    if NAME not in html:
        marker='<section class="player"'
        if html.count(marker)!=1: raise SystemExit('Could not locate the album player; nothing changed.')
        html=html.replace(marker,LINK+'\n'+marker,1)
    if target.exists() and not target.is_file(): raise SystemExit('PDF path is not a regular file.')
    old=target.read_bytes() if target.exists() else None
    mode=stat.S_IMODE(album.stat().st_mode)
    oldmode=stat.S_IMODE(target.stat().st_mode) if old is not None else 0o644
    if old==pdf and html.encode()==original:
        print('Already published.'); return
    backup=backup_root/('way-of-light-press-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    backup.mkdir(parents=True,mode=0o700)
    (backup/'index.html').write_bytes(original)
    if old is not None: (backup/NAME).write_bytes(old)
    try:
        atomic(target,pdf,0o644)
        atomic(album,html.encode('utf-8'),mode)
    except BaseException:
        if old is None: target.unlink(missing_ok=True)
        else: atomic(target,old,oldmode)
        raise
    print('Published press release; backup:',backup)
    print('https://boxsignal.uk/the-way-of-light/'+NAME)
if __name__=='__main__': main()
