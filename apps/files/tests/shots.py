#!/usr/bin/env python3
"""Pictures for the READMEs: the page in the PC's Qt, with the real ARM program behind it and made-up files on the stick.

  shots.py package-folder/ output-folder/      copy them to images/ at the root afterwards"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

os.environ.update(QT_ENABLE_HIGHDPI_SCALING='0', QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software')
from PySide6.QtCore import QPointF, QRect, QUrl
from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPolygonF
from PySide6.QtQuick import QQuickView

pkg, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
SIM = Path(__file__).resolve().parents[3] / 'sim/ihu-tile-sim.py'
shutil.rmtree(out, ignore_errors=True)
root = out / 'root'
stick = root / 'UH10'
app = QGuiApplication([])


def put(name, size, day):
    f = root / name
    f.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(size, int):
        with f.open('wb') as h: h.truncate(size)
    elif isinstance(size, str): f.write_text(size)
    else: size.save(str(f), quality=92)
    for p in (f, f.parent): os.utime(p, (t := time.mktime((2026, 12, day, 9 + day % 9, day * 7 % 60, 0, 0, 0, -1)), t))


def lake():
    im = QImage(3000, 2000, QImage.Format_RGB32)
    p = QPainter(im)
    p.setRenderHint(QPainter.Antialiasing)
    sky = QLinearGradient(0, 0, 0, 1200)
    for at, c in ((0, '#27497a'), (0.6, '#e08a5a'), (1, '#ffd9a0')): sky.setColorAt(at, QColor(c))
    p.fillRect(0, 0, 3000, 1200, sky)
    p.setPen(QColor(0, 0, 0, 0))
    p.setBrush(QColor('#fff0c8')); p.drawEllipse(QPointF(2050, 900), 120, 120)
    for c, pts in (('#5a5f86', (0, 900, 500, 520, 900, 820, 1400, 430, 2000, 900, 2500, 640, 3000, 880)), ('#33405f', (0, 1050, 700, 760, 1200, 1040, 1900, 800, 2600, 1080, 3000, 960))):
        p.setBrush(QColor(c)); p.drawPolygon(QPolygonF([QPointF(0, 1200), *(QPointF(*pts[i:i + 2]) for i in range(0, len(pts), 2)), QPointF(3000, 1200)]))
    water = QLinearGradient(0, 1200, 0, 2000)
    water.setColorAt(0, QColor('#c98a68')); water.setColorAt(1, QColor('#1d2f4d'))
    p.fillRect(0, 1200, 3000, 800, water)
    p.end()
    return im


for i in range(1, 9): put(f'UH10/Photos/Lake {i}.jpg', lake() if i == 3 else 2_400_000 + i * 371_000, 10 + i)
put('UH10/Music/a.mp3', 100, 5); put('UH10/Videos/a.mp4', 100, 8)
put('UH10/Holiday film.mp4', 700 << 20, 21); put('UH10/Packing list.txt', 'Skis\nBoots\nChains\n', 20); put('UH10/Route to Åre.gpx', 48_211, 20); put('UH10/Паспорт.pdf', 812_400, 3)
put('HDD3/homebrew/logs/x', 0, 1); put('SD/Qt/x', 0, 1); put('SD2/APL/x', 0, 1)
for d in ('HDD', 'HDD2'): (root / d).mkdir()

view = QQuickView()
view.setResizeMode(QQuickView.SizeRootObjectToView)
view.resize(768, 1024)
view.setSource(QUrl.fromLocalFile(str(pkg / 'qml/main.qml')))
page = view.rootObject()
page.setProperty('base', 'file://' + str(root))
unit = subprocess.Popen([str(SIM), str(pkg / 'files.exe'), '--id', '0xBA', '--root', str(root), '--live', 'asked', '--state', '0.3,3'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
lines = []
threading.Thread(target=lambda: lines.extend(ln for ln in iter(unit.stdout.readline, '') if 'gets reply' in ln), daemon=True).start()
replies = []


def ask(what): unit.stdin.write(json.dumps(what) + '\n'); unit.stdin.flush()
page.asked.connect(ask)


def until(true):
    end = time.time() + 30
    while not true():
        if time.time() > end: unit.kill(); sys.exit('a picture does not come: see make test')
        while lines:
            r = lines.pop(0).split('gets reply ', 1)[1].rstrip('\n')
            replies.append(json.loads(r)); page.setProperty('reply', r)
        app.processEvents(); time.sleep(0.005)


def shot(name, full):
    x, y, w, h, banner = (10, 56, 748, 856, 0) if full else (8, 499, 748, 397, 179)
    for k, v in zip(('placeX', 'placeY', 'placeWidth', 'placeHeight', 'full', 'banner'), (x, y, w, h, full, banner)): page.setProperty(k, v)
    end = time.time() + 0.7
    until(lambda: time.time() > end)
    view.grabWindow().copy(QRect(x, y - banner, w, h + banner)).save(str(out / f'{name}.png'))


def open_(path):
    n = len(replies)
    page.go(path)
    until(lambda: any(r['is'] == 'list' and r['path'] == path for r in replies[n:]))


view.show()
until(lambda: replies)
shot('files-tile', 0); shot('files-places', 1)
page.setProperty('entry', '\\UH10'); open_('\\UH10'); shot('files-stick', 1)
open_('\\UH10\\Photos')
for i in (0, 2, 3): page.pick(f'Lake {i + 1}.jpg')
shot('files-chosen', 1); page.back()
page.tap(['Lake 3.jpg', 0]); until(lambda: page.findChild(object, 'picture').property('how') == 1); shot('files-picture', 1); page.back()
page.setProperty('entry', '\\UH10'); open_('\\UH10'); page.pick('Holiday film.mp4'); page.lift(False)
own = next(p['path'] for r in replies if r['is'] == 'places' for p in r['rows'] if p['kind'] == 'own')
page.setProperty('entry', own); open_(own)
page.put(); until(lambda: any(r['is'] == 'job' and r.get('permille', 0) > 300 for r in replies)); shot('files-copy', 1)
ask('stop'); until(lambda: any(r.get('end') for r in replies))
unit.kill(); unit.wait()
shutil.rmtree(root)
sys.stdout.flush()
os._exit(0)
