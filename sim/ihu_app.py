#!/usr/bin/env python3
"""What the tests of every tile app begin with: tests/run.py of an app imports this.

  from ihu_app import App
  app = App(sys.argv[1], sys.argv[2])        the package folder and where the results go
  app.unit('name', '--state 0.3,3 ...')      the real ARM program in ihu-tile-sim.py -> the log, what is wrong in it, the unit's disk
  app.usual()                                {'a9': [...], 'a15', 'no-hmi', 'loop', 'trouble', 'logs'}: what every app must pass
  app.words()                                names in the page that the unit's Qt 5.1 refuses
  page = app.page()                          main.qml in this computer's Qt 6, with a stand-in for the program
  app.report(results)                        PASS and FAIL lines; ends the run

It does not show that a car accepts the app, that Qt 5.1 loads the QML, or how fast a unit is."""
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

for k in ('QT_SCALE_FACTOR', 'QT_SCREEN_SCALE_FACTORS', 'QT_FONT_DPI'):
    os.environ.pop(k, None)                               # the desktop's own scaling
os.environ['QT_ENABLE_HIGHDPI_SCALING'] = '0'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
SIM = Path(__file__).resolve().parent / 'ihu-tile-sim.py'
sys.path.insert(0, str(SIM.parent))
import ihu_logs  # noqa: E402
import ihu_loop  # noqa: E402
import ihu_trouble  # noqa: E402

LIFE = '--state 0.3,3 --signal 1,wantsFullScreen --state 2,3 --state 3,2 --state 4,3 --exit-after 6 '
SEEN = ['place 8,320 748 x 576, free from 8,499, state 3', 'asking for full screen', 'state 4', 'hidden', 'first frame']


class App:
    def __init__(self, pkg, out, only=()):
        self.pkg, self.out, self.only = Path(pkg), Path(out), list(only)
        text = (self.pkg / 'ManifestFile.ini').read_bytes().decode('utf-16')
        self.id = int(re.search(r'^PackageID\s*=\s*(\w+)', text, re.M)[1], 0)
        self.exe = self.pkg / re.search(r'^ViewProcessName\s*=\s*"([^"]+)"', text, re.M)[1]
        self.name = re.search(r'^ApplicationName\s*=\s*"([^"]+)"', text, re.M)[1]
        shutil.rmtree(self.out, ignore_errors=True)
        self.out.mkdir(parents=True)

    def data(self, name):
        """the app's own folder on the unit's disk of the run `name`"""
        return self.out / name / f'root/HDD3/Qt/0x{self.id:08X}/data'

    def unit(self, name, args, before=None, timeout=600):
        """One run. before(root) puts files on the unit first. -> (log, [what is wrong], root). Runs of one name share a disk."""
        root = self.out / name / 'root'
        self.data(name).mkdir(parents=True, exist_ok=True)
        (root / 'UH1').mkdir(exist_ok=True)
        if before: before(root)
        try: p = subprocess.run([str(SIM), str(self.exe), '--id', hex(self.id), '--root', str(root), '--leftover', *args.split()], capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired: return '', ['it hangs'], root
        log = p.stdout + p.stderr
        with (self.out / name / 'log.txt').open('a') as f: f.write(log)
        bad = [ln for ln in log.splitlines() if re.search('PROBLEM|ERROR|NOT |panick', ln)] + [f'exit code {p.returncode}'] * bool(p.returncode)
        return log, bad, root

    def scene(self, name, args, want=(), never=()):
        """a run, and texts that its log must have in this order, and ones it must not have"""
        log, bad, _ = self.unit(name, args)
        at = 0
        for t in want:
            i = log.find(t, at)
            if i < 0: bad.append(f'no {t!r} in the log' + (', or not in its place' if t in log else ''))
            else: at = i + len(t)
        return bad + [f'{t!r} is in the log' for t in never if t in log]

    def usual(self):
        """What every app must pass: both processors, a unit without the HMI, and the three checks of the shared host."""
        seen = SEEN + [f'tile text {self.name!r}']
        life = lambda cpu: self.scene(cpu, f'{LIFE}--cpu {cpu}') + [b for t in seen for b in self.has(cpu, t)]
        jobs = {'a9': lambda: life('a9'), 'a15': lambda: life('a15'),
                'no-hmi': lambda: self.scene('no-hmi', '--without iviextension.dll --exit-after 3', ['IVIExtension.dll: error', 'state 4', 'first frame']),
                'loop': lambda: ihu_loop.check(self.pkg, self.out / 'loop'),
                'trouble': lambda: ihu_trouble.check(self.pkg, self.out / 'trouble'),
                'logs': lambda: ihu_logs.check(self.pkg, self.out / 'logs')}
        return self.together(jobs)

    def words(self):
        """The unit's Qt 5.1 does not load a page that has one of JavaScript's old reserved words as a name; the PC's Qt does"""
        old = ('abstract boolean byte char class double enum export extends final float goto implements int interface long native package private protected public short static super '
               'synchronized throws transient volatile').replace(' ', '|')
        bad = []
        for f in sorted((self.pkg / 'qml').rglob('*.qml')):
            text = re.sub(r'"(?:[^"\\\n]|\\.)*"|//[^\n]*|/\*.*?\*/', lambda m: '\n' * m[0].count('\n'), f.read_text(encoding='utf-8'), flags=re.S)
            text = re.sub(r'\bproperty\s+(double|int)\b|\bsignal\s+\w+\([^)]*\)|(?<=\.)\w+', '', text)      # types, and what comes after a dot
            bad += [f'{f.name}:{text[:m.start()].count(chr(10)) + 1}: {m[0]}' for m in re.finditer(rf'\b({old})\b', text)]
        return bad

    def has(self, name, text): return [] if text in (self.out / name / 'log.txt').read_text() else [f'no {text!r} in the log']

    def together(self, jobs):
        """{name: function} -> {name: what is wrong}, several at once; only those asked for on the command line"""
        jobs = {n: f for n, f in jobs.items() if not self.only or n in self.only}
        with ThreadPoolExecutor(max(2, min(8, (os.cpu_count() or 2) * 2 // 3))) as pool:
            waiting = {n: pool.submit(f) for n, f in jobs.items()}
            return {n: w.result() for n, w in waiting.items()}

    def page(self):
        if self.only and 'page' not in self.only: return None
        return Page(self)

    def report(self, results):
        for name, bad in results.items():
            print('PASS' if not bad else 'FAIL', name, *bad, sep='  ')
        sys.stdout.flush()
        os._exit(int(any(results.values())))               # Qt may not like to end


class Page:
    """main.qml of the package in the PC's Qt 6. What it says to the program is in .told as (signal, arguments)."""
    def __init__(self, app):
        from PySide6.QtCore import QUrl, qInstallMessageHandler
        from PySide6.QtGui import QColor, QGuiApplication
        from PySide6.QtQuick import QQuickView
        self.out, self.bad, self.said, self.told = app.out / 'page', [], [], []
        self.out.mkdir(parents=True, exist_ok=True)
        qInstallMessageHandler(lambda kind, _, text: self.said.append(text))
        self.app = QGuiApplication.instance() or QGuiApplication([])
        self.view = QQuickView()
        self.view.setResizeMode(QQuickView.SizeRootObjectToView)
        self.view.resize(768, 1024)
        self.view.setColor(QColor('#4060a0'))             # what is behind the window
        self.view.setSource(QUrl.fromLocalFile(str((app.pkg / 'qml/main.qml').resolve())))
        self.root = self.view.rootObject()
        if not self.root: self.bad += ['main.qml does not load', *self.said]; return
        self.hear('wantsFullScreen')
        self.place(8, 499, 748, 397, 0)
        self.view.show()
        self.wait()

    def hear(self, *signals):
        """the signals of host/page.def"""
        for s in signals:
            if not hasattr(self.root, s): self.bad.append(f'main.qml has no signal {s}'); continue
            getattr(self.root, s).connect(lambda *a, s=s: self.told.append((s, *a)))

    def wait(self, ms=50):
        from PySide6.QtTest import QTest
        QTest.qWait(ms)

    def place(self, x, y, w, h, full):
        """as the host does: the half tile is place(8, 499, 748, 397, 0), full screen place(10, 56, 748, 856, 1)"""
        for k, v in zip(('placeX', 'placeY', 'placeWidth', 'placeHeight', 'full', 'banner'), (x, y, w, h, full, 0 if full else 179)):
            self.root.setProperty(k, v)
        self.app.processEvents()

    def set(self, name, value): self.root.setProperty(name, value); self.app.processEvents()
    def get(self, name): return self.root.property(name)

    def find(self, name):
        from PySide6.QtCore import QObject
        return self.root.findChild(QObject, name)

    def tap(self, name):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        b = self.find(name)
        if not b: self.bad.append(f'nothing is named {name}'); return
        c = b.mapToScene(b.boundingRect().center())
        QTest.mouseClick(self.view, Qt.LeftButton, Qt.NoModifier, QPoint(int(c.x()), int(c.y())))
        self.app.processEvents()

    def expect(self, what, got, want):
        if got != want: self.bad.append(f'{what}: {got!r}, not {want!r}')

    def shot(self, name):
        im = self.view.grabWindow()
        im.save(str(self.out / f'{name}.png'))
        return im

    def outside(self, im, *points):
        """nothing of the app may be drawn there: the window is see-through and lies over the whole screen"""
        for x, y in points: self.expect(f'outside the app at {x},{y}', im.pixelColor(x, y).name(), '#4060a0')

    def result(self): return self.bad + [t for t in self.said if 'Injection of parameters' not in t]      # Qt 5.1 knows no other way
