#!/usr/bin/env python3
"""Publish the album page and add its card without replacing unrelated live content."""
import argparse
import os
from datetime import datetime
from pathlib import Path
import shutil
import tempfile

def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.'+path.name+'.',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f: f.write(data)
        os.chmod(tmp,0o644)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def add_card(current, card, marker):
    if 'id="the-way-of-light"' in current:
        if current.count('id="the-way-of-light"') != 1:
            raise RuntimeError("Duplicate Way of Light cards")
        return current
    if current.count(marker)!=1:
        raise RuntimeError("Existing live page layout changed; no files published")
    return current.replace(marker,card+marker,1)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--webroot',type=Path,default=Path.home()/'box-signal-preview')
    parser.add_argument('--backup-dir',type=Path,default=Path.home()/'.local/share/boxsignal/site-backups')
    args=parser.parse_args()
    repo=Path(__file__).resolve().parent.parent
    assets=repo/'the-way-of-light'
    root=args.webroot.resolve()
    home=root/'index.html';shop=root/'shop/index.html'
    if not home.is_file() or not shop.is_file() or root.is_symlink():
        raise SystemExit('Expected existing Box Signal homepage and shop; no changes.')
    original_home=home.read_text(); original_shop=shop.read_text()
    new_home=add_card(original_home,(assets/'home-card.html').read_text(),'<section class="below" id="animated-worlds"')
    new_shop=add_card(original_shop,(assets/'shop-card.html').read_text(),'<section class="shelf" aria-labelledby="free-title">')
    new_shop=new_shop.replace('Original cartoons and Windows desktop downloads from Box Signal.','Original music, cartoons and Windows desktop downloads from Box Signal.')
    public_files={root/'the-way-of-light'/name:(assets/name).read_bytes() for name in ['index.html','cover.webp','independent.webp']}
    for path,data in list(public_files.items())+[(home,new_home.encode()),(shop,new_shop.encode())]:
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise SystemExit('Unexpected destination; no changes.')
    backup=args.backup_dir/('way-of-light-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    backup.mkdir(parents=True,mode=0o700)
    changed=[]
    updates=list(public_files.items())+[(home,new_home.encode()),(shop,new_shop.encode())]
    try:
        for path,data in updates:
            if path.exists() and path.read_bytes()==data:continue
            if path.exists():
                destination=backup/path.relative_to(root)
                destination.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(path,destination)
            atomic(path,data)
            changed.append(path)
    except Exception:
        for path in reversed(changed):
            saved=backup/path.relative_to(root)
            if saved.exists(): atomic(path,saved.read_bytes())
            else: path.unlink(missing_ok=True)
        raise
    print('The Way of Light page and listing published. Checkout remains unchanged until paid delivery is enabled.')
    print('Backups:',backup)
    print('https://boxsignal.uk/the-way-of-light/')
    print('https://boxsignal.uk/shop/#the-way-of-light')

if __name__=='__main__':main()
