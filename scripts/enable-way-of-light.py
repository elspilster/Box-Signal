#!/usr/bin/env python3
"""Activate the paid digital album only after validating its archive and Stripe link."""
import argparse, hashlib, json, os, re, shlex, shutil, subprocess, tempfile, time
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import zipfile

AMOUNT=499
FILENAME="The-Way-of-Light-5-Tracks.zip"
ROUTE="https://boxsignal.uk/shop/doodle-download?session_id={CHECKOUT_SESSION_ID}"
TRACKS={
"01 - You're getting in my way.mp3":"9f7b997151b018763c67260659847c13fc0b5fff89591301d70fd5b1a0c9f979",
"02 - Notice.mp3":"09476897063a54c3f65862c6a058d64089725621115c8c19ac18b67e8ad9dfb1",
"03 - The Way that we're going.mp3":"9d67f0f4b9e36ff9b1f83476812790f5df4ac9f1e547ff10b4835d5b018647b5",
"04 - Holy Fear.mp3":"69ca4178905b6f744dfd989a6e4862445df9815fc60756e6f4017707c88a026f",
"05 - Simple Ways.mp3":"f2c0653d416ef4fb768f0c50f824c66280577d731f391f2bfa5d742f4b6eca7f",
}
START="<!-- way-of-light-checkout:start -->"
END="<!-- way-of-light-checkout:end -->"

def validate_archive(path):
    with zipfile.ZipFile(path) as z:
        if set(z.namelist())!=set(TRACKS) or len(z.infolist())!=5:
            raise ValueError("ZIP must contain exactly the five mastered album MP3s.")
        for name,expected in TRACKS.items():
            h=hashlib.sha256()
            with z.open(name) as f:
                for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
            if h.hexdigest()!=expected: raise ValueError("Album track differs from verified master: "+name)

def load_key(env):
    for line in env.read_text().splitlines():
        if line.strip().startswith("STRIPE_RESTRICTED_KEY="):
            parts=shlex.split(line.split("=",1)[1],comments=True)
            if len(parts)==1 and re.fullmatch(r"rk_live_[A-Za-z0-9]+",parts[0]):return parts[0]
    raise ValueError("Existing live restricted Stripe key was not found; nothing changed.")

def verify_stripe(key, link, checkout):
    def get(path):
        req=Request("https://api.stripe.com/v1/"+path,headers={"Authorization":"Bearer "+key})
        try:
            with urlopen(req,timeout=12) as r: return json.load(r)
        except HTTPError as e:
            raise ValueError(f"Stripe read returned HTTP {e.code}; check Payment Links read access and link ID. Nothing changed.") from None
        except OSError:
            raise ValueError("Could not verify Stripe from this server. Nothing changed.") from None
    if link is None:
        cursor=None
        for _ in range(30):
            query="payment_links?active=true&limit=100"
            if cursor: query+="&starting_after="+cursor
            page=get(query)
            records=page.get("data") or []
            match=next((item for item in records if item.get("url")==checkout),None)
            if match:
                link=match.get("id")
                if not isinstance(link,str) or not re.fullmatch(r"plink_[A-Za-z0-9]+",link):
                    raise ValueError("Stripe returned an invalid payment link ID.")
                break
            if not page.get("has_more") or not records:break
            cursor=records[-1].get("id")
            if not isinstance(cursor,str) or not re.fullmatch(r"plink_[A-Za-z0-9]+",cursor):
                raise ValueError("Invalid Stripe pagination cursor.")
        if link is None:raise ValueError("No active Stripe payment link matches this exact checkout URL. Nothing changed.")
    p=get("payment_links/"+link)
    after=p.get("after_completion") or {}
    if (p.get("id")!=link or p.get("livemode") is not True or p.get("active") is not True
        or p.get("url")!=checkout or after.get("type")!="redirect"
        or (after.get("redirect") or {}).get("url")!=ROUTE):
        raise ValueError("Stripe link/URL/live mode or post-payment redirect does not match. Nothing changed.")
    if p.get("allow_promotion_codes") or (p.get("automatic_tax") or {}).get("enabled") or p.get("shipping_options"):
        raise ValueError("Checkout must have a fixed final total of £4.99: no promo codes, extra tax or shipping.")
    line=get("payment_links/"+link+"/line_items")
    rows=line.get("data") or []
    if len(rows)!=1 or line.get("has_more"):
        raise ValueError("Expected one album line item.")
    row=rows[0];price=row.get("price") or {}
    if (row.get("quantity")!=1 or row.get("amount_total")!=AMOUNT or price.get("currency")!="gbp"
        or price.get("unit_amount")!=AMOUNT or price.get("type")!="one_time"
        or (row.get("adjustable_quantity") or {}).get("enabled")):
        raise ValueError("Stripe checkout is not the one-off £4.99 album.")
    return link

def prepare_app(source):
    if "const wayOfLightConfig" in source: raise ValueError("Album support is already installed; do not replace it blindly.")
    edits=[
    ("{stripeKey, zip, digitalSignals, request = fetch}","{stripeKey, zip, digitalSignals, wayOfLight, request = fetch}"),
    ("    if (digitalSignals) products.set(digitalSignals.link, digitalSignals);","    if (digitalSignals) products.set(digitalSignals.link, digitalSignals);\n    if (wayOfLight) products.set(wayOfLight.link, wayOfLight);"),
    ("    createDownloadServer({stripeKey, zip, digitalSignals}).listen(8855, '127.0.0.1');",'''    const wayOfLightConfig = JSON.parse(await readFile(new URL('./way-of-light.json', import.meta.url), 'utf8'));
    const {link, amount} = wayOfLightConfig;
    if (!/^plink_[A-Za-z0-9]+$/.test(link) || link === paymentLink ||
        link === digitalSignals?.link || amount !== 499) {
        throw new Error('Invalid Way of Light payment configuration.');
    }
    const album = 'The-Way-of-Light-5-Tracks.zip';
    const albumZip = new URL('./' + album, import.meta.url);
    await stat(albumZip);
    const wayOfLight = {link, amount, filename: album, zip: albumZip};
    createDownloadServer({stripeKey, zip, digitalSignals, wayOfLight}).listen(8855, '127.0.0.1');''')]
    for old,new in edits:
        if source.count(old)!=1: raise ValueError("Existing download service differs from supported version; no changes.")
        source=source.replace(old,new,1)
    return source

def atomic(path,data,mode=0o600):
    fd,tmp=tempfile.mkstemp(prefix="."+path.name+".",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(data)
        os.chmod(tmp,mode);os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def ready():
    for _ in range(12):
        try:
            with urlopen("http://127.0.0.1:8855/shop/doodle-download",timeout=2): pass
        except HTTPError as e:
            if e.code==400 and e.read().decode()=="Open the download link from your Stripe payment confirmation.":return True
        except OSError:pass
        time.sleep(1)
    return False

def main():
    p=argparse.ArgumentParser()
    p.add_argument("album_zip",type=Path)
    p.add_argument("payment_link_or_url",help="Live buy.stripe.com link, or a plink_ ID followed by the URL")
    p.add_argument("checkout_url",nargs="?")
    a=p.parse_args()
    if a.checkout_url is None:
        a.checkout_url=a.payment_link_or_url
        a.payment_link=None
    else:
        a.payment_link=a.payment_link_or_url
    if (a.payment_link is not None and not re.fullmatch(r"plink_[A-Za-z0-9]+",a.payment_link)) or not re.fullmatch(r"https://buy\.stripe\.com/[A-Za-z0-9]+",a.checkout_url):
        raise ValueError("Supply the live HTTPS buy.stripe.com URL, optionally preceded by the payment-link ID.")
    root=Path.home()/"box-signal-preview"
    target=Path.home()/".local/share/boxsignal/doodle-download"
    shop=root/"shop/index.html"
    service=target/"download.mjs"
    node=Path.home()/".local/node22/bin/node"
    if a.album_zip.resolve().is_relative_to(root.resolve()) or target.resolve().is_relative_to(root.resolve()):
        raise ValueError("Paid archive must be outside public webroot.")
    if not all(x.is_file() for x in [a.album_zip,shop,service,node,target/"Doodle-A-Spot-of-Bother-Volume-1.zip",target/"Box-Signal-Image-Pack-01.zip",target/"digital-signals.json"]):
        raise ValueError("Existing shop service, album ZIP or installed listing is missing.")
    subprocess.run(["systemctl","--user","is-active","--quiet","doodle-download"],check=True)
    live_shop=shop.read_text()
    if live_shop.count(START)!=1 or live_shop.count(END)!=1:raise ValueError("Publish album listing first.")
    if (target/"way-of-light.json").exists() or (target/FILENAME).exists():
        raise ValueError("Album configuration already exists; inspect rather than overwriting.")
    validate_archive(a.album_zip)
    key=load_key(Path.home()/".config/boxsignal/doodle-download.env")
    a.payment_link=verify_stripe(key,a.payment_link,a.checkout_url)
    print("Stripe checkout verified:",a.payment_link)
    key=None
    ds=json.loads((target/"digital-signals.json").read_text())
    if ds["link"]==a.payment_link or a.payment_link in service.read_text():
        raise ValueError("Payment link must be unique to this album.")
    patched=prepare_app(service.read_text())
    new_shop=re.sub(re.escape(START)+r".*?"+re.escape(END),lambda m:START+"\n<a class=\"button\" href=\""+a.checkout_url+"\">Buy The Way of Light</a>\n<p>Your ZIP downloads in your browser after payment.</p>\n"+END,live_shop,count=1,flags=re.S)
    backup=target/("backup-way-of-light-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    backup.mkdir(mode=0o700)
    shutil.copy2(service,backup/"download.mjs")
    shutil.copy2(shop,backup/"shop-index.html")
    stage=backup/"candidate.mjs"
    atomic(stage,patched.encode())
    subprocess.run([str(node),"--check",str(stage)],check=True)
    tester=Path(__file__).resolve().parent/"test-way-of-light-download.mjs"
    subprocess.run([str(node),str(tester),str(stage)],check=True)
    try:
        fd,tmp=tempfile.mkstemp(prefix=".way-of-light-",dir=target)
        try:
            with os.fdopen(fd,"wb") as out,a.album_zip.open("rb") as src: shutil.copyfileobj(src,out)
            os.chmod(tmp,0o600)
            os.replace(tmp,target/FILENAME)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
        atomic(target/"way-of-light.json",(json.dumps({"link":a.payment_link,"amount":AMOUNT})+"\n").encode())
        atomic(service,patched.encode())
        subprocess.run(["systemctl","--user","restart","doodle-download"],check=True)
        if not ready():raise RuntimeError("Updated download service failed its local health test.")
        # The public button is enabled only after private file, verified Stripe link and server are ready.
        atomic(shop,new_shop.encode(),0o644)
    except BaseException:
        atomic(service,(backup/"download.mjs").read_bytes())
        atomic(shop,(backup/"shop-index.html").read_bytes(),0o644)
        (target/"way-of-light.json").unlink(missing_ok=True)
        (target/FILENAME).unlink(missing_ok=True)
        subprocess.run(["systemctl","--user","restart","doodle-download"],check=False)
        raise
    print("Album download is activated; existing products retained.")
    print("No live purchase was made. Verify the public listing and checkout before promoting it.")
    print("Backup:",backup)
    print("https://boxsignal.uk/shop/#the-way-of-light")

if __name__=="__main__":
    try:main()
    except (ValueError,RuntimeError, OSError,subprocess.CalledProcessError) as e:raise SystemExit(str(e))
