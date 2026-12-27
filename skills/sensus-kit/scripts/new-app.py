#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Makes a new tile app in a repository of its own, beside the kit: it builds and passes its tests.

  new-app.py "Fuel Log" --id 0xBC --author NAME [--summary "What it does."] [--owner GITHUB-NAME] [--to FOLDER]

The folder is ../sensus-fuel-log unless --to names another. The app is the kit's template/: a page with a button, a program that keeps a
number on the disk, and tests. The kit becomes its submodule kit/, pinned at the commit this kit is at. Nothing is committed and nothing
leaves this computer: the last lines say how to go on."""
import argparse
import datetime
import re
import shutil
import subprocess
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parents[3]
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('name')
ap.add_argument('--id', type=lambda s: int(s, 0), required=True)
ap.add_argument('--author', required=True, help='as people see it in the store')
ap.add_argument('--summary', default='A new app.')
ap.add_argument('--owner', help='the GitHub account of the repositories; the author, unless given')
ap.add_argument('--to', type=Path)
ap.add_argument('--trial', action='store_true', help='for tools/trial.py: an app to be thrown away, which gets no line in ids.md')
o = ap.parse_args()


def taken():
    """{id: who has it}, from ids.md"""
    return {int(m[1], 16): m[2].strip() for m in re.finditer(r'^\| `0x([0-9A-Fa-f]{2})` \| ([^|]+)\|', (KIT / 'ids.md').read_text(), re.M)}


if not re.fullmatch(r'[A-Za-z][A-Za-z0-9 ]{1,30}', o.name): sys.exit('the name: letters, digits and spaces, 2 to 31 of them')
if not 0x50 <= o.id <= 0xFF: sys.exit('the ID must be from 0x50 to 0xFF')
if o.id in taken() and not o.trial: sys.exit(f'{o.id:#x} is taken by {taken()[o.id]}: see ids.md')
slug = o.name.lower().replace(' ', '-')
exe, owner = slug.replace('-', ''), o.owner or o.author
app = (o.to or KIT.parent / f'sensus-{slug}').resolve()
if app.exists(): sys.exit(f'{app} exists')
if not o.summary.endswith('.'): o.summary += '.'
swap = {'@NAME@': o.name, '@ID@': f'0x{o.id:08X}', '@PART@': f'99{o.id:06d}AA', '@EXE@': exe, '@AUTHOR@': o.author, '@OWNER@': owner, '@SUMMARY@': o.summary,
        '@REPO@': app.name, '@VERSION@': '0.1.0-beta', '@YEAR@': str(datetime.date.today().year), '@LETTER@': o.name[0].upper()}

shutil.copytree(KIT / 'template', app)
for f in app.rglob('*'):
    if not f.is_file(): continue
    text = f.read_text(encoding='utf-8')
    for a, b in swap.items(): text = text.replace(a, b)
    if left := re.findall(r'@[A-Z]+@', text): sys.exit(f'{f} still names {left}')
    f.write_text(text, encoding='utf-8')
run = lambda *a, **k: subprocess.run(a, check=True, **k)
run(sys.executable, str(KIT / 'tools/ihu-icons.py'), str(app / 'icons/icon.svg'), str(app / 'icons'))
run('magick', '-background', 'none', '-density', '300', str(app / 'icons/icon.svg'), '-resize', '96x96', '-strip', str(app / 'qml/logo.png'))

# a repository with the kit pinned in kit/
git = lambda *a: subprocess.run(['git', '-C', str(app), *a], check=True, capture_output=True, text=True).stdout.strip()
kit = lambda *a: subprocess.run(['git', '-C', str(KIT), *a], capture_output=True, text=True).stdout.strip()
url = kit('remote', 'get-url', 'origin') or f'https://github.com/{owner}/sensus-kit'
git('init', '-q', '-b', 'main')
# the address for others is GitHub's; here the kit is taken from this folder, at the commit it is at
git('-c', 'protocol.file.allow=always', 'submodule', 'add', '-q', str(KIT), 'kit')
git('submodule', 'set-url', 'kit', url)
git('config', 'submodule.kit.url', str(KIT))
git('add', '-A')
dirty = kit('status', '--porcelain')

ids = KIT / 'ids.md'
if not o.trial: ids.write_text(ids.read_text().rstrip('\n') + f'\n| `0x{o.id:02X}` | {o.name} | [{app.name}](https://github.com/{owner}/{app.name}) |\n')
print(f'''{app}: {o.name}, 0x{o.id:02X}, with the kit at {kit("rev-parse", "--short", "HEAD")}{" (the kit has changes that are not committed: the pin lacks them)" if dirty else ""}

  cd {app}
  make test                   every line must say PASS
  git commit -m "{o.name}: the first version"
  gh repo create {owner}/{app.name} --public --source . --push     only when the maintainer says so

ids.md of the kit has the new ID: commit it there.''')
