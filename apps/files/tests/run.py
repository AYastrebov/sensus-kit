#!/usr/bin/env python3
"""Runs the built program in sim/ihu-tile-sim.py, src/files.rs on this computer, and the page in the PC's Qt 6 together with the real ARM program.

  run.py package-folder/ output-folder/

It does not show that a car accepts the app, that Qt 5.1 loads the QML, or how the unit's own disk calls behave."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

for k in ('QT_SCALE_FACTOR', 'QT_SCREEN_SCALE_FACTORS', 'QT_FONT_DPI'):
    os.environ.pop(k, None)                               # the desktop's own scaling
os.environ['QT_ENABLE_HIGHDPI_SCALING'] = '0'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
pkg, out = Path(sys.argv[1]), Path(sys.argv[2])
APP = Path(__file__).resolve().parents[1]
SIM = APP.parents[1] / 'sim/ihu-tile-sim.py'
sys.path.insert(0, str(SIM.parent))
import ihu_logs  # noqa: E402
import ihu_loop  # noqa: E402
import ihu_trouble  # noqa: E402
OWN = 'HDD3/Qt/0x000000BA/data/files'
LIFE = '--state 0.3,3 --signal 1,wantsFullScreen --state 2,3 --state 3,2 --state 4,3 --signal 4.2,asked,list|\\UH10 --signal 5,asked,copy|\\UH10|\\SD\\a.txt|\\SD\\deep --signal 6,asked,delete|\\UH10\\marked --signal 6.5,asked,delete --exit-after 8 '
SEEN = ['place 8,320 748 x 576, free from 8,499, state 3', 'asking for full screen', 'state 4', 'hidden', 'first frame', "tile text 'Files'", 'copy ends: 2 files, 0 left out, error 0', 'delete ends: 0 files, 0 left out, error 0', '"what":"delete","files":0,"items":0']
SCENES = {
    'a9': (LIFE + '--cpu a9', 0, SEEN),
    'a15': (LIFE + '--cpu a15', 0, SEEN),
    'no-hmi': ('--without iviextension.dll --exit-after 3', 0, ['IVIExtension.dll: error', 'state 4', 'first frame']),
    'memory': ('--fail memory --state 0.3,3 --signal 2.5,asked,list|\\UH10 --exit-after 8', 3, ['[files] out of memory, or failed twice']),
    'thread': ('--fail thread --state 0.3,3 --signal 1,asked,list|\\UH10 --signal 2,asked,delete|\\UH10\\x --exit-after 4', 0, ['no thread', '"error":8', '"end":true']),
    'full': ('--free 1 --state 0.3,3 --signal 1,asked,copy|\\UH10|\\SD\\big.bin --exit-after 3', 0, ['error 112']),
    # closed in the middle of a copy
    'closed': ('--state 0.3,3 --signal 1,asked,copy|\\UH10|\\SD\\huge.bin --close-at 1.5', 0, ['copy of 1 begins', 'closed: the work is stopped', '[host] closed']),
}


def stock(root, much=0):
    for d in ('UH10', 'SD/deep', OWN): (root / d).mkdir(parents=True, exist_ok=True)
    (root / 'SD/a.txt').write_text('secret-name')
    (root / 'SD/deep/b').write_bytes(b'b' * 5000)
    (root / 'SD/big.bin').write_bytes(b'\1\2' * 1_000_000)
    (root / 'UH10/marked').mkdir(mode=0o555, exist_ok=True)           # as Windows marks some folders
    if much:
        with (root / 'SD/huge.bin').open('wb') as f: f.truncate(much)


def scene(name):
    args, code, want = SCENES[name]
    root = out / name / 'root'
    stock(root, (600 << 20) * (name == 'closed'))
    p = subprocess.run([str(SIM), str(pkg / 'files.exe'), '--id', '0xBA', '--root', str(root), *args.split()], capture_output=True, text=True, timeout=90)
    log = p.stdout + p.stderr
    (out / name / 'log.txt').write_text(log)
    bad = [ln for ln in log.splitlines() if re.search('PROBLEM|ERROR|NOT |panick', ln)] + [f'exit code {p.returncode}'] * (p.returncode != code)
    bad += [f'no {t!r} in the log' for t in want if t not in log]
    if name in ('a9', 'a15') and ((root / 'UH10/a.txt').read_text() != 'secret-name' or (root / 'UH10/marked').exists() or (root / 'UH10/deep/b').read_bytes() != b'b' * 5000): bad.append('the copy differs')
    if name in ('a9', 'a15') and int((root / 'UH10/a.txt').stat().st_mtime) != int((root / 'SD/a.txt').stat().st_mtime): bad.append('the copy has another date')
    if list(root.rglob('*.ihupart')): bad.append('a part of a copy is left')
    if name == 'closed' and (root / 'UH10/huge.bin').exists(): bad.append('it was not stopped: the test proves nothing')
    for f in [*root.glob('UH*/Files*.log'), *(root / 'HDD3/homebrew').rglob('*.log')]:
        if re.search(rb'a\.txt|huge|big\.bin|deep', f.read_bytes()): bad.append(f'{f.name} has the name of a file')
    if name == 'closed': (root / 'SD/huge.bin').unlink()
    return bad


def logic():
    """src/files.rs on this computer"""
    exe = out / 'files-test'
    for do in (['rustc', '--edition', '2021', '--test', 'tests/files.rs', '-o', str(exe.resolve())], [str(exe.resolve())]):
        p = subprocess.run(do, cwd=APP, capture_output=True, text=True)
        if p.returncode: return (p.stdout + p.stderr).splitlines()[-40:]
    return []


def page():
    """main.qml in the PC's Qt, and behind it the ARM program with a folder of this computer as the unit's disks"""
    from PySide6.QtCore import QObject, QPoint, Qt, QUrl, qInstallMessageHandler
    from PySide6.QtGui import QColor, QGuiApplication, QImage
    from PySide6.QtQuick import QQuickItem, QQuickView
    from PySide6.QtTest import QTest
    root = (out / 'page/root').resolve()
    stock(root)
    stick, own = root / 'UH10', root / OWN
    (root / 'HDD2').mkdir(); (stick / 'marked').rmdir()
    (stick / 'Photos').mkdir()
    im = QImage(1600, 900, QImage.Format_RGB32)
    im.fill(QColor('#c03030'))
    for x in range(800):
        for y in range(450): im.setPixelColor(x, y, QColor('#3050c0'))
    im.save(str(stick / 'Photos/Sommer 100% #1?.jpg'.replace('?', '')))
    (stick / 'Photos/broken.png').write_bytes(b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR\0\0\0\x10\0\0\0\x10' + b'x' * 50)
    (stick / 'Photos/huge.png').write_bytes(b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR\0\0\x80\0\0\0\x80\0' + b'x' * 50)
    (stick / '<b>Привет & Ünïcode, the name of a file that goes on and on and on.txt').write_text('<i>one</i>\n' + 'Zeile äöü Привет\n' * 6000)
    (stick / 'music.mp3').write_bytes(b'ID3\0\1' * 500)
    for i in range(60): (stick / f'track {i}.dat').write_bytes(b'\0' * i * 1000)
    said, bad = [], []
    app = QGuiApplication([])
    view = QQuickView()
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    view.resize(768, 1024)
    view.setColor(QColor('#4060a0'))                      # what is behind the window
    view.setSource(QUrl.fromLocalFile(str((pkg / 'qml/main.qml').resolve())))
    item = view.rootObject()
    if not item: return ['main.qml does not load', *(e.toString() for e in view.errors())]
    qInstallMessageHandler(lambda kind, _, text: said.append(text))
    # not before: Qt loads in a second thread, and its message would wait for this one for ever
    item.setProperty('base', 'file://' + str(root))
    unit = subprocess.Popen([str(SIM), str(pkg / 'files.exe'), '--id', '0xBA', '--root', str(root), '--live', 'asked', '--state', '0.3,3'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    lines, log = [], (out / 'page/log.txt').open('w')

    def hear():
        for ln in unit.stdout: lines.append(ln); log.write(ln)
    threading.Thread(target=hear, daemon=True).start()
    asks = []

    def ask(what):
        asks.append(what)
        unit.stdin.write(json.dumps(what) + '\n'); unit.stdin.flush()
    item.asked.connect(ask)

    def turn():
        while lines:
            ln = lines.pop(0)
            if ln.startswith('sim: main.qml gets reply '): item.setProperty('reply', ln[25:].rstrip('\n'))
            elif re.search('PROBLEM|ERROR|panick', ln): bad.append(ln.strip())
        app.processEvents()
        time.sleep(0.005)

    def until(what, true, seconds=25):
        end = time.time() + seconds
        while time.time() < end:
            turn()
            if true(): break
        else: bad.append(f'{what}: not in {seconds} s. Path {item.property("path")!r}, loading {item.property("loading")}, toast {find("toast").property("text")!r}'); shot('failed'); raise TimeoutError
        for _ in range(8): turn()

    def expect(what, got, want):
        if got != want: bad.append(f'{what}: {got!r}, not {want!r}')

    def find(name): return item.findChild(QObject, name)
    def click(x, y): QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(int(x), int(y))); turn()
    def seen(b): return b and b.isVisible() and b.width() > 0
    def tap(name):
        b = find(name)
        if not seen(b): bad.append(f'{name} is not on the screen'); shot('failed'); raise TimeoutError
        c = b.mapToScene(b.boundingRect().center())
        click(c.x(), c.y())

    def rows(): return [r[0] for r in js('rows')]
    def js(name): v = item.property(name); return v.toVariant() if hasattr(v, 'toVariant') else v
    def row(name, circle=False):
        lst, i = find('rows'), rows().index(name)
        lst.setProperty('contentY', max(0, min(i * 80 - 80, len(rows()) * 80 - lst.height())))
        for _ in range(4): turn()
        p = lst.mapToScene(lst.boundingRect().topLeft())
        click(p.x() + (40 if circle else 300), p.y() + i * 80 + 40 - lst.property('contentY'))
    def place(name):
        i = [p['name'] for p in js('places')].index(name)
        lst = find('places')
        lst.setProperty('contentY', max(0, min(i * 88 - 88, len(js('places')) * 88 - lst.height())))
        turn()
        p = lst.mapToScene(lst.boundingRect().topLeft())
        click(p.x() + 300, p.y() + i * 88 + 44 - lst.property('contentY'))
        until(name, lambda: item.property('path') and not item.property('loading'))
    def ready(): return not item.property('loading')
    def shot(name):
        for _ in range(4): turn()
        im = view.grabWindow()
        im.save(str(out / f'{name}.png'))
        return im
    def layout(x, y, w, h, full):
        for k, v in zip(('placeX', 'placeY', 'placeWidth', 'placeHeight', 'full', 'banner'), (x, y, w, h, full, 0 if full else 179)): item.setProperty(k, v)
        turn()
    tile, full = lambda: layout(8, 499, 748, 397, 0), lambda: layout(10, 56, 748, 856, 1)
    def idle(): return js('job') is None and ready()

    tile()
    view.show()
    try:
        until('the places', lambda: js('places'))
        expect('places', [p['name'] for p in js('places')], ['USB stick', 'My files', 'Maps', 'Apps', 'Settings of the unit', 'All folders'])
        im = shot('tile-places')
        expect('picture size', (im.width(), im.height()), (768, 1024))
        for x, y in ((4, 600), (300, 315), (300, 900)): expect(f'outside the tile at {x},{y}', im.pixelColor(x, y).name(), '#4060a0')
        asked = []
        item.wantsFullScreen.connect(lambda: asked.append(1))
        tap('fullScreen'); expect('asked for full screen', asked, [1])
        full(); shot('full-places')
        place('USB stick')
        txt = next(n for n in rows() if n.endswith('.txt'))
        expect('order', rows()[:4] + rows()[-1:], ['Photos', txt, 'music.mp3', 'track 0.dat', 'track 59.dat'])
        shot('full-stick')
        tile(); shot('tile-stick'); full()

        row(txt); until('the text', lambda: js('view'))
        expect('text', (js('lines')[:2], js('view')['cut']), (['<i>one</i>', 'Zeile äöü Привет'], True)); shot('full-text'); tap('back')
        row('music.mp3'); until('other', lambda: js('view')); expect('other', find('noView').property('text'), 'This kind of file cannot be shown'); shot('full-other'); tap('back')
        row('track 40.dat', True); at = find('rows').property('contentY')
        tap('back'); expect('back takes the choice back', (item.property('pickedCount'), item.property('path')), (0, '\\UH10'))
        find('rows').setProperty('contentY', 0); row('Photos'); until('photos', lambda: rows() and ready())
        expect('photos', rows(), ['broken.png', 'huge.png', 'Sommer 100% #1.jpg'])
        row('Sommer 100% #1.jpg'); until('the picture', lambda: js('view') and find('picture').property('how') == 1)
        im = shot('full-picture'); expect('the picture', [im.pixelColor(100, 400).blue() > 150, im.pixelColor(600, 600).red() > 150], [True, True])
        tap('turn'); shot('full-picture-turned'); expect('turned', find('picture').rotation(), 90); tap('back')
        row('broken.png'); until('broken', lambda: js('view') and find('picture').property('how') == 3); expect('broken', find('noView').property('text'), 'This picture cannot be shown'); tap('back')
        row('huge.png'); until('huge', lambda: js('view')); expect('huge', find('noView').property('text'), 'This picture is too large to show: 32768 x 32768'); tap('back')

        # copy to the app's own folder, through the places
        row('Sommer 100% #1.jpg', True); row('broken.png', True); expect('chosen', item.property('pickedCount'), 2); shot('full-chosen')
        tap('copy'); tap('put')
        until('copied beside', idle); expect('copied beside', rows(), ['broken (2).png', 'broken.png', 'huge.png', 'Sommer 100% #1 (2).jpg', 'Sommer 100% #1.jpg'])
        row('Sommer 100% #1.jpg', True); tap('copy'); tap('back'); until('up', lambda: 'music.mp3' in rows()); tap('back'); expect('at the places', item.property('path'), '')
        place('Settings of the unit'); expect('view only', (item.property('into'), find('put').property('live'), seen(find('newFolder'))), (False, False, False)); shot('full-carry')
        n = len(asks); tap('put'); expect('nothing is put there', len(asks), n)
        tap('back'); place('My files'); expect('empty', find('empty').property('text'), 'This folder is empty'); shot('full-empty')
        tap('newFolder'); until('folder', lambda: rows() == ['New folder']); shot('full-made')
        row('New folder'); until('in it', lambda: item.property('path').endswith('New folder') and ready())
        tap('put'); until('copied', lambda: rows() and idle())
        expect('the same bytes', (own / 'New folder/Sommer 100% #1.jpg').read_bytes(), (stick / 'Photos/Sommer 100% #1.jpg').read_bytes())
        # nothing of the unit can be taken away
        tap('back'); until('up', lambda: rows() == ['New folder']); tap('back'); place('Settings of the unit'); row('a.txt', True)
        expect('no move, no delete', (seen(find('move')), seen(find('delete')), seen(find('copy'))), (False, False, True)); tap('drop' if seen(find('drop')) else 'back')
        # move everything of one folder, then delete it
        tap('back'); place('USB stick'); row('Photos'); until('photos', lambda: 'huge.png' in rows()); tap('all'if seen(find('all')) else 'back') if item.property('pickedCount') else None
        row('huge.png', True); tap('all'); expect('all', item.property('pickedCount'), 5); tap('move'); expect('not to the same place', find('put').property('live'), False)
        tap('back'); until('up', lambda: 'music.mp3' in rows()); tap('put'); until('moved', lambda: 'huge.png' in rows() and idle())
        expect('moved', (list((stick / 'Photos').iterdir()), (stick / 'huge.png').exists()), ([], True))
        row('Photos', True); tap('delete'); shot('full-delete'); tap('keep'); expect('kept', (stick / 'Photos').exists(), True)
        tap('delete'); tap('sure'); until('deleted', lambda: 'Photos' not in rows() and idle()); expect('deleted', ((stick / 'Photos').exists(), find('toast').property('text')), (False, 'Deleted'))
        # a long copy: a bar, and Stop
        with (stick / 'film.mp4').open('wb') as f: f.truncate(900 << 20)
        tap('back'); place('USB stick'); row('film.mp4', True); tap('copy'); tap('back'); place('My files'); tap('put')
        until('a bar', lambda: js('job') and js('job')['permille'] > 0); shot('full-job'); tile(); shot('tile-job'); tap('stop'); until('stopped', idle)
        expect('stopped', (find('toast').property('text'), [f.name for f in own.iterdir()]), ('Stopped. Copied 0 files', ['New folder'])); shot('tile-stopped')
        (stick / 'film.mp4').unlink(); full()
        # a move of two, stopped in the second: the first is not asked for again
        tap('drop'); tap('back'); place('USB stick')
        with (stick / 'z film.mp4').open('wb') as f: f.truncate(900 << 20)
        (stick / 'constructor').write_text('c'); tap('back'); place('USB stick')
        row('constructor', True); row('z film.mp4', True); expect('any name can be chosen', item.property('pickedCount'), 2); tap('move'); tap('back'); place('My files'); tap('put')
        until('the second', lambda: js('job') and js('job')['permille'] > 0); tap('stop'); until('stopped', idle)
        expect('what is left', (js('carry')['items'], find('toast').property('text'), rows()), (['\\UH10\\z film.mp4'], 'Stopped. Moved 1 file', ['New folder', 'constructor']))
        (stick / 'z film.mp4').unlink()
        # what was carried is gone meanwhile
        tap('put'); until('an error', lambda: seen(find('notice'))); shot('full-notice'); expect('an error', find('notice').property('body'), 'It is no longer there. Moved 0 files.'); tap('ok'); tap('drop')
        # the stick is pulled out while its folder is open
        tap('back'); place('USB stick'); stick.rename(root / 'gone')
        until('gone', lambda: item.property('path') == ''); expect('gone', (find('toast').property('text'), js('places')[0]['name']), ('The USB stick is gone', 'My files'))
        (root / 'gone').rename(root / 'UH20'); until('another', lambda: js('places')[0]['name'] == 'USB stick')
        place('Maps'); shutil.rmtree(root / 'HDD2'); tap('back'); place('Maps'); expect('no folder', find('empty').property('text'), 'It is no longer there'); shot('full-error')
        tap('again'); until('the same answer again', ready); expect('no folder', find('empty').property('text'), 'It is no longer there')
        tap('back'); place('All folders'); expect('all folders', rows()[:2], ['HDD3', 'SD']); row('SD'); until('SD', lambda: 'deep' in rows()); tap('back'); until('root', lambda: 'HDD3' in rows())
        tap('back'); expect('back at the places', item.property('path'), '')
    except TimeoutError: pass
    expect('only what was asked for is written to', sorted(str(f.relative_to(root)) for f in (root / 'SD').rglob('*')), ['SD/a.txt', 'SD/big.bin', 'SD/deep', 'SD/deep/b'])
    unit.stdin.close(); unit.kill(); unit.wait(); log.flush()
    return bad + [s for s in said if 'Error decoding' not in s and 'libpng' not in s]


PARTS = {**{n: lambda n=n: scene(n) for n in SCENES}, 'logic': logic, 'loop': lambda: ihu_loop.check(pkg, out / 'loop'),
         'trouble': lambda: ihu_trouble.check(pkg, out / 'trouble'), 'logs': lambda: ihu_logs.check(pkg, out / 'logs'), 'page': page}
names = sys.argv[3:] or list(PARTS)
shutil.rmtree(out, ignore_errors=True)
out.mkdir(parents=True)
with ThreadPoolExecutor(6) as pool:                        # the page last and here: Qt wants the first thread
    waiting = {n: pool.submit(PARTS[n]) for n in names if n != 'page'}
    results = {n: page() if n == 'page' else waiting[n].result() for n in names}
for name, bad in results.items():
    print('PASS' if not bad else 'FAIL', name, *bad, sep='  ')
sys.stdout.flush()
os._exit(int(any(results.values())))
