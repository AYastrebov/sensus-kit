#!/usr/bin/env python3
"""Runs the built program with a played driver display (dim_sim.py), and qml/ in the PC's Qt 6.   run.py package-folder/ output-folder/ scenes|qml|loop|trouble|logs

It does not show that a car draws anything: that is what the program is for."""
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

for k in ('QT_SCALE_FACTOR', 'QT_SCREEN_SCALE_FACTORS', 'QT_FONT_DPI'): os.environ.pop(k, None)
os.environ.update(QT_ENABLE_HIGHDPI_SCALING='0', QT_QPA_PLATFORM='offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
pkg, out = Path(sys.argv[1]), Path(sys.argv[2])
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / 'sim'))
import ihu_logs  # noqa: E402
import ihu_loop  # noqa: E402
import ihu_trouble  # noqa: E402

GO = '--state 0.3,4 --signal 1,wantsStart '
GONE = 'buffers transparent, surface given back'
FAILS = '--exit-after 6'
# name: arguments, environment, texts in the log, texts not in it
SCENES = {
    'a9': (GO + '--cpu a9 --exit-after 18', {'DIM_NAV': '1'}, ['surface 1: 640 x 480', 'first frame given', '[dim] done', 'layer on', 'OpenGL error 0'], []),
    'a15': (GO + '--cpu a15 --exit-after 18', {}, ['before: the picture changed 0 times', '[dim] done', 'after: the picture changed 0 times', 'layer on', GONE], []),
    'busy-navigation': (GO + '--exit-after 18', {'DIM_NAV': '10'}, ['[dim] done'], []),
    'no-flip': (GO + '--exit-after 18', {'DIM_FAIL': 'noflip'}, [' 0 of them seen on display', '[dim] done', GONE], []),
    'not-asked': ('--state 0.3,4 --exit-after 3', {}, ['layer off, 0 frames'], ['[dim]']),
    'stop': (GO + '--signal 5,wantsStop --exit-after 7', {}, ['asked to stop', '[dim] stopped', 'layer on', GONE], []),
    'stop-early': (GO + '--signal 2,wantsStop --exit-after 4', {}, ['[dim] stopped', 'layer off, 0 frames'], []),
    'tile-closed': (GO + '--state 5,2 --exit-after 7', {}, ['asked to stop', '[dim] stopped', 'layer on', GONE], []),
    'app-closed': (GO + '--close-at 5', {}, ['[host] closed', '[dim] stopped', 'layer on', GONE], ['still busy']),
    'twice': (GO + '--signal 1.5,wantsStart --signal 4,wantsStop --signal 5,wantsStart --signal 8,wantsStop --exit-after 10', {}, ['layer on', GONE], []),
    'no-library': (GO + FAILS, {'DIM_FAIL': 'library'}, ['GraphicsLib.dll: error 126', 'failed at step 1', 'layer off'], []),
    'no-function': (GO + FAILS, {'DIM_FAIL': 'function'}, ['lacks a function', 'failed at step 1', 'layer off'], []),
    'other-size': (GO + FAILS, {'DIM_FAIL': 'size'}, ['not the surface this test is for', 'failed at step 2', 'layer off, 0 frames'], []),
    'one-buffer': (GO + FAILS, {'DIM_FAIL': 'same'}, ['not the surface this test is for', 'failed at step 2', 'layer off, 0 frames'], []),
    'no-context': (GO + FAILS, {'DIM_FAIL': 'context'}, ['eglCreateContext: error 3003', 'failed at step 6', 'layer off'], []),
    'no-surface': (GO + FAILS, {'DIM_FAIL': 'surface'}, ['eglCreateWindowSurface: error 3003', 'failed at step 7', 'layer off'], []),
    'not-current': (GO + FAILS, {'DIM_FAIL': 'current'}, ['eglMakeCurrent: error 3003', 'failed at step 8', GONE], []),
    'swap-fails': (GO + FAILS, {'DIM_FAIL': 'swap'}, ['eglSwapBuffers: error 3003', 'failed at step 11', 'surface given back'], []),
    'driver-hangs': (GO + '--close-at 8', {'DIM_FAIL': 'stuck'}, ['no progress for three seconds, at step 10', '[host] closed', 'still busy at step 10'], []),
}
EXPECTED = {'no-function': 'NGFX_Show'}                         # the stand-in complains, as it should


def scene(name):
    args, env, want, never = SCENES[name]
    root = out / name / 'root'
    (root / 'UH1').mkdir(parents=True)
    p = subprocess.run([str(HERE / 'dim_sim.py'), str(pkg / 'dimtest.exe'), '--id', '0xB9', '--root', str(root), *args.split()], capture_output=True, text=True,
                       timeout=70, env={**os.environ, 'DIM_OUT': str(out / name), **env})
    log = p.stdout + p.stderr
    (out / name / 'log.txt').write_text(log)
    bad = [ln for ln in log.splitlines() if re.search('PROBLEM|ERROR|NOT |Traceback', ln) and not (name in EXPECTED and EXPECTED[name] in ln)]
    bad += [f'exit code {p.returncode}'] * bool(p.returncode) + [f'no {t!r} in the log' for t in want if t not in log] + [f'{t!r} in the log' for t in never if t in log]
    if not (root / 'UH1/DimTest.log').exists(): bad.append('the log is not on the USB stick')
    ends = {'a9': b'[dim] done', 'a15': b'[dim] done', 'stop': b'[dim] stopped', 'no-surface': b'[dim] failed at step 7'}       # runs that go on for a second or more after it
    if name in ends:
        shared, stick = root / 'HDD3/homebrew/logs/DimTest/view.log', root / 'UH1/DimTest.log'
        for f in (shared, stick):
            if not f.exists() or ends[name] not in f.read_bytes(): bad.append(f'the result is not in {f.name}')
    m = re.search(r'\[dim\] (\d+) frames in (\d+) ms, (\d+) of them seen', log)
    if name in ('a9', 'a15', 'busy-navigation', 'no-flip'):
        if not m: return bad + ['no numbers']
        n, ms, seen = map(int, m.groups())
        if not 9900 < ms < 11000 or n < 100: bad.append(f'{n} frames in {ms} ms')
        if name == 'a15' and seen != n - 1: bad.append(f'{seen} of {n} frames seen')
        if name == 'busy-navigation' and seen > n - 30: bad.append(f'a navigation that draws all the time is not noticed: {seen} of {n}')
    if name == 'a9' and not re.search(r'before: the picture changed [123] times', log): bad.append('the navigation is not noticed')
    if name == 'twice' and (log.count('[dim] start') != 2 or log.count('[dim] stopped') != 2): bad.append('a second Start while it runs, or after it, does not do the right thing')
    return bad


def pattern():
    """the picture itself: 1 is the first frame, 150 a later one"""
    from PIL import Image
    a, b = (Image.open(out / 'a15' / f'dim-{n}.png').convert('RGB') for n in (1, 150))
    bad = []
    for what, at, want in (('the frame', (2, 2), (255, 255, 255)), ('red', (50, 50), (230, 26, 26)), ('green', (590, 50), (26, 204, 51)), ('blue', (50, 430), (51, 102, 255)),
                           ('yellow', (590, 430), (255, 230, 26)), ('the ground', (300, 440), (10, 26, 64))):
        got = a.getpixel(at)
        if any(abs(x - y) > 2 for x, y in zip(got, want)): bad.append(f'{what} at {at}: {got}, not {want}')
    bar = lambda im: [x for x in range(6, 634) if abs(im.getpixel((x, 240))[1] - 120) < 5 and im.getpixel((x, 240))[0] > 250][:1]
    if not bar(a) or not bar(b) or bar(a) == bar(b): bad.append(f'the bar does not move: {bar(a)}, {bar(b)}')
    return bad


def qml():
    from PySide6.QtCore import QObject, QPoint, Qt, QUrl, qInstallMessageHandler
    from PySide6.QtGui import QColor, QGuiApplication
    from PySide6.QtQuick import QQuickView
    from PySide6.QtTest import QTest
    said, asked, bad = [], [], []
    qInstallMessageHandler(lambda kind, _, text: said.append(text))
    app = QGuiApplication([])
    view = QQuickView()
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    view.resize(768, 1024)
    view.setColor(QColor('#4060a0'))
    view.setSource(QUrl.fromLocalFile(str((pkg / 'qml/main.qml').resolve())))
    root = view.rootObject()
    if not root: return ['main.qml does not load', *said]
    for n in ('wantsStart', 'wantsStop', 'wantsFullScreen'): getattr(root, n).connect(lambda n=n: asked.append(n))

    def give(**kw):
        for k, v in kw.items(): root.setProperty(k, v)
        app.processEvents()

    def tap(name):
        b = root.findChild(QObject, name)
        c = b.mapToScene(b.boundingRect().center())
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(int(c.x()), int(c.y())))

    def look(name, want):
        got = root.findChild(QObject, 'title').property('text')
        if got != want: bad.append(f'{name}: {got!r}, not {want!r}')
        view.grabWindow().save(str(out / f'{name}.png'))

    give(placeX=8, placeY=499, placeWidth=748, placeHeight=397, banner=179)
    view.show()
    look('tile', 'Ready'); tap('fullScreen'); tap('startStop')
    give(placeX=10, placeY=56, placeWidth=748, placeHeight=856, banner=0, full=1, result=1, step=10, remaining=7, frames=120, flips=119, before=2)
    look('drawing', 'Look at the driver display: 7'); tap('startStop')
    give(result=1, step=3); look('watching', 'Step 3: watching the navigation')
    give(result=2, frames=400, flips=398, after=3); look('done', 'Done')
    give(result=4, step=7); look('failed', 'Failed at step 7: EGL surface')
    if asked != ['wantsFullScreen', 'wantsStart', 'wantsStop']: bad.append(f'asked for {asked}')
    return bad + said


def scenes():
    with ThreadPoolExecutor(min(6, os.cpu_count() or 2)) as pool: found = dict(zip(SCENES, pool.map(scene, SCENES)))
    return {**found, 'pattern': pattern()}


PARTS = {'scenes': scenes, 'qml': lambda: {'qml': qml()}, **{n: (lambda n=n, m=m: {n: m.check(pkg, out / n)}) for n, m in (('loop', ihu_loop), ('trouble', ihu_trouble), ('logs', ihu_logs))}}
part = sys.argv[3]
out = out / part
if part == 'qml': import faulthandler; faulthandler.dump_traceback_later(40, exit=True)          # a message of Qt while it loads a file can hang Python
shutil.rmtree(out, ignore_errors=True)
out.mkdir(parents=True)
results = PARTS[part]()
for name, bad in results.items(): print('PASS' if not bad else 'FAIL', name, *bad, sep='  ')
sys.stdout.flush()
os._exit(int(any(results.values())))
