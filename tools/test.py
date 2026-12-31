#!/usr/bin/env python3
"""Tests the tools that make packages and new apps: a few seconds, no build. Works on a copy and leaves nothing behind.

  tools/test.py"""
import json
import re
import shutil
import subprocess
import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOOD = dict(PackageID='0xC0', PartNumber='99000191AA', ApplicationName='Fuel Log', ViewProcess='fuel.exe', Version='7', VersionName='0.1.0-beta', Author='Someone', Summary='Beta. Fünf', IHU='3.1 3.2')
bad, tmp = {}, Path(tempfile.mkdtemp())


def check(name, ok, why=''):
    print('PASS' if ok else 'FAIL', name, *([str(why)[-600:]] * (not ok)), sep='  ')
    if not ok: bad[name] = why


def tool(*a):
    p = subprocess.run([sys.executable, *map(str, a)], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def package(name, conf={}, files={}, without=()):
    """-> folder, exit code, output of ihu-manifest.py"""
    d = tmp / name
    (d / 'qml').mkdir(parents=True)
    for f, b in {'fuel.exe': b'MZ', 'app_pane.png': b'p', 'icon.png': b'p', 'mini.png': b'p', 'tile.png': b'p', 'qml/main.qml': b'q', **files}.items():
        if f not in without: (d / f).write_bytes(b)
    (tmp / f'{name}.conf').write_text('; a remark\n' + ''.join(f'{k} = {v}   ; why\n' for k, v in {**GOOD, **conf}.items()), encoding='utf-8')
    return d, *tool(ROOT / 'tools/ihu-manifest.py', tmp / f'{name}.conf', d)


def manifests():
    d, code, said = package('good')
    raw = (d / 'ManifestFile.ini').read_bytes() if code == 0 else b''
    check('manifest: a good one', code == 0, said)
    t = raw.decode('utf-16') if raw else ''
    want = ['PackageID = 0x000000C0', 'PartNumber = "99000191AA"', 'ViewProcessName = "fuel.exe"', 'ApplicationVersion = 7', 'AppStatus = "Debug"', 'AppIcon = "tile.png"', 'BuildVersion = "v0.1.0-beta"']
    check('manifest: the start rules', raw[:2] == b'\xff\xfe' and '\r' not in t and 'service' not in t.lower() and all(w + '\n' in t for w in want), t[:900])
    store = json.loads((d / 'store.json').read_text(encoding='utf-8'))
    check('manifest: the store entry', store == {'version': '0.1.0-beta', 'summary': 'Beta. Fünf', 'author': 'Someone', 'ihu': ['3.1', '3.2']}, store)
    for name, said, args in [
        ('a service', 'no services', dict(conf={'ServiceProcessName1': 'fuel.exe'})), ('a service in small letters', 'no services', dict(conf={'serviceprocessname': 'fuel.exe'})),
        ('an unknown key', 'not known: Verson', dict(conf={'Verson': '8'})), ('an ID too low', 'outside', dict(conf={'PackageID': '0x4F'})), ('an ID too high', 'outside', dict(conf={'PackageID': '0x100'})),
        ('a bad part number', 'PartNumber', dict(conf={'PartNumber': '99000191A'})), ('no icon', 'mini.png is not in', dict(without=('mini.png',))), ('no program', 'fuel.exe is not in', dict(without=('fuel.exe',))),
        ('version 0', 'Version', dict(conf={'Version': '0'})), ('a version that is no number', 'Version', dict(conf={'Version': '1.2'})), ('an empty name', 'ApplicationName', dict(conf={'ApplicationName': ''})),
        ('too little memory', 'MemoryKB', dict(conf={'MemoryKB': '10239'})), ('too much memory', 'MemoryKB', dict(conf={'MemoryKB': '4194304'})),
        ('a category out of range', 'Category', dict(conf={'Category': '4'})), ('an audio priority out of range', 'AudioPriority', dict(conf={'AudioPriority': '4'})),
        ('a program without .exe', 'ViewProcess', dict(conf={'ViewProcess': 'fuel.bin'}, files={'fuel.bin': b'MZ'}, without=('fuel.exe',))),
        ('a program with a long name', 'ViewProcess', dict(conf={'ViewProcess': 'f' * 31 + '.exe'}, files={'f' * 31 + '.exe': b'MZ'}, without=('fuel.exe',))),
        ('a second program', 'helper.bin: a package holds one', dict(files={'qml/helper.bin': b'MZ\x90'}))]:
        d, code, out = package(name.replace(' ', '-'), **args)
        check(f'manifest refuses {name}', code and said in out and 'Traceback' not in out and not (d / 'ManifestFile.ini').exists(), out)
    long = 'f' * 30 + '.exe'
    d, code, out = package('limits', dict(Version='1', MemoryKB='4194303', Category='0', AudioPriority='3', ViewProcess=long), {long: b'MZ'}, ('fuel.exe',))
    check('manifest: the last values that the unit takes', code == 0, out)
    d, code, out = package('least-memory', dict(MemoryKB='10240'))
    check('manifest: the least memory that the unit takes', code == 0, out)


def a9():
    """ihu-a9-check.py on programs of a few instructions"""
    def exe(*halfwords):
        code = struct.pack(f'<{len(halfwords)}H', *halfwords)
        head = bytearray(b'MZ' + bytes(58) + struct.pack('<I', 64) + b'PE\0\0' + struct.pack('<HHIIIHH', 0x1C4, 1, 0, 0, 0, 224, 0) + bytes(224))
        struct.pack_into('<I', head, 64 + 52, 0x10000)
        f = tmp / 'a9.exe'
        f.write_bytes(head + b'.text\0\0\0' + struct.pack('<4I', len(code), 0x1000, len(code), len(head) + 40) + bytes(12) + struct.pack('<I', 0x60000020) + code)
        return tool(ROOT / 'tools/ihu-a9-check.py', f)
    POOL = (0x4801, 0x4770, 0xBF00, 0xBF00, 0x1234, 0x5678)      # ldr r0, [pc, #4]; bx lr; two nops; a constant
    for name, words in {'sdiv behind a constant': (*POOL, 0xFB90, 0xF0F1), 'sdivne': (0xBF18, 0xFB90, 0xF0F1), 'udiv': (0xFBB0, 0xF0F1), 'vfma': (0xEEA0, 0x0A81), 'vfmaeq': (0xBF08, 0xEEA0, 0x0A81), 'vfnms': (0xEE90, 0x0A81)}.items():
        code, out = exe(*words)
        check(f'a9 check refuses {name}', code and 'lacks' in out, out)
    code, out = exe(*POOL, 0xF000, 0xFB9A, 0xF7FF, 0xFFFE)       # two calls, one after the other
    check('a9 check: a good one', code == 0 and 'OK' in out, out)
    # 0xEEEEEEEF, "divided by 15", and the function behind it look like a vfma; at 0x11004 here
    for name, words, good in (('knows a constant that is loaded', (0x4800, 0x4770, 0xEEEF, 0xEEEE, 0x4A69), 1), ('refuses one that nothing loads', (0xBF00, 0x4770, 0xEEEF, 0xEEEE, 0x4A69), 0),
                              ('refuses one that code runs into', (0x4800, 0x3001, 0xEEEF, 0xEEEE, 0x4A69), 0)):
        code, out = exe(*words)
        check(f'a9 check {name}', (code == 0) == bool(good), out)
    code, out = tool(ROOT / 'tools/ihu-a9-check.py', tmp / 'nothing.exe')
    check('a9 check refuses a file that is not there', code and 'nothing.exe' in out, out)
    # a program that failed a check must be gone, or the next make takes it for good
    for m in ROOT.glob('apps/*/Makefile'):
        s = m.read_text()
        if 'ihu-check.py' in s and m.parent.name not in ('stopwatch', 'stopwatch-qml', 'slint-spike'): check(f'{m.parent.name}: a refused program is deleted', '.DELETE_ON_ERROR:' in s and 'ihu-a9-check.py' in s)


def usb():
    if not (ROOT / 'reference/vbf-usb-pack').exists() or not (ROOT / 'tools/ihu-usb-pack.py').exists(): return print('SKIP  usb: the packer is not here')
    pack = lambda d, *a: tool(ROOT / 'tools/ihu-usb-pack.py', d, tmp / 'out.vbf', '--version', 'AB', *a)
    d = package('usb')[0]
    code, out = pack(d)
    check('usb: a good one', code == 0 and re.search(r'HDD3\\Qt\\0x000000C0\\app\\qml\\main.qml', out) and b'AB' in (tmp / 'out.vbf').read_bytes()[:600], out)
    m = d / 'ManifestFile.ini'
    raw = m.read_bytes()
    (tmp / 'out.vbf').unlink()
    for name, said, change in [('a service', 'names a service', lambda: m.write_bytes(raw + 'ServiceProcessName1 = "x.exe"\n'.encode('utf-16-le'))),
                               ('a manifest in UTF-8', 'must be UTF-16LE', lambda: m.write_bytes(raw.decode('utf-16').encode())),
                               ('a name the unit may not take', 'unsupported characters', lambda: (d / 'a b.png').write_bytes(b'x')), ('no program', 'is not in', lambda: (d / 'fuel.exe').unlink())]:
        change()
        code, out = pack(d)
        check(f'usb refuses {name}', code and said in out and not (tmp / 'out.vbf').exists(), out)
        m.write_bytes(raw); (d / 'a b.png').unlink(missing_ok=True)


def slots():
    """ihu-slots.py writes the tables that were written by hand, and proven so, for Stopwatch, Files and NES Player before there was a kit"""
    import importlib.util
    spec = importlib.util.spec_from_file_location('slots', ROOT / 'tools/ihu-slots.py')
    s = importlib.util.module_from_spec(spec); spec.loader.exec_module(s)
    old = ['onWill', 'onDid', 'onFrame', 'onFull']             # those two had no onDraw
    names, entries, data = s.tables(s.read('kept(int,int,int) a\nlapped(int,int,int) b'), old)
    check('slots: three ints, as the Stopwatch had them', names == 'TileShell\\0onWill\\0\\0onDid\\0onFrame\\0onFull\\0onKept\\0onLapped' and
          entries == [(0, 0, 9), (1, 10, 6), (2, 17, 0), (3, 18, 5), (4, 24, 7), (5, 32, 6), (6, 39, 6), (7, 46, 8)] and
          data == [7, 0, 0, 0, 6, 14, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 44, 2, 10, 3, 0, 45, 2, 10, 4, 0, 46, 2, 10, 5, 0, 47, 2, 10, 6, 3, 48, 2, 10, 7, 3, 55, 2, 10,
                   43, 43, 43, 43, 43, 2, 2, 2, 2, 2, 2, 43, 2, 2, 2, 2, 2, 2, 0], (names, entries, data))
    names, entries, data = s.tables(s.read('asked(QString) a'), old)
    check('slots: a text, as Files had it', entries[-1] == (6, 39, 7) and
          data == [7, 0, 0, 0, 5, 14, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 39, 2, 10, 3, 0, 40, 2, 10, 4, 0, 41, 2, 10, 5, 0, 42, 2, 10, 6, 1, 43, 2, 10, 43, 43, 43, 43, 43, 10, 2, 0], (entries, data))
    names, entries, data = s.tables(s.read('pad(int,int) a\nplay(int,int) b\nact(int) c\ncopy(int,int) d\nremove(int,int) e'))
    check('slots: with onDraw, as NES Player had them', names == 'TileShell\\0onWill\\0\\0onDid\\0onDraw\\0onFrame\\0onFull\\0onPad\\0onPlay\\0onAct\\0onCopy\\0onRemove' and
          entries == [(0, 0, 9), (1, 10, 6), (2, 17, 0), (3, 18, 5), (4, 24, 6), (5, 31, 7), (6, 39, 6), (7, 46, 5), (8, 52, 6), (9, 59, 5), (10, 65, 6), (11, 72, 8)] and
          data == [7, 0, 0, 0, 10, 14, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 64, 2, 10, 3, 0, 65, 2, 10, 4, 0, 66, 2, 10, 5, 0, 67, 2, 10, 6, 0, 68, 2, 10,
                   7, 2, 69, 2, 10, 8, 2, 74, 2, 10, 9, 1, 79, 2, 10, 10, 2, 82, 2, 10, 11, 2, 87, 2, 10, 43, 43, 43, 43, 43,
                   43, 2, 2, 2, 2, 43, 2, 2, 2, 2, 43, 2, 2, 43, 2, 2, 2, 2, 43, 2, 2, 2, 2, 0], (names, entries, data))
    (tmp / 'own.c').write_text('void on_start(void)\n{\n}\nvoid on_shown(int shown) { }\nvoid on_beat(void);\n')
    (tmp / 'own.rs').write_text('#[no_mangle] pub extern "C" fn on_end() {}\n')
    (tmp / 'page.def').write_text('# a remark\nasked(QString)  app_ask   # more\n')
    code, out = tool(ROOT / 'tools/ihu-slots.py', tmp / 'page.def', tmp / 'slots.inc', tmp / 'own.c', tmp / 'own.rs')
    text = (tmp / 'slots.inc').read_text() if code == 0 else out
    check('slots: finds the moments an app has, in C and in Rust, and no declaration', all(f'm_{m})({a}) = on_{m};' in text for m, a in (('start', 'void'), ('shown', 'int'), ('end', 'void'))) and
          'm_beat)(void) = 0;' in text and 'm_draw)(void) = 0;' in text and 'app_ask(s1, (int)ihu_wcslen(s1))' in text, text)
    for name, said, line in [('a type it does not know', 'neither int nor QString', 'asked(double) f'), ('a line that is none', 'not "signal(types) function"', 'asked f'),
                             ("the kit's own signal", "the kit's own", 'wantsFullScreen() f'), ('a signal twice', 'twice', 'a() f\na() g')]:
        (tmp / 'bad.def').write_text(line)
        code, out = tool(ROOT / 'tools/ihu-slots.py', tmp / 'bad.def', tmp / 'bad.inc')
        check(f'slots refuses {name}', code and said in out, out)
    (tmp / 'own.c').write_text('void on_stop(void) {}')
    code, out = tool(ROOT / 'tools/ihu-slots.py', tmp / 'page.def', tmp / 'bad.inc', tmp / 'own.c')
    check('slots refuses a moment that is none', code and 'no moment' in out, out)


def new_app():
    """on a copy of the kit, since it adds to ids.md; `tools/trial.py` builds and runs what it makes"""
    kit = tmp / 'sensus-kit'
    shutil.copytree(ROOT, kit, ignore=shutil.ignore_patterns('build', 'target', 'dist', '__pycache__', 'lib'), symlinks=True)
    ids = kit / 'ids.md'      # 0xC0 and 0xC2 are free in the copy, whoever has them by now
    ids.write_text(re.sub(r'^\| `0xC[02]` .*\n', '', ids.read_text(), flags=re.M))
    make = lambda *a: tool(kit / 'skills/sensus-kit/scripts/new-app.py', *a)
    made = lambda: sorted(p.name for p in tmp.glob('sensus-*'))
    for name, said, args in [('no author', 'required', ('Fuel Log', '--id', '0xC0')), ("another app's ID", 'taken by Homebrew', ('Fuel Log', '--id', '0xC1', '--author', 'A')),
                             ('an ID of ours', 'taken by Stopwatch', ('Fuel Log', '--id', '0xB6', '--author', 'A')), ('an ID out of range', '0x50 to 0xFF', ('Fuel Log', '--id', '0x40', '--author', 'A')),
                             ('a name with signs', 'the name', ('Fuel/Log', '--id', '0xC0', '--author', 'A'))]:
        code, out = make(*args)
        check(f'new-app refuses {name}', code and said in out and made() == ['sensus-kit'], out)
    code, out = make('Fuel Log', '--id', '0xC0', '--author', 'Someone', '--summary', 'Counts litres')
    check('new-app: makes one', code == 0 and 'still names' not in out, out)
    if code: return
    app = tmp / 'sensus-fuel-log'
    check('new-app: one in C has nothing of Rust', not any((app / f).exists() for f in ('Cargo.toml', 'src', '.cargo')) and 'Rust' not in (app / 'THIRD-PARTY.md').read_text() + (app / 'AGENTS.md').read_text())
    read = lambda f: (app / f).read_text(encoding='utf-8')
    check('new-app: its names', all(t in read(f) for f, t in [('app.conf', 'ViewProcess     = fuellog.exe'), ('app.conf', '0x000000C0'), ('app.conf', 'PartNumber      = 99000192AA'), ('app.conf', 'Someone'),
                                                             ('README.md', '# Fuel Log for the Sensus'), ('README.md', 'Counts litres.'), ('qml/main.qml', 'text: "Fuel Log"'), ('LICENSE', 'Someone'),
                                                             ('.github/workflows/tests.yml', 'Someone/sensus-kit/.github/workflows/app.yml'), ('.gitmodules', 'path = kit')]), out)
    check('new-app: the ID is in the list', '| `0xC0` | Fuel Log | [sensus-fuel-log]' in (kit / 'ids.md').read_text())
    staged = subprocess.run(['git', '-C', str(app), 'status', '--porcelain'], capture_output=True, text=True).stdout
    check('new-app: a repository with all of it staged, the kit as its submodule, and no commit', 'A  kit\n' in staged and 'A  qml/main.qml' in staged and '??' not in staged, staged)
    for f in ('app_pane', 'icon', 'mini', 'tile'):
        size = subprocess.run(['magick', str(app / f'icons/{f}.png'), '-format', '%w %h %@', 'info:'], capture_output=True, text=True).stdout
        w, h, iw, ih = map(int, re.match(r'(\d+) (\d+) (\d+)x(\d+)', size).groups())
        want = {'app_pane': 84, 'icon': 84, 'mini': 80, 'tile': 176}[f]
        check(f'icons: {f} has its margin', (w, h) == (want,) * 2 and 0.5 < max(iw, ih) / want < 0.75, size)
    code, out = make('Fuel Log', '--id', '0xC2', '--author', 'A')
    check('new-app refuses a folder that is there', code and 'exists' in out, out)
    code, out = make('Fuel Book', '--id', '0xC0', '--author', 'A')
    check('new-app refuses the ID it has just given', code and 'taken by Fuel Log' in out, out)
    code, out = make('Loop', '--id', '0xC2', '--author', 'A', '--rust')
    check('new-app refuses a name that Rust needs', code and 'Rust has another use' in out and not (tmp / 'sensus-loop').exists(), out)
    code, out = make('Trip Log', '--id', '0xC2', '--author', 'Someone', '--rust')
    app = tmp / 'sensus-trip-log'
    check('new-app: one in Rust', code == 0 and 'name = "triplog"' in read('Cargo.toml') and 'name = "triplog"' in read('Cargo.lock') and "Rust's `core`" in read('THIRD-PARTY.md') and 'src/lib.rs' in read('AGENTS.md') and
          sorted(p.name for p in (app / 'host').iterdir()) == ['page.def'], out)


def cc():
    """ihu-cc.py: four nops wherever the system can hand over to our code"""
    F = '--target=thumbv7-pc-windows-msvc -mcpu=cortex-a9 -mthumb -mno-movt -O2 -ffreestanding'.split()
    def code(text, name='t.c', compiler='clang'):
        (tmp / name).write_text(text)
        n, out = tool(ROOT / 'tools/ihu-cc.py', compiler, *F, '-c', tmp / name, '-o', tmp / 'cc.o')
        if n: return n, out
        d = subprocess.run(['llvm-objdump', '-dr', '--no-show-raw-insn', '--no-leading-addr', tmp / 'cc.o'], capture_output=True, text=True).stdout
        return 0, [ln.split('@')[0].strip().split('\t')[0] if not ln.startswith('<') else ln for ln in d.splitlines() if ln.strip() and 'IMAGE_REL' not in ln]
    four = ['nop'] * 4
    n, c = code('int g(int); extern int (*p)(int);\nint f(int a) { return a > 3 ? p(a) + 1 : g(a) * 2; }\n')
    check('cc: at the start of a function', not n and c[c.index('<f>:') + 1:][:4] == four, c)
    calls = [k for k, x in enumerate(c) if x in ('bl', 'blx')]
    check('cc: after each call', not n and len(calls) == 2 and all(c[k + 1:k + 5] == four for k in calls), c)
    many = 'int g(int);\nint f(int a, int b) { switch (a) {\n' + ''.join(f'case {i}: b += g(b ^ {i * 7919 + 70001}); b *= g(b + {i}); break;\n' for i in range(60)) + '} return b; }\n'
    n, c = code(many)
    check('cc: a jump table grows with the code', not n and 'tbb' not in c and 'tbh' in c, c)
    far = 'float g(float);\nfloat f(float a) {\n' + ''.join(f'a = g(a * {i}.37f) + {i}.11f;\n' for i in range(400)) + 'return a; }\n'
    n, c = code(far)
    check('cc: constants that went out of reach', not n, c)
    # the finished program: a class of ours that keeps a function's address, once as clang alone makes it
    (tmp / 'v.c').write_text('int f(int a) { return a + 1; }\nint (*table[])(int) = { f };\nint start(int a) { return table[a](a); }\n')
    for name, compiler in (('refuses a program without them', ('clang',)), ('a good program', (sys.executable, ROOT / 'tools/ihu-cc.py', 'clang'))):
        subprocess.run([*map(str, compiler), *F, '-c', str(tmp / 'v.c'), '-o', str(tmp / 'v.o')], check=True)
        subprocess.run(['lld-link', '/machine:arm', '/subsystem:windows', '/entry:start', '/nodefaultlib', '/base:0x10000', '/fixed:no', f'/out:{tmp / "v.exe"}', str(tmp / 'v.o')], check=True, capture_output=True)
        n, out = tool(ROOT / 'tools/ihu-cc.py', '--check', tmp / 'v.exe')
        check(f'cc: {name}', bool(n) == (compiler == ('clang',)), out)
    # a library in two parts: Rust without LTO, where a static of another crate may be read wrongly
    for name, text in (('refuses Rust that is not one program', 'extern int _ZN3kit1XE; int f(void) { return _ZN3kit1XE; }'), ('Rust that is one', 'int _ZN3kit1XE; int f(void) { return _ZN3kit1XE; }')):
        d = tmp / name.replace(' ', '-')
        d.mkdir()
        (d / 'r.c').write_text(text)
        for a in (['-S', '-o', str(d / 'r.s')], ['-c', '-o', str(d / 'r.o')]): subprocess.run(['clang', *F, str(d / 'r.c'), *a], check=True)
        subprocess.run(['llvm-ar', 'rcs', str(d / 'r.lib'), str(d / 'r.o')], check=True)
        n, out = tool(ROOT / 'tools/ihu-cc.py', '--rust', d / 'r.lib', d / 'out.lib')
        check(f'cc: {name}', ('is not one program' in out) if 'refuses' in name else n == 0, out)
    n, c = code('int f( {')
    check('cc: an error of the compiler is one', n and 'error' in str(c), c)


try: manifests(); a9(); cc(); usb(); slots(); new_app()
finally: shutil.rmtree(tmp, ignore_errors=True)
sys.exit(bool(bad))
