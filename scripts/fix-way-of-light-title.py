#!/usr/bin/env python3
"""Correct the album's first track title without re-encoding or touching Stripe."""
import argparse, hashlib, os, runpy, shutil, tempfile, zipfile
from datetime import datetime
from pathlib import Path

OLD = "You're getting my way"
NEW = "You're getting in my way"
OLD_NAME = "01 - " + OLD + ".mp3"
NEW_NAME = "01 - " + NEW + ".mp3"
OLD_SHA = "98983d5ec44639044aafc122175db904e09550b2a85b6b48479520894cd19bd3"
NEW_SHA = "9f7b997151b018763c67260659847c13fc0b5fff89591301d70fd5b1a0c9f979"

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def retitle(raw):
    if digest(raw) != OLD_SHA:
        raise ValueError("Original track does not match the verified mastered MP3.")
    # This known ID3v2.3 tag has 11 padding bytes. Consume just three
    # for the extra "in " while leaving the tag length and all audio bytes unchanged.
    end=10+sum(raw[6+i] << (7*(3-i)) for i in range(4))
    before=b"\0"+OLD.encode()+b"\0"
    after=b"\0"+NEW.encode()+b"\0"
    extra=len(after)-len(before)
    if (raw[:6]!=b"ID3\x03\x00\x00" or raw[10:14]!=b"TIT2"
        or int.from_bytes(raw[14:18],"big")!=len(before)
        or raw[20:20+len(before)]!=before
        or raw[end-extra:end]!=b"\0"*extra):
        raise ValueError("Unexpected ID3 structure.")
    fixed=raw[:14]+len(after).to_bytes(4,"big")+raw[18:20]+after+raw[20+len(before):end-extra]+raw[end:]
    if len(fixed)!=len(raw) or fixed[end:]!=raw[end:] or digest(fixed)!=NEW_SHA:
        raise ValueError("Corrected tag did not pass bit-exact audio verification.")
    return fixed

def validate(path, tracks):
    with zipfile.ZipFile(path) as z:
        if len(z.infolist())!=len(tracks) or set(z.namelist())!=set(tracks):
            raise ValueError("Archive names do not match the verified tracklist.")
        for name,expected in tracks.items():
            sha=hashlib.sha256()
            with z.open(name) as f:
                for b in iter(lambda:f.read(1024*1024),b""):
                    sha.update(b)
            if sha.hexdigest()!=expected:
                raise ValueError("Track checksum mismatch: "+name)

def tmp_path(parent):
    fd,name=tempfile.mkstemp(prefix=".title-fix-",dir=parent)
    os.close(fd)
    return Path(name)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--archive",type=Path,default=Path.home()/".local/share/boxsignal/doodle-download/The-Way-of-Light-5-Tracks.zip")
    p.add_argument("--webroot",type=Path,default=Path.home()/"box-signal-preview")
    p.add_argument("--backup-root",type=Path,default=Path.home()/".local/share/boxsignal/site-backups")
    a=p.parse_args()
    archive=a.archive; root=a.webroot.resolve(); page=root/"the-way-of-light/index.html"
    if not archive.is_file() or not page.is_file() or archive.is_symlink() or page.is_symlink():
        raise ValueError("The installed album or live player is missing.")
    if archive.resolve().is_relative_to(root) or a.backup_root.resolve().is_relative_to(root):
        raise ValueError("Paid album and backups must stay private.")
    helper=Path(__file__).resolve().parent/"enable-way-of-light.py"
    newtracks=runpy.run_path(str(helper))["TRACKS"]
    if newtracks.get(NEW_NAME)!=NEW_SHA:
        raise ValueError("The corrected repository validator is missing.")
    oldtracks={(OLD_NAME if n==NEW_NAME else n):(OLD_SHA if n==NEW_NAME else h) for n,h in newtracks.items()}
    oldpage=page.read_bytes()
    old=OLD.encode(); new=NEW.encode()
    if oldpage.count(old)==2 and b'id="album-audio"' in oldpage:
        newpage=oldpage.replace(old,new)
    elif oldpage.count(new)==2 and oldpage.count(old)==0 and b'id="album-audio"' in oldpage:
        newpage=oldpage
    else:
        raise ValueError("Live album page differs from the expected player; no changes.")
    with zipfile.ZipFile(archive) as z:
        corrected=NEW_NAME in z.namelist()
    validate(archive,newtracks if corrected else oldtracks)
    if corrected and oldpage==newpage:
        print("The Way of Light title is already correct.")
        return
    backup=a.backup_root/("way-of-light-title-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    backup.mkdir(parents=True,mode=0o700)
    shutil.copy2(page,backup/"album-index.html")
    if not corrected:
        shutil.copy2(archive,backup/"original-album.zip")
        (backup/"original-album.zip").chmod(0o600)
    candidate=None; html_candidate=None; replaced=False
    try:
        if not corrected:
            candidate=tmp_path(archive.parent)
            with zipfile.ZipFile(archive) as src, zipfile.ZipFile(candidate,"w",compression=zipfile.ZIP_STORED) as dest:
                for name in oldtracks:
                    if name==OLD_NAME:
                        dest.writestr(NEW_NAME,retitle(src.read(name)))
                    else:
                        with src.open(name) as reader,dest.open(name,"w") as writer:
                            shutil.copyfileobj(reader,writer)
            candidate.chmod(0o600)
            validate(candidate,newtracks)
        html_candidate=tmp_path(page.parent)
        html_candidate.write_bytes(newpage)
        html_candidate.chmod(page.stat().st_mode & 0o777)
        if page.read_bytes()!=oldpage:
            raise ValueError("The player changed during the update. Retry.")
        if candidate is not None:
            os.replace(candidate,archive)
            replaced=True
        os.replace(html_candidate,page)
    except BaseException:
        if replaced:
            restore=tmp_path(archive.parent)
            shutil.copyfile(backup/"original-album.zip",restore)
            restore.chmod(0o600)
            os.replace(restore,archive)
        raise
    finally:
        for f in (candidate,html_candidate):
            if f is not None:
                f.unlink(missing_ok=True)
    print("Corrected track 01: "+NEW)
    print("Verified all five MP3s. Audio bytes unchanged; original ZIP privately backed up.")
    print("Live player updated; Stripe and streaming audio untouched.")
    print("Backup:",backup)

if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError,zipfile.BadZipFile) as e:
        raise SystemExit(str(e))
