#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Does the kit still make apps that work? Makes one in C and one in Rust with new-app.py, builds them against this kit as it is now, runs their
tests in the simulator, and throws them away. The one in Rust then gets the program of tools/rust-trial/, which uses each part of the crate rust/.
One to two minutes. Every line must say PASS; the kit's own test of host/, rust/, app.mk, both templates and sim/.

  tools/trial.py [--keep]      --keep leaves the apps in build/trial for a look

kit/ of an app is the last commit of this kit: after a change of the crate's name or version, commit before this."""
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
keep = '--keep' in sys.argv
tmp = KIT / 'build/trial' if keep else Path(tempfile.mkdtemp())
shutil.rmtree(tmp, ignore_errors=True)


def make(app, what):
    p = subprocess.run(['make', '-C', str(app), what, f'KIT={KIT}'], capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def tests(app, name, want):
    """-> did all `want` of them pass"""
    code, out, err = make(app, 'test')
    lines = [ln for ln in out.splitlines() if ln.startswith(('PASS', 'FAIL'))]
    good = not code and len(lines) == want and all(ln.startswith('PASS') for ln in lines)
    print(*(f'{ln[:4]}  {name}: {ln[4:].strip()}' for ln in lines), *([] if good else [out[-3000:], err[-3000:], f'FAIL  {name}: {len(lines)} results of {want}, exit code {code}']), sep='\n', flush=True)
    return good


def trial(name, *flags):
    app = tmp / f'sensus-trial-app{"-rust" * bool(flags)}'
    p = subprocess.run([sys.executable, str(KIT / 'skills/sensus-kit/scripts/new-app.py'), 'Trial App', '--id', '0xB7', '--author', 'Nobody', '--trial', '--to', str(app), *flags], capture_output=True, text=True)
    if p.returncode: print(f'FAIL  {name}: new-app.py  {p.stdout}{p.stderr}'); return False
    if not tests(app, name, 9): return False
    code, out, err = make(app, 'dist')
    good = not code and (app / 'dist/trialapp-0.1.0-beta.zip').exists()
    print(f'PASS  {name}: dist' if good else f'FAIL  {name}: dist  {out[-800:]}{err[-800:]}', flush=True)
    # what a build changes must not be in the repository: Cargo.lock too
    left = subprocess.run(['git', '-C', str(app), 'diff', '--name-only', '--ignore-submodules'], capture_output=True, text=True).stdout.split()
    if left: print(f'FAIL  {name}: the build changed {left}'); return False
    if not good or not flags: return good
    shutil.copytree(KIT / 'tools/rust-trial', app, dirs_exist_ok=True, copy_function=shutil.copy)      # with the time of now, or make and cargo see nothing new
    page = app / 'qml/main.qml'
    page.write_text(page.read_text().replace('signal counted(int number)', 'signal counted(int number)\n    signal named(string name)\n    signal placed2(int a, int b)\n    signal played(int n)\n    property string said: ""'))
    return tests(app, 'crate', 7)


try:
    with ThreadPoolExecutor(2 if (os.cpu_count() or 1) >= 8 else 1) as pool: good = list(pool.map(lambda a: trial(*a), (('C',), ('Rust', '--rust'))))
    sys.exit(not all(good))
finally:
    if not keep: shutil.rmtree(tmp, ignore_errors=True)
