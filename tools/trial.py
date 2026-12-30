#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Does the kit still make an app that works? Makes one with new-app.py from template/, builds it against this kit as it is now,
runs its tests in the simulator, and throws it away. The same again with the program of tools/rust-trial/, which uses the crate rust/.
About a minute. Every line must say PASS; the kit's own test of host/, rust/, app.mk, template/ and sim/.

  tools/trial.py [--keep]      --keep leaves the app in build/trial for a look"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
keep = '--keep' in sys.argv
tmp = KIT / 'build/trial' if keep else Path(tempfile.mkdtemp())
shutil.rmtree(tmp, ignore_errors=True)
app = tmp / 'sensus-trial-app'
try:
    p = subprocess.run([sys.executable, str(KIT / 'skills/sensus-kit/scripts/new-app.py'), 'Trial App', '--id', '0xB7', '--author', 'Nobody', '--trial', '--to', str(app)], capture_output=True, text=True)
    if p.returncode: sys.exit(f'FAIL  new-app.py  {p.stdout}{p.stderr}')
    p = subprocess.run(['make', '-C', str(app), 'test', f'KIT={KIT}'], capture_output=True, text=True)
    lines = [ln for ln in p.stdout.splitlines() if ln.startswith(('PASS', 'FAIL'))]
    print(*lines, sep='\n')
    if p.returncode or len(lines) != 8 or any(ln.startswith('FAIL') for ln in lines):
        print(p.stdout[-3000:], p.stderr[-3000:], sep='\n')
        sys.exit(f'FAIL  the trial app: {len(lines)} results, exit code {p.returncode}')
    p = subprocess.run(['make', '-C', str(app), 'dist', f'KIT={KIT}'], capture_output=True, text=True)
    print('PASS  dist' if not p.returncode and (app / 'dist/trialapp-0.1.0-beta.zip').exists() else f'FAIL  dist  {p.stdout[-800:]}{p.stderr[-800:]}')
    if p.returncode: sys.exit(1)
    # the same app with a program in Rust. Its kit/ is the last commit of this kit, and KIT= must bring the crate as it is now
    for d in ('host', 'build'): shutil.rmtree(app / d)
    shutil.copytree(KIT / 'tools/rust-trial', app, dirs_exist_ok=True)
    page = app / 'qml/main.qml'
    page.write_text(page.read_text().replace('signal counted(int number)', 'signal counted(int number)\n    signal named(string name)\n    signal placed2(int a, int b)\n    property string said: ""'))
    p = subprocess.run(['make', '-C', str(app), 'test', f'KIT={KIT}'], capture_output=True, text=True)
    lines = [ln for ln in p.stdout.splitlines() if ln.startswith(('PASS', 'FAIL'))]
    print(*lines, sep='\n')
    if p.returncode or len(lines) != 5 or any(ln.startswith('FAIL') for ln in lines):
        print(p.stdout[-3000:], p.stderr[-3000:], sep='\n')
        sys.exit(f'FAIL  the trial app in Rust: {len(lines)} results, exit code {p.returncode}')
finally:
    if not keep: shutil.rmtree(tmp, ignore_errors=True)
