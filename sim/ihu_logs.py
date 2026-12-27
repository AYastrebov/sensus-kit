#!/usr/bin/env python3
"""Does an app keep its logs as the homebrew apps of a unit agreed to (host/log.c)? For every app with the shared host.

  ihu_logs.py package-folder/ output-folder/      prints what is wrong; nothing, if nothing is

\\HDD3\\homebrew\\logs\\<App>\\view.log is this run, view.1.log to view.9.log are those before."""
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SIM = Path(__file__).resolve().parent / 'ihu-tile-sim.py'
LOGS = 'HDD3/homebrew/logs'
FIRST = re.compile(rb"==== (\w+) (view|held), 20\d\d-\d\d-\d\d \d\d:\d\d:\d\d UTC by the unit's clock, (\d+) s after the unit started\r\n")


def check(pkg, out):
    pkg, out = Path(pkg), Path(out)
    text = (pkg / 'ManifestFile.ini').read_bytes().decode('utf-16')
    pid = int(re.search(r'^PackageID\s*=\s*(\w+)', text, re.M)[1], 0)
    exe = pkg / re.search(r'^ViewProcessName\s*=\s*"([^"]+)"', text, re.M)[1]
    version = re.search(r'^BuildVersion\s*=\s*"v?([^"]+)"', text, re.M)[1]
    bad = []

    def run(where, uptime, *args, end=0.5):
        root = out / where
        (root / f'HDD3/Qt/0x{pid:08X}/data').mkdir(parents=True, exist_ok=True)
        (root / 'UH1').mkdir(exist_ok=True)
        p = subprocess.run([str(SIM), str(exe), '--id', hex(pid), '--root', str(root), '--uptime', str(uptime), '--exit-after', str(end), *args], capture_output=True, text=True, timeout=600)
        log = p.stdout + p.stderr
        with (out / f'{where}.txt').open('a') as f: f.write(f'---- {uptime} s after the start of the unit\n{log}')
        bad.extend(f'{where}: {ln}' for ln in log.splitlines() if re.search('PROBLEM|ERROR|panick', ln))
        if '[host] running' not in log and where != 'held': bad.append(f'{where}: the app does not run')
        apps = list((root / LOGS).glob('*')) if (root / LOGS).is_dir() else []
        return root, apps[0] if len(apps) == 1 else root / LOGS / 'nothing'

    def starts(folder, program='view'):
        """name of each file -> the seconds in its first line"""
        return {f.name: int(m[3]) if (m := FIRST.match(f.read_bytes())) and m[2].decode() == program else None for f in folder.glob(f'{program}*.log')}

    def runs():
        for i in range(12): root, app = run('runs', 1000 + 10 * i, end=2 if i == 11 else 0.5)     # the stick gets its copy after a second
        got, want = starts(app), {'view.log': 1110, **{f'view.{i}.log': 1110 - 10 * i for i in range(1, 10)}}
        if got != want: bad.append(f'twelve starts leave {got}')
        b = (app / 'view.log').read_bytes()
        if not re.fullmatch(rb'====[ -~]+\r\n(\[\d+\] [ -~]*\r\n)+', b): bad.append('a line is no plain text with the seconds in front')
        if m := FIRST.match(b):
            if m[1].decode() != app.name: bad.append('the folder and the first line name different apps')
        for stick, file in ((f'{app.name}.log', 'view.log'), (f'{app.name}-before.log', 'view.1.log')):
            f = root / 'UH1' / stick
            if not f.exists() or not f.read_bytes() or not (app / file).read_bytes().startswith(f.read_bytes()): bad.append(f'{stick} on the stick is not {file}')

    def stick():
        """the stick gets each byte of the log once: what is new is put at the end, the whole is not written again every ten seconds"""
        root = out / 'stick'
        (root / LOGS / 'Earlier').mkdir(parents=True)                        # so that the app's own folder is found by its name below
        (root / LOGS / 'Earlier').rmdir()
        root, app = run('stick', 1000, '--state', '0.3,3', '--state', '5,2', '--state', '15,3', end=28)     # the copy of second 21 has seven seconds, and the next one is at 31
        log = (out / 'stick.txt').read_text()
        mine, there = (app / 'view.log').read_bytes(), root / 'UH1' / f'{app.name}.log'
        got = there.read_bytes() if there.exists() else b''
        if not got or not mine.startswith(got) or b'hidden' not in got or got.count(b'shown') < 2: bad.append('stick: the log on the stick lacks what came in the first 21 seconds')
        wrote = int(m[1]) if (m := re.search(r'sim: (\d+) bytes written to sticks', log)) else 0
        if not len(got) <= wrote < len(got) * 5 // 4: bad.append(f'stick: {wrote} bytes were written for a log of {len(got)}')

    def elsewhere():
        (out / 'elsewhere/HDD3').mkdir(parents=True)
        (out / 'elsewhere/HDD3/homebrew').write_bytes(b'not a folder')
        for t in (1000, 1010): root, _ = run('elsewhere', t, end=2)
        got = starts(root / f'HDD3/Qt/0x{pid:08X}/data')
        if got != {'view.log': 1010, 'view.1.log': 1000}: bad.append(f'without the shared folder, the app keeps {got} in its own')
        if len(list((root / 'UH1').glob('*.log'))) != 2: bad.append('without the shared folder, the stick gets no logs')

    def unit():
        """the log says which unit it is, by the display driver, and whether what was only read in a 3.2 is left out"""
        for u, want in (('3.0', '[unit] IHU 3.0 (display driver SGX 1, RGX 0); what was only read in a 3.2 is left out'), ('3.2', '[unit] IHU 3.2, or 3.1 (display driver SGX 0, RGX 1)\r'),
                        ('none', '[unit] not known (display driver SGX 0, RGX 0); what was only read in a 3.2 is left out')):
            _, app = run(f'unit-{u}', 1000, '--unit', u)
            f = app / 'view.log'
            if not f.exists() or want not in f.read_bytes().decode('ascii', 'replace'): bad.append(f'unit {u}: the log has no {want.strip()!r}')

    def read():
        """another app reads the file at that moment: it cannot be moved, and nothing in it is lost"""
        run('read', 1000)
        _, app = run('read', 1010, '--fail', 'move')
        got = [int(m[3]) for m in FIRST.finditer((app / 'view.log').read_bytes())]
        if got != [1000, 1010] or len(list(app.iterdir())) != 1: bad.append(f'a log that cannot be moved has the runs {got}')

    def long():
        _, app = run('long', 1000, '--chatter', '1300', end=8)
        files = {f.name: f.read_bytes() for f in app.iterdir()}
        if sorted(files) != ['view.1.log', 'view.log'] or max(map(len, files.values())) > 513 * 1024: bad.append(f'a long run makes {({k: len(v) for k, v in files.items()})}')
        elif sum(v.count(b'something of Qt') for v in files.values()) != (out / 'long.txt').read_text().count('something of Qt'): bad.append('a long run loses lines')
        elif not FIRST.match(files['view.1.log']) or FIRST.match(files['view.log']): bad.append('the rest of a long run looks like a run of its own')

    def held():
        for _ in range(4): _, app = run('held', 80)
        if list(starts(app, 'held')) != ['held.log'] or len(starts(app)) != 3: bad.append(f'after three starts that failed there are {sorted(f.name for f in app.iterdir())}')

    def crash():
        """an error of the program is in the log and on the stick, with the place; one that is none is not; and the log says so without the list of DLLs too"""
        here = r'at %s\+[0-9a-f]+, called from ' % re.escape(exe.name)
        jobs = {'read': (['read'], [r'error c0000005: reads 000000[0-9a-f]{2}, at 000[0-9a-f]{5}, .* memory in use 50 %', here]),
                'jump': (['jump'], [r'error c0000005: runs 00000010, at 00000010,', r'at 00000010, called from ', r'perhaps through .*Qt5Core\.dll\+']),
                'thread': (['thread'], [r'error c0000005: reads ', here]),
                'no-list': (['read', '--without', 'toolhelp.dll'], [r'error c0000005: reads ']),
                'signal': (['signal'], []),
                # the unit's own code mends five errors, one of them again and again, and the sixth ends the app
                'mended': (['mended'] + 4 * ['--crash', '1.6,mended'] + 9 * ['--crash', '1.7,again'] + ['--crash', '2.5,read'], [r'error c0000005: reads 000000(?!44)[0-9a-f]{2}, ', here]),
                'both': (['both'], [r'error c0000005: reads ', here]),
                'list': (['read', '--fail', 'list'], [r'error c0000005: reads ']),
                'slow': (['signal', '--fail', 'slow', '--chatter', '1300'], [r'error c0000005: reads ', here])}
        # a crash ends its run by itself: the seconds are only the longest that a slow computer may take to get there
        def one(name):
            (kind, *more), want = jobs[name]
            where = f'crash-{name}'
            root = out / where
            (root / 'UH1').mkdir(parents=True)
            p = subprocess.run([str(SIM), str(exe), '--id', hex(pid), '--root', str(root), '--crash', f'1.5,{kind}', '--exit-after', '25' if name == 'slow' else '12', *more], capture_output=True, text=True, timeout=600)
            log = p.stdout + p.stderr
            (out / f'{where}.txt').write_text(log)
            files = [next(iter(d.glob(g)), None) for d, g in ((root / LOGS, '*/view.log'), (root / 'UH1', '*.log'))]
            got = [f.read_bytes().decode('ascii') if f else '' for f in files]
            if name == 'slow': got = [''.join(f.read_bytes().decode('ascii') for f in d.glob(g)) for d, g in ((root / LOGS, '*/*.log'), (root / 'UH1', '*.log'))]
            found = [f'{where}: no {w!r} in {n}' for w in want for n, t in zip(('the log', 'the copy on the stick'), got) if not re.search(w, t)]
            lines = got[0].count('[crash]')
            if not want and (lines or p.returncode): found.append(f'{where}: a signal is taken for an error')
            if name == 'mended' and got[0].count('error c0000005') != 6: found.append(f'{where}: {got[0].count("error c0000005")} errors in the log, not 6')
            if version not in got[0]: found.append(f'{where}: the log does not name the version, {version}')
            if want and name != 'list' and (p.returncode != 1 or 'was told of its error' not in log or 'in its handler' in log): found.append(f'{where}: the error does not go its way')
            if name == 'no-list' and lines != 1: found.append(f'{where}: {lines} lines')
            return found + [f'{where}: {ln}' for ln in log.splitlines() if 'PROBLEM' in ln]
        with ThreadPoolExecutor(4) as four: return [b for g in four.map(one, jobs) for b in g]

    with ThreadPoolExecutor(7) as pool:
        more = pool.submit(crash)
        for f in [pool.submit(g) for g in (runs, stick, elsewhere, unit, read, long, held)]: f.result()
        bad.extend(more.result())
    return bad


if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    found = check(*sys.argv[1:])
    print(*found, sep='\n')
    sys.exit(bool(found))
