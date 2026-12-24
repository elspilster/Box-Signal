#!/usr/bin/env python3
"""Publish separate 128 kbps streams from the verified purchased album.
No secret API credentials or paid archive enter the public webroot.
"""
import argparse, hashlib, os, re, runpy, shutil, stat, subprocess, tempfile, zipfile
from datetime import datetime
from pathlib import Path

PLAYER_URL = "https://boxsignal.uk/the-way-of-light/#player"
NAMES = ["01.mp3", "02.mp3", "03.mp3", "04.mp3", "05.mp3"]

def atomic(path, data, mode):
    fd, name = tempfile.mkstemp(prefix="."+path.name+".", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(name, mode)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)

def add_artist_link(page):
    if PLAYER_URL in page:
        return page
    # Use the existing Media Archive navigation link as the insertion point.
    matches = []
    for m in re.finditer(r"<a\b[^>]*>.*?</a\s*>", page, re.I | re.S):
        anchor = m.group()
        opening, _, rest = anchor.partition(">")
        name = re.sub(r"<[^>]*>", "", rest.rsplit("</", 1)[0]).strip()
        if re.fullmatch(r"Media\s+Archive", name, re.I) and re.search(
            r"""\bhref\s*=\s*(['"])(?:https://like3mad\.com/|/)?media\.html\1""", opening, re.I
        ):
            matches.append(m)
    if len(matches) != 1:
        raise ValueError("Could not identify exactly one Media Archive navigation link; no changes.")
    m = matches[0]
    cls = re.search(r"""\sclass\s*=\s*(['"])(.*?)\1""", m.group().partition(">")[0], re.I)
    style = " class=" + cls.group(1) + cls.group(2) + cls.group(1) if cls else ""
    return page[:m.end()] + '\n<a' + style + ' href="' + PLAYER_URL + '">The Way of Light</a>' + page[m.end():]

def duration(ffprobe, path):
    return float(subprocess.check_output([ffprobe, "-v", "error", "-show_entries",
        "format=duration", "-of", "default=nw=1:nk=1", str(path)], text=True).strip())

def encode(archive, track_names, output, ffmpeg, ffprobe):
    # The temporary source remains outside the public site at all times.
    with tempfile.TemporaryDirectory(prefix="source-", dir=output.parent) as work, zipfile.ZipFile(archive) as z:
        src = Path(work)/"source.mp3"
        for i, name in enumerate(track_names, 1):
            with z.open(name) as stream, src.open("wb") as f:
                shutil.copyfileobj(stream, f)
            target = output/f"{i:02}.mp3"
            subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                "-i", str(src), "-map", "0:a:0", "-map_metadata", "-1",
                "-vn", "-c:a", "libmp3lame", "-b:a", "128k", str(target)], check=True)
            if abs(duration(ffprobe, src)-duration(ffprobe,target)) > .2 or target.stat().st_size >= src.stat().st_size:
                raise ValueError("Encoded stream failed duration or size verification: "+name)
            target.chmod(0o644)
            print(f"Verified stream {i}/5: {name}", flush=True)
            src.unlink()

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--box-root", type=Path, default=Path.home()/"box-signal-preview")
    p.add_argument("--artist-root", type=Path, default=Path.home()/"Desktop/like3mad_dvd_site/like3mad_dvd_site")
    p.add_argument("--archive", type=Path, default=Path.home()/".local/share/boxsignal/doodle-download/The-Way-of-Light-5-Tracks.zip")
    p.add_argument("--backup-root", type=Path, default=Path.home()/".local/share/boxsignal/site-backups")
    a=p.parse_args()
    repo=Path(__file__).resolve().parent.parent
    box=a.box_root.resolve(); artist=a.artist_root.resolve()
    album=box/"the-way-of-light/index.html"; home=artist/"index.html"
    stream=album.parent/"listen-128"
    source=repo/"the-way-of-light/index.html"
    if not all(x.is_file() and not x.is_symlink() for x in (album,home,source,a.archive)):
        raise ValueError("Expected the installed Box Signal album, Like3 Mad homepage, repository player and private album ZIP. Nothing changed.")
    for x in (a.archive.resolve(),a.backup_root.resolve()):
        if x.is_relative_to(box) or x.is_relative_to(artist):
            raise ValueError("ZIP and backups must remain outside both public roots.")
    if stream.is_symlink() or (stream.exists() and (not stream.is_dir() or {n.name for n in stream.iterdir()} != set(NAMES) or any(not n.is_file() or n.is_symlink() for n in stream.iterdir()))):
        raise ValueError("Unexpected existing stream directory; nothing changed.")
    original_album=album.read_bytes(); original_home=home.read_bytes()
    new_home=add_artist_link(original_home.decode("utf-8")).encode("utf-8")
    new_album=source.read_bytes()
    if b'id="album-audio"' not in new_album or b'listen-128/01.mp3' not in new_album:
        raise ValueError("Repository player is missing.")
    ffmpeg=shutil.which("ffmpeg"); ffprobe=shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise ValueError("FFmpeg and FFprobe are required on BoxSignal. Nothing changed.")
    helpers=runpy.run_path(str(repo/"scripts/enable-way-of-light.py"))
    helpers["validate_archive"](a.archive)
    backup=a.backup_root/("way-of-light-player-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    backup.mkdir(parents=True,mode=0o700)
    (backup/"box-album.html").write_bytes(original_album)
    (backup/"like3mad-home.html").write_bytes(original_home)
    album_mode=stat.S_IMODE(album.stat().st_mode)
    home_mode=stat.S_IMODE(home.stat().st_mode)
    with tempfile.TemporaryDirectory(prefix="way-of-light-stream-",dir=backup) as tmp:
        built=Path(tmp)/"listen-128"; built.mkdir(mode=0o755)
        encode(a.archive,helpers["TRACKS"],built,ffmpeg,ffprobe)
        if {n.name for n in built.iterdir()}!=set(NAMES):
            raise ValueError("Unexpected stream set.")
        if album.read_bytes()!=original_album or home.read_bytes()!=original_home:
            raise ValueError("A homepage changed during encoding; nothing published. Re-run after reviewing.")
        old_stream=backup/"previous-stream"
        moved=False; published=False
        try:
            if stream.exists():
                os.rename(stream,old_stream); moved=True
            os.rename(built,stream); published=True
            atomic(album,new_album,album_mode)
            atomic(home,new_home,home_mode)
        except BaseException:
            atomic(album,original_album,album_mode)
            atomic(home,original_home,home_mode)
            if published:
                shutil.rmtree(stream)
            if moved:
                os.rename(old_stream,stream)
            raise
    print("Full album player published with separate 128 kbps streams.")
    print("The paid 320 kbps ZIP and Stripe shop service were not changed.")
    print("Artist homepage link added (or already present). Backups:",backup)
    print(PLAYER_URL)
    print("https://like3mad.com/")

if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError,subprocess.CalledProcessError) as e:
        raise SystemExit(str(e))
