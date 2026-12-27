#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Makes the landing page of an app from its app.conf and site/page.json, with the look in the kit's site/.

  ihu-site.py APP-FOLDER OUT-FOLDER [--repo OWNER/NAME]

The page is plain HTML with no script: index.html, style.css, fonts/, img/. GitHub Pages serves OUT-FOLDER as it is
(the kit's workflow pages.yml does that for an app on each push to main).

site/page.json, all texts in English; **bold**, `code` and [text](address) work in them:

  tint, ink, accent   three colours: the top of the page, the text, and links
  headline            the large line at the top; lead: one or two sentences under it
  hero                {"image": "images/x.png", "alt": "what it shows"}: the picture beside them
  does                list: what the app does
  know                list: what a user should know before using it
  shots               optional list of {"image", "alt", "caption"}: the pictures, in a row
  shots_note          optional sentence under that row's heading, such as whose game a picture shows
  car                 {"3.2": "...", "3.0 and 3.1": "..."}: what has run in a car, by IHU version
  install             optional list of further steps after the three that every app has
  licence             such as "MIT"; credits: optional sentence for the foot of the page
"""
import html, json, os, re, shutil, subprocess, sys
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent


def conf(app):
    got = {}
    for ln in (app / 'app.conf').read_text().splitlines():
        if m := re.match(r'\s*(\w+)\s*=\s*(.*?)\s*(;.*)?$', ln): got[m[1]] = m[2]
    return got


def text(s):
    """escaped, with **bold**, `code` and [text](address)"""
    s = html.escape(s, quote=False)
    s = re.sub(r'`([^`]+)`', r'<code>\1</code>', s)
    s = re.sub(r'\*\*([^*]+)\*\*', r'<b>\1</b>', s)
    return re.sub(r'\[([^\]]+)\]\((https?://[^)\s]+|#[\w-]+)\)', lambda m: f'<a href="{html.escape(html.unescape(m[2]))}">{m[1]}</a>', s)


def size(png):
    b = png.read_bytes()[:24]
    if b[:8] != b'\x89PNG\r\n\x1a\n': sys.exit(f'{png} is not a PNG')
    return int.from_bytes(b[16:20], 'big'), int.from_bytes(b[20:24], 'big')


def main():
    args = sys.argv[1:]
    repo = None
    if '--repo' in args: i = args.index('--repo'); repo = args[i + 1]; del args[i:i + 2]
    if len(args) != 2: sys.exit(__doc__)
    app, out = Path(args[0]).resolve(), Path(args[1]).resolve()
    c = conf(app)
    try: page = json.loads((app / 'site/page.json').read_text())
    except (OSError, ValueError) as e: sys.exit(f'site/page.json: {e}')
    missing = [k for k in ('headline', 'lead', 'hero', 'does', 'know', 'car', 'licence') if not page.get(k)]
    if missing: sys.exit(f'site/page.json lacks {", ".join(missing)}')
    if not repo: repo = os.environ.get('GITHUB_REPOSITORY')
    if not repo:
        url = subprocess.run(['git', '-C', str(app), 'remote', 'get-url', 'origin'], capture_output=True, text=True).stdout.strip()
        m = re.search(r'github\.com[:/]([^/]+/[^/]+?)(\.git)?$', url)
        repo = m[1] if m else f'{c.get("Author", "you")}/{app.name}'
    owner, name = repo.split('/', 1)
    source, live = f'https://github.com/{repo}', f'https://{owner.lower()}.github.io/{name}/'
    store = f'{owner}/sensus-apps'
    title, version = c['ApplicationName'], c['VersionName']

    if out.exists(): shutil.rmtree(out)
    (out / 'img').mkdir(parents=True)
    shutil.copy(KIT / 'site/style.css', out / 'style.css')
    shutil.copytree(KIT / 'site/fonts', out / 'fonts')
    (out / '.nojekyll').write_bytes(b'')
    shutil.copy(app / 'icons/icon.png', out / 'icon.png')

    def picture(p, lazy=True):
        src = app / p['image']
        if not src.is_file(): sys.exit(f'site/page.json names {p["image"]}, which is not there')
        if not p.get('alt'): sys.exit(f'site/page.json: {p["image"]} has no alt, the words for people who cannot see it')
        shutil.copy(src, out / 'img' / src.name)
        w, h = size(src)
        return f'<img{" loading=\"lazy\"" if lazy else ""} src="img/{src.name}" width="{w}" height="{h}" alt="{html.escape(p["alt"])}">'

    items = lambda k: '\n'.join(f'      <li>{text(i)}</li>' for i in page[k])
    shots = '\n'.join(f'    <figure>{picture(s)}<figcaption>{text(s.get("caption", ""))}</figcaption></figure>' for s in page.get('shots', []))
    car = page['car']
    more = ''.join(f'\n      <li>{text(i)}</li>' for i in page.get('install', []))
    colours = '; '.join(f'--{k}: {page[k]}' for k in ('tint', 'ink', 'accent') if re.fullmatch(r'#[0-9a-fA-F]{6}', page.get(k, '')))
    hero = picture(page['hero'], lazy=False)
    e = html.escape
    band = f'''<section class="shots" aria-labelledby="shots-h">
  <div class="wrap"><h2 id="shots-h">How it looks</h2>
  <p>From the PC simulator, which runs the same program that goes to the car. {text(page.get('shots_note', ''))}</p></div>
  <div class="strip" tabindex="0" role="region" aria-label="Pictures of the app, scroll sideways">
{shots}
  </div>
</section>
''' if shots else ''
    doc = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} for Volvo Sensus head units</title>
<meta name="description" content="{e(re.sub(r'[*`]', '', page['lead']))}">
<link rel="canonical" href="{live}">
<meta property="og:type" content="website">
<meta property="og:url" content="{live}">
<meta property="og:title" content="{e(title)} for Volvo Sensus head units">
<meta property="og:description" content="{e(re.sub(r'[*`]', '', page['lead']))}">
<meta property="og:image" content="{live}img/{Path(page['hero']['image']).name}">
<meta name="theme-color" content="{e(page.get('tint', '#d7bfff'))}">
<link rel="icon" href="icon.png" type="image/png">
<link rel="preload" href="fonts/display-800.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="style.css">
</head>
<body{f' style="{colours}"' if colours else ''}>
<a class="skip" href="#install">Skip to installing</a>

<div class="hero">
  <header class="bar wrap">
    <a class="name" href="./"><img src="icon.png" alt="" width="36" height="36">{e(title)}</a>
    <nav aria-label="Main">
      <a href="#does">What it does</a>
      <a href="#install">Install</a>
      <a href="{source}">GitHub</a>
    </nav>
  </header>
  <main class="wrap pitch">
    <div>
      <h1>{text(page['headline'])}</h1>
      <p class="lead">{text(page['lead'])}</p>
      <p class="actions"><a class="button" href="#install">Install it</a> <a class="button plain" href="{source}">View the source</a></p>
      <p class="note">Version {e(version)}, for Volvo Sensus head units (IHU {e(c.get('IHU', '3.2'))}). Unofficial: software like this can permanently damage a head unit. <a href="#car">See what has run in a car</a></p>
    </div>
    <figure>{hero}</figure>
  </main>
</div>

<section class="wrap" id="does">
  <div class="cols">
    <div>
      <h2>What it does</h2>
      <ul class="points">
{items('does')}
      </ul>
    </div>
    <div>
      <h2>Good to know</h2>
      <ul class="points">
{items('know')}
      </ul>
    </div>
  </div>
</section>

{band}
<section class="wrap" id="car">
  <h2>What has run in a car</h2>
  <div class="cols">
    <div class="scroll"><table>
      <thead><tr>{''.join(f'<th scope="col">IHU {e(k)}</th>' for k in car)}</tr></thead>
      <tbody><tr>{''.join(f'<td>{text(v)}</td>' for v in car.values())}</tr></tbody>
    </table></div>
    <div>
      <p>The simulator cannot show how an app installs, how it starts from the car's menu, or how fast it is on a unit.</p>
      <p>Use it only while parked, and at your own risk. If you try it, <a href="{source}/issues">say how it went</a> and which IHU version you have.</p>
    </div>
  </div>
</section>

<section class="wrap" id="install">
  <h2>Install it</h2>
  <div class="cols">
    <ol>
      <li>Install <a href="https://github.com/aaayd/SPAppstore#install">Homebrew</a>, aaayd’s app installer for the head unit. Read its warnings first.</li>
      <li>In Homebrew, open <b>Repositories</b>, choose <b>Add repository</b> and type <code>{e(store)}</code>.</li>
      <li>Open <b>Apps</b> and install <b>{e(title)}</b>, while parked.</li>{more}
    </ol>
    <div>
      <p>The app is listed for the IHU {e(c.get('IHU', '3.2'))}. <a href="https://github.com/{e(store)}#readme">What to know first</a>, above all with an IHU 3.0 or 3.1, is in the store’s README.</p>
      <p>Every version, with its package and <a href="{source}/blob/main/CHANGELOG.md">what changed</a>, is on the <a href="{source}/releases">releases page</a>.</p>
    </div>
  </div>
</section>

<footer>
  <div class="wrap">
    <p>{e(title)} is under the <a href="{source}/blob/main/LICENSE">{e(page['licence'])}</a> licence, with <a href="{source}/blob/main/THIRD-PARTY.md">other people’s parts</a>. Made with <a href="https://github.com/{e(owner)}/sensus-kit">sensus-kit</a>. {text(page.get('credits', ''))}</p>
    <p>Built on <a href="https://github.com/x119/OpenIHU">OpenIHU</a> by x119. Thanks to aaayd for Homebrew. Not affiliated with Volvo.</p>
  </div>
</footer>
</body>
</html>
'''
    (out / 'index.html').write_text(doc)
    print(f'{out}/index.html: {title} {version}, {len(page.get("shots", [])) + 1} pictures, for {live}')


if __name__ == '__main__':
    main()
