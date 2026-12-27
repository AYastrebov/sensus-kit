#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Checks that an app is ready for a release, builds its package, and says what is left to do. Run it in the app's repository.

  release.py            checks, `make test`, `make dist`; changes nothing but build/ and dist/
  release.py --tag      then also makes the tag v<VersionName> here (signed, if git is set up so). It is not pushed.

Versions: `VersionName` in app.conf is 0.2.0-beta until a car has run that version, and 0.2.0 after a good report, as a new release.
`Version` is a whole number that goes up with every release: units compare it, and offer no update without it.
The tag is v<VersionName>. A tag that has a published package is never moved.
Channels are the branches of the store repository (sensus-apps): `beta` for a version that no car has confirmed, `main` for the others.
A push to the store's `main` reaches cars: ask the maintainer first, and before any push of a tag."""
import hashlib
import re
import subprocess
import sys
from pathlib import Path

app = Path.cwd()
if not (app / 'app.conf').exists() or not (app / 'kit/app.mk').exists(): sys.exit('run this in an app\'s repository: app.conf and kit/ are not here')
git = lambda *a, at=app: subprocess.run(['git', '-C', str(at), *a], capture_output=True, text=True).stdout.strip()
conf = lambda text, k: (re.search(rf'^{k}\s*=\s*([^;\n]*?)\s*(;.*)?$', text, re.M) or [None, None])[1]
now = (app / 'app.conf').read_text()
name, number, version, program = conf(now, 'ApplicationName'), conf(now, 'Version'), conf(now, 'VersionName'), conf(now, 'ViewProcess').removesuffix('.exe')
tag, bad = f'v{version}', []
print(f'{name} {version} ({number}), tag {tag}')

last = git('describe', '--tags', '--abbrev=0', '--match', 'v*')
if tag in git('tag').split(): bad.append(f'the tag {tag} is there already: a released version is never built again. Raise Version and VersionName in app.conf')
if not re.fullmatch(r'\d+\.\d+\.\d+(-beta)?', version or ''): bad.append(f'VersionName {version}: 0.2.0 or 0.2.0-beta')
if last:
    before = conf(git('show', f'{last}:app.conf'), 'Version')
    if before and int(number) <= int(before): bad.append(f'Version is {number}, and {last} had {before}: units offer no update unless it is higher')
if not re.search(rf'^## {re.escape(version)}\b', (app / 'CHANGELOG.md').read_text() if (app / 'CHANGELOG.md').exists() else '', re.M): bad.append(f'CHANGELOG.md has no heading "## {version}"')
if git('status', '--porcelain'): bad.append('there are changes that are not committed: the package must be the commit that gets the tag')
if (app / 'kit').is_symlink(): bad.append('kit/ is a link, not the pinned submodule')
elif git('status', '--porcelain', at=app / 'kit'): bad.append('kit/ has changes of its own: a release is built with a commit of the kit')
elif git('remote', at=app / 'kit') and not git('branch', '-r', '--contains', 'HEAD', at=app / 'kit'): bad.append('the commit of the kit in kit/ is on no branch of its remote: push the kit first, or nobody can build this')
if bad: sys.exit('Not ready:\n' + '\n'.join(f'  - {b}' for b in bad))

for target in ('test', 'dist'):
    print(f'make {target} ...', flush=True)
    p = subprocess.run(['make', target], capture_output=True, text=True)
    lines = [ln for ln in p.stdout.splitlines() if ln.startswith(('PASS', 'FAIL'))]
    if target == 'test': print(f'  {sum(ln.startswith("PASS") for ln in lines)} of {len(lines)} pass')
    if p.returncode or any(ln.startswith('FAIL') for ln in lines): sys.exit('\n'.join([ln for ln in lines if ln.startswith('FAIL')] or [p.stdout[-2000:], p.stderr[-2000:]]) + f'\nNot ready: make {target} fails')
if git('status', '--porcelain'): sys.exit('Not ready: the build changed files that git tracks:\n' + git('status', '--porcelain'))
package = app / f'dist/{program}-{version}.zip'
sha = lambda f: hashlib.sha256(f.read_bytes()).hexdigest()
print(f'  {package.relative_to(app)}  {package.stat().st_size} bytes  sha256 {sha(package)}')
print(f'  build/pkg/{program}.exe  sha256 {sha(app / "build/pkg" / (program + ".exe"))}   (GitHub\'s build must give the same)')
print(f'  kit at {git("rev-parse", "--short", "HEAD", at=app / "kit")}')

if '--tag' in sys.argv:
    p = subprocess.run(['git', 'tag', '-a', tag, '-m', f'{name} {version}'])
    if p.returncode: sys.exit(f'the tag was not made. If signing did not answer, unlock it and run: git tag -a {tag} -m "{name} {version}"')
    print(f'tagged {tag}')
beta = version.endswith('-beta')
auto = (app / '.github/workflows/release.yml').exists()
print(f'''
Ready. Left to do, each only when the maintainer says so:
  {"" if "--tag" in sys.argv else f"git tag -a {tag} -m \"{name} {version}\"" + chr(10) + "  "}git push origin main {tag}
  {"GitHub then builds and tests the tag and makes the release with the package (.github/workflows/release.yml): wait for it" if auto else f"gh release create {tag} {package.relative_to(app)} --title \"{name} {version}\" --notes-file <the part of CHANGELOG.md>" + (" --prerelease" if beta else "")}
  the store: add {"the package of that release" if auto else package.name} to the `{"beta" if beta else "main"}` branch of sensus-apps, as its AGENTS.md says{"" if beta else " (main reaches cars)"}''')
