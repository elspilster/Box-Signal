#!/usr/bin/env python3
"""Install a separate local-mixing page, allowlisted for Oilfuel only.
Run on the physical BoxSignal server; does not touch the Bubbles DJ relay.
"""
import argparse, re, subprocess, tempfile, time
from pathlib import Path

BEGIN = '    # BEGIN BUBBLES OILFUEL EMBED'
END = '    # END BUBBLES OILFUEL EMBED'
BLOCK = '''    # BEGIN BUBBLES OILFUEL EMBED
    handle /studio-embed {
        header {
            -X-Frame-Options
            Content-Security-Policy "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; media-src blob:; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors https://oilfuel.co.uk https://www.oilfuel.co.uk"
            Referrer-Policy no-referrer
            X-Content-Type-Options nosniff
            Cache-Control no-store
            defer
        }
        root * /var/www/bubbles-dj-oilfuel
        rewrite * /index.html
        file_server
    }
    # END BUBBLES OILFUEL EMBED
'''
def patch(original):
    if original.count(BEGIN) or original.count(END):
        if original.count(BLOCK)==1 and original.count(BEGIN)==original.count(END)==1:
            return original
        raise ValueError('Existing Oilfuel embed configuration differs; inspect before changing.')
    matches=list(re.finditer(r'(?m)^dj\.like3mad\.com\s*\{\s*$', original))
    if len(matches)!=1: raise ValueError('Expected exactly one dj.like3mad.com site block.')
    start=matches[0].end()
    remaining=original[start:]
    end=re.search(r'(?m)^\}\s*$',remaining)
    if not end: raise ValueError('Cannot identify the end of the Bubbles DJ site block.')
    site=remaining[:end.start()]
    if 'frame-ancestors \'none\'' not in site or not re.search(r'(?im)^\s*X-Frame-Options\s+DENY\s*$',site):
        raise ValueError('Existing Bubbles DJ security headers differ; no changes made.')
    if '/studio-embed' in site: raise ValueError('Existing embed route; no changes made.')
    return original[:start]+'\n'+BLOCK+original[start:]
def run(*args,**kw):return subprocess.run(args,check=True,**kw)
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--dry-run',type=Path,help='Test Caddyfile patch without sudo or changes')
    args=p.parse_args()
    if args.dry_run:
        print(patch(args.dry_run.read_text()));return
    src=Path(__file__).resolve().parent.parent/'bubbles-dj-oilfuel'/'index.html'
    if not src.is_file() or 'Oilfuel mixing studio' not in src.read_text():raise ValueError('Missing mixer page.')
    conf='/etc/caddy/Caddyfile'
    original=run('sudo','cat',conf,capture_output=True,text=True).stdout
    candidate=patch(original)
    # Site content is entirely public; no DJ account data is accessed.
    with tempfile.TemporaryDirectory(prefix='bubbles-oilfuel-') as d:
        file=Path(d)/'Caddyfile';file.write_text(candidate)
        backup=conf+'.before-oilfuel-'+time.strftime('%Y%m%d-%H%M%S')
        if candidate!=original:
            run('sudo','cp','-p',conf,backup)
            remote=run('sudo','mktemp','/etc/caddy/Caddyfile.oilfuel.XXXXXX',capture_output=True,text=True).stdout.strip()
            try:
                run('sudo','install','-m','0644',str(file),remote)
                run('sudo','caddy','validate','--config',remote,'--adapter','caddyfile')
                if run('sudo','cat',conf,capture_output=True,text=True).stdout!=original:
                    raise ValueError('Caddyfile changed concurrently. Aborting.')
                run('sudo','install','-d','-m','0755','/var/www/bubbles-dj-oilfuel')
                run('sudo','install','-m','0644',str(src),'/var/www/bubbles-dj-oilfuel/index.html')
                run('sudo','cp',remote,conf)
                try:run('sudo','systemctl','reload','caddy')
                except subprocess.CalledProcessError:
                    run('sudo','cp','-p',backup,conf)
                    run('sudo','systemctl','reload','caddy')
                    raise
            finally:run('sudo','rm','-f',remote)
            print('Caddy backup:',backup)
        else:
            run('sudo','install','-d','-m','0755','/var/www/bubbles-dj-oilfuel')
            run('sudo','install','-m','0644',str(src),'/var/www/bubbles-dj-oilfuel/index.html')
        print('Oilfuel mixer installed. Check https://dj.like3mad.com/studio-embed')
        print('Existing studio, accounts and relay were not modified.')
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,subprocess.CalledProcessError) as e:raise SystemExit(str(e))
