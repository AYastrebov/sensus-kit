#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["PySide6-Essentials>=6.6", "av>=12", "numpy"]
# ///
"""ihu-aa-sim - Android Auto+ (aaayd/SensusAndroidAutoPlus) in a window on a PC.

What is the app's own: core/ (the protocol and TLS, built for the PC) and qml/ (its pages, on the PC's Qt 6).
What is written anew here, after its src/: the connection, decoder, sound and the car. So a mistake in src/ does not show here,
and nothing here says how the unit's decoder, USB driver, sound or speed behave.

  ihu-aa-sim.py                      with a make-believe phone, which shows where it is touched
  ihu-aa-sim.py --phone              with a real phone on a USB cable (adb): in Android Auto's settings tap Version ten times,
                                     then menu: Start head unit server
  ihu-aa-sim.py --phone 192.168.1.7  the same over Wi-Fi
  ihu-aa-sim.py --portrait           asks for 720x1280, which the app itself cannot (a changed copy of core/aa.c is built for it)
  ihu-aa-sim.py --second navigation --source apps/android-auto-plus
                                     asks for a second picture, the map for the driver's display, and shows it in a window of its own
                                     (branch second-map there; cluster: told as the driver's display, navigation: as an extra one)
  ihu-aa-sim.py --test DIR           no window: goes through it all with the make-believe phone, with pictures in DIR

Mouse: a finger. Keys: F full screen, T tile, N night, D driving, R the radio takes the sound or gives it back, V voice button held,
B back, space play/pause, left and right the song before and after, S a picture of the window, Q quit."""
import argparse, ctypes as C, hashlib, inspect, os, queue, re, select, shutil, socket, subprocess, sys, tempfile, threading, time, traceback
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--phone', nargs='?', const='adb', metavar='ADDRESS[:PORT]')
ap.add_argument('--source', type=Path, default=ROOT / 'reference/SensusAndroidAutoPlus', help='a clone of the app')
ap.add_argument('--resolution', type=int, choices=(480, 720, 1080), default=720)
ap.add_argument('--fps', type=int, choices=(30, 60), default=30)
ap.add_argument('--size', type=int, default=100, help='of what is shown, in percent')
ap.add_argument('--portrait', action='store_true')
ap.add_argument('--second', choices=('cluster', 'navigation'))
ap.add_argument('--second-area', default='800x480', metavar='WxH', help='the part of the second picture (800x480) that is used')
ap.add_argument('--protocol', type=int, choices=range(1, 8), default=1, metavar='1-7', help='version 1.x is asked for, as the setting "protocol" of the app')
ap.add_argument('--mic', action='store_true', help="lets the phone hear this PC's microphone when it asks; without it the phone hears silence")
ap.add_argument('--mute', action='store_true')
ap.add_argument('--test', type=Path, metavar='DIR')
ap.add_argument('-v', '--verbose', action='store_true', help='every line of the log')
args = ap.parse_args()
if args.test:
    if args.phone: ap.error('--test is for the make-believe phone')
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    os.environ['QT_QUICK_BACKEND'] = 'software'
SRC = args.source.resolve()
SECOND_W, SECOND_H = map(int, args.second_area.split('x'))
if not (0 < SECOND_W <= 800 and 0 < SECOND_H <= 480) or SECOND_W % 4 or SECOND_H % 4: ap.error('--second-area: at most 800x480, in steps of 4')
if not (SRC / 'core/aa.c').is_file():
    sys.exit(f'{SRC} is not there: git clone -b beta https://github.com/aaayd/SensusAndroidAutoPlus {SRC}')
os.environ.setdefault('QT_LOGGING_RULES', 'qt.qml.context=false')      # how Qt 5.1 names a mouse event, which Qt 6 dislikes
CACHE = Path(os.environ.get('XDG_CACHE_HOME', Path.home() / '.cache')) / 'ihu-aa-sim'

import av  # noqa: E402
import numpy as np  # noqa: E402
from PySide6.QtCore import QEvent, QObject, QPoint, QRectF, Qt, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter  # noqa: E402
from PySide6.QtQuick import QQuickPaintedItem, QQuickView, QQuickWindow  # noqa: E402

T0 = time.monotonic()
def ms(): return int((time.monotonic() - T0) * 1000) + 5000
def log(text, always=True):
    if always or args.verbose: print(f'{(ms() - 5000) / 1000:8.3f} {text}', flush=True)


# ---- the app's core, built for this PC ----
def build_core():
    br = SRC / 'third_party/bearssl'
    files = sorted((SRC / 'core').glob('*.c')) + sorted((br / 'src').rglob('*.c'))
    heads = sorted((SRC / 'core').glob('*.h')) + sorted((br / 'src').glob('*.h')) + sorted((br / 'inc').glob('*.h'))
    mark = hashlib.sha256((inspect.getsource(build_core) + inspect.getsource(compile_core)).encode())
    for f in files + heads: mark.update(f.read_bytes())
    so = CACHE / f'core-{mark.hexdigest()[:16]}{"-portrait" if args.portrait else ""}.so'
    if so.is_file(): return so
    CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CACHE) as d: compile_core(br, files, Path(d)).replace(so)     # two may be started at once
    return so

def compile_core(br, files, out):
    if args.portrait:
        text, old = (SRC / 'core/aa.c').read_text(), 'c->width == 1920 ? 3 :'
        if text.count(old) != 1: sys.exit('core/aa.c has changed: --portrait does not know where to put its number')
        (out / 'aa.c').write_text(text.replace(old, 'c->width == 720 ? 6 : ' + old))
        files[files.index(SRC / 'core/aa.c')] = out / 'aa.c'
    log(f'building the core, {len(files)} files')

    def one(job):
        n, f = job
        o = out / f'{n}.o'
        own = [] if br in f.parents else ['-Wall']
        r = subprocess.run(['clang', '-c', '-O2', '-fPIC', *(own or ['-w']), '-I', SRC / 'core', '-I', br / 'inc', '-I', br / 'src', f, '-o', o], capture_output=True, text=True)
        if r.returncode: raise SystemExit(r.stderr)
        return o
    with ThreadPoolExecutor(os.cpu_count()) as pool: objects = list(pool.map(one, enumerate(files)))
    subprocess.run(['clang', '-shared', '-o', out / 'core.so', *objects], check=True)
    return out / 'core.so'


class Host(C.Structure):                                 # aa_host
    LOG, EVENT = C.CFUNCTYPE(None, C.c_void_p, C.c_int, C.c_char_p), C.CFUNCTYPE(None, C.c_void_p, C.c_int, C.c_int, C.c_int, C.c_char_p)
    VIDEO = C.CFUNCTYPE(None, C.c_void_p, C.c_void_p, C.c_uint32, C.c_uint32, C.c_int)
    AUDIO, COVER = C.CFUNCTYPE(None, C.c_void_p, C.c_int, C.c_void_p, C.c_uint32), C.CFUNCTYPE(None, C.c_void_p, C.c_void_p, C.c_uint32)
    WAKE, MS = C.CFUNCTYPE(None, C.c_void_p), C.CFUNCTYPE(C.c_uint32, C.c_void_p)
    _fields_ = [('ctx', C.c_void_p), ('log', LOG), ('event', EVENT), ('video', VIDEO), ('audio', AUDIO), ('wake', WAKE), ('ms', MS), ('cover', COVER)]
class Config(C.Structure):                               # aa_config
    _fields_ = [(n, C.c_int) for n in 'width height fps margin_w margin_h dpi touch_w touch_h unacked rhd mic hide_clock'.split()] + \
               [('bluetooth', C.c_char * 20), ('protocol', C.c_int), ('name', C.c_char * 40), ('version', C.c_char * 24), ('seed', C.c_ubyte * 32)]
HAS_SECOND = 'aa_second_focus' in (SRC / 'core/aa.h').read_text()        # a second picture: only in our branch second-map
if HAS_SECOND:
    _Host, _Config = Host, Config
    class Host(C.Structure): LOG, EVENT, VIDEO, AUDIO, COVER, WAKE, MS = _Host.LOG, _Host.EVENT, _Host.VIDEO, _Host.AUDIO, _Host.COVER, _Host.WAKE, _Host.MS; _fields_ = _Host._fields_ + [('second', _Host.VIDEO)]
    class Config(C.Structure): _fields_ = _Config._fields_ + [(n, C.c_int) for n in ('second', 'second_margin_w', 'second_margin_h', 'second_dpi')]
elif args.second: sys.exit(f'--second: {SRC} cannot do it; --source apps/android-auto-plus, branch second-map')
class Point(C.Structure): _fields_ = [('id', C.c_int), ('x', C.c_int), ('y', C.c_int)]

def same_layout():
    """the three structures above are copies: the app's header must still say the same"""
    text = re.sub(r'/\*.*?\*/', '', (SRC / 'core/aa.h').read_text(), flags=re.S)
    host = re.findall(r'\(\*(\w+)\)', text[text.index('void *ctx;'):text.index('} aa_host;')])
    conf = text[text.index('int width, height;'):text.index('} aa_config;')]
    conf = [n for d in conf.split(';') if d.strip() for n in re.findall(r'(\w+)(?:\[\d+\])?\s*(?:,|$)', d.strip())]
    ours = [n for n, _ in Config._fields_]
    ours[ours.index('rhd')] = 'right_hand_drive'
    return host == [n for n, _ in Host._fields_[1:]] and conf == ours
if not same_layout(): sys.exit(f'{SRC}/core/aa.h is not the version this simulator was written for (23331ec): its structures have changed')

IDLE, VERSION, TLS, AUTH, DISCOVERY, CHANNELS, RUNNING, ENDED, FAILED = range(9)
EV = 'stage phone video video_focus audio audio_focus mic turn distance song playing'.split() + (['second'] if HAS_SECOND else ['lanes'])
GAIN, GAIN_MOMENT, LOSS, GUIDANCE = 1, 2, 3, 7
HEADS = ['', 'Greeting the phone', 'Securing the connection', "Waiting for the phone's consent", 'Telling the phone about this screen', 'Opening the channels', 'Android Auto']
FULL_W, FULL_H = 748, 856


# ---- the sound: PipeWire mixes the three ----
class Sound:
    RATES = ((48000, 2), (16000, 1), (16000, 1))
    def __init__(self):
        self.got, self.queues = [0, 0, 0], [queue.Queue(200) for _ in range(3)]
        self.on = not args.mute and not args.test and bool(shutil.which('pw-cat'))
        if not self.on: return
        for i in range(3): threading.Thread(target=self.play, args=(i,), daemon=True).start()
    def data(self, stream, b):
        self.got[stream] += len(b)
        if self.on:
            try: self.queues[stream].put_nowait(b)
            except queue.Full: pass
    def play(self, i):
        rate, channels = self.RATES[i]
        while True:
            b = self.queues[i].get()
            p = subprocess.Popen(['pw-cat', '-p', '--raw', '--rate', str(rate), '--channels', str(channels), '--format', 's16', '--latency', '60ms', '-'], stdin=subprocess.PIPE)
            try:
                while b is not None:
                    p.stdin.write(b); p.stdin.flush()
                    try: b = self.queues[i].get(timeout=2)
                    except queue.Empty: b = None
                p.stdin.close()
            except OSError: log('sound: pw-cat has ended')
            p.wait()


# ---- the unit: the core, and what src/session.c, usb.c, net.c, video.c and sound.c do around it ----
class Unit:
    def __init__(self):
        self.L = C.CDLL(str(build_core()))
        self.L.aa_new.restype = C.c_void_p
        libc = C.CDLL(None)
        libc.calloc.restype, libc.calloc.argtypes, libc.free.argtypes = C.c_void_p, [C.c_size_t, C.c_size_t], [C.c_void_p]
        self.alloc = C.CFUNCTYPE(C.c_void_p, C.c_size_t)(lambda n: libc.calloc(1, max(n, 1)))
        self.free = C.CFUNCTYPE(None, C.c_void_p)(lambda p: libc.free(p))
        self.host = Host(None, Host.LOG(self.on_log), Host.EVENT(self.on_event), Host.VIDEO(self.on_video), Host.AUDIO(lambda _, s, p, n: self.on_audio(s, C.string_at(p, n))),
                         Host.WAKE(lambda _: None), Host.MS(lambda _: ms() & 0xFFFFFFFF), Host.COVER(lambda *_: None),
                         *([Host.VIDEO(self.on_second)] if HAS_SECOND else []))
        self.seconds, self.second_frame, self.second_decoded, self.second_on = queue.Queue(), None, 0, 0
        self.lock = threading.RLock()
        self.set = dict(resolution=args.resolution, fps=args.fps, size=args.size, night0=0, mic=1, wireless=1, display=2)
        self.ui = dict(head='Starting', detail='', turn='', distance='', songTitle='', songArtist='', phone='', lines='', stage=0, connected=0, projecting=0, videoBad=0,
                       identity=1, dark=0, guiding=0, sign=0, playing=0)
        self.tail, self.later, self.pictures, self.frame = [], [], queue.Queue(), None
        self.decoded = self.taken = self.generation = 0
        self.night, self.driving, self.on_screen, self.radio, self.music = 0, 0, 0, False, False
        self.again = threading.Event(); self.fingers = {}; self.recorder = None; self.over = False
        self.focus_told = None
        self.sound = Sound()
        self.buffer = C.create_string_buffer(0x4000)
        self.s = C.c_void_p(self.L.aa_new(C.byref(self.host), self.alloc, self.free))
        cert, key = (SRC / 'assets/default-cert.pem').read_bytes(), (SRC / 'assets/default-key.pem').read_bytes()
        if self.L.aa_identity(self.s, cert, len(cert), key, len(key)): sys.exit("the app's certificate cannot be used")
        threading.Thread(target=self.decoder, daemon=True).start()
        if args.second: self.second_focus(1); threading.Thread(target=self.second_decoder, daemon=True).start()
        self.thread = threading.Thread(target=self.guarded, daemon=True); self.thread.start()

    def __getattr__(self, name):                         # unit.touch(...) is aa_touch(core, ...)
        if name.startswith('_') or name == 'L': raise AttributeError(name)
        f = getattr(self.L, 'aa_' + name)
        return lambda *a: self.locked(f, *a)
    def locked(self, f, *a):
        with self.lock: return f(self.s, *a)
    @property
    def stage(self): return self.stage_of()

    # -- called by the core, with the lock held --
    def on_log(self, _, level, t):
        t = t.decode('utf-8', 'replace')
        log(t, level < 2)
        if level < 2: self.tail = (self.tail + [t])[-14:]; self.ui['lines'] = '\n'.join(self.tail)
    def on_video(self, _, p, n, ts, config): self.pictures.put((self.generation, C.string_at(p, n), config))
    def on_second(self, _, p, n, ts, config): self.seconds.put((self.generation, C.string_at(p, n), config))
    def on_audio(self, stream, b):
        if not self.radio: self.sound.data(stream, b)
    def on_event(self, _, e, a, b, t):
        t, u, e = t.decode('utf-8', 'replace'), self.ui, EV[e]
        if e == 'stage':
            u['stage'] = a
            if a <= RUNNING: self.say(HEADS[a], 'Look at the phone: it may ask for permission.' if a == VERSION else '', 1)
            else: self.say('Disconnected' if a == ENDED else 'It did not work', t, 1)
            if a != RUNNING: u.update(projecting=0, guiding=0, playing=0)
            if a in (ENDED, FAILED): self.later.append(lambda: self.microphone(0))
        elif e == 'phone': u['phone'] = t
        elif e == 'video': u['projecting'] = a
        elif e == 'video_focus':
            self.later.append(lambda: self.L.aa_video_focus(self.s, int(bool(a and self.on_screen))))
            if not a: u['projecting'] = 0
        elif e == 'audio_focus': self.later.append(lambda: self.wish(a))
        elif e == 'mic': self.later.append(lambda: self.microphone(a))
        elif e == 'turn':
            u.update(turn=t, sign=a, guiding=b)
            if not b: u['distance'] = ''
        elif e == 'distance': u['distance'] = t
        elif e == 'song' and a < 2: u['songArtist' if a else 'songTitle'] = t
        elif e == 'playing': u['playing'] = a
        elif e == 'second': self.second_on = a; log(f'the second picture {"starts" if a else "stops"}')

    def say(self, head, detail='', connected=0): self.ui.update(head=head, detail=detail, connected=connected)

    # -- the car's sound --
    def wish(self, w):                                   # as wishes() in sound.c, while the car gives all it is asked for
        if w == 1: self.music = True
        answer = LOSS if self.radio or w == 4 else {1: GAIN, 2: GAIN_MOMENT}.get(w, GUIDANCE)
        self.focus_told = answer
        self.audio_focus(answer, 0)
    def take_radio(self):
        self.radio = not self.radio
        log('car: ' + ('the radio has the sound' if self.radio else 'the sound is the app\'s again'))
        if self.stage == RUNNING and self.music: self.focus_told = LOSS if self.radio else GAIN; self.audio_focus(self.focus_told, 1)
    def microphone(self, on):
        """Android Auto 18.2 hangs up on a unit without a microphone ("No audio/mic", seen with a Pixel 10, 2026-12-26), so one is always offered"""
        if on and not self.recorder and not args.test:
            log("the phone listens to " + ("this PC's microphone" if args.mic else 'silence: --mic opens the microphone'))
            self.recorder = stop = threading.Event()
            threading.Thread(target=self.record, args=(stop,), daemon=True).start()
        elif not on and self.recorder: self.recorder.set(); self.recorder = None; log('the phone has stopped listening')
    def record(self, stop):
        p = subprocess.Popen(['pw-cat', '-r', '--raw', '--rate', '16000', '--channels', '1', '--format', 's16', '-'], stdout=subprocess.PIPE) if args.mic else None
        while not stop.is_set():
            if p: b = p.stdout.read(2048)
            else: b = bytes(2048); stop.wait(1024 / 16000)
            if len(b) < 2048: break
            if not stop.is_set(): self.mic(b, 1024)
        if p: p.terminate(); p.wait()

    # -- the pictures --
    def decoder(self):
        codec, mine, config = None, -1, b''
        while True:
            generation, b, is_config = self.pictures.get()
            if generation != self.generation: continue
            if mine != generation:
                mine, config = generation, b''
                codec = av.CodecContext.create('h264', 'r'); codec.thread_count = 1; codec.flags |= 0x80000      # AV_CODEC_FLAG_LOW_DELAY
            if is_config: config = b
            else:
                try:
                    for f in codec.decode(av.Packet(config + b)):
                        x, y, w, h = self.crop
                        if (f.width, f.height) != self.asked and not self.decoded: log(f'the phone sends {f.width}x{f.height}, not {self.asked}')
                        a = f.to_ndarray(format='bgra')[y:y + h, x:x + w]
                        self.frame = np.ascontiguousarray(a); self.decoded += 1
                    config = b''
                except av.error.FFmpegError as e:
                    log(f'decoder: {e}; a whole picture is asked for')
                    codec = av.CodecContext.create('h264', 'r'); codec.thread_count = 1
                    if self.on_screen: self.video_focus(0); self.video_focus(1)
            self.video_done(1)

    def second_decoder(self):
        codec, mine, config = None, -1, b''
        x, y = (800 - SECOND_W) // 2, (480 - SECOND_H) // 2
        while True:
            generation, b, is_config = self.seconds.get()
            if generation != self.generation: continue
            if mine != generation or codec is None:
                mine, codec = generation, av.CodecContext.create('h264', 'r'); codec.thread_count = 1; codec.flags |= 0x80000
            if is_config: config = b
            else:
                try:
                    for f in codec.decode(av.Packet(config + b)):
                        if not self.second_decoded: log(f'the second picture is {f.width}x{f.height}')
                        self.second_frame = np.ascontiguousarray(f.to_ndarray(format='bgra')[y:y + SECOND_H, x:x + SECOND_W]); self.second_decoded += 1
                    config = b''
                except av.error.FFmpegError as e:
                    log(f'second decoder: {e}; a whole picture is asked for')
                    codec = None; self.second_focus(0); self.second_focus(1)
            self.second_done(1)

    # -- one connection after the other --
    def guarded(self):
        try: self.connections()
        except Exception: traceback.print_exc(); os._exit(1)
    def connections(self):
        failed = 0
        while not self.over:
            link = self.find()
            if not link: self.again.wait(2); self.again.clear(); continue
            self.again.clear()
            got = self.talk(link)
            link.close()
            if self.over: return
            if self.again.is_set(): self.again.clear(); failed = 0; continue
            if not got and args.phone: self.say('Phone found', "It does not answer. In Android Auto's settings, menu: Start head unit server.", 0); self.ui['stage'] = 0
            failed = failed + 1 if self.stage == FAILED else 0
            if got and failed != 1: log('waiting for "Try again"'); self.again.wait(); self.again.clear(); failed = 0
            else: self.again.wait(3); self.again.clear()

    def find(self):
        if not args.phone: return Demo.connect()
        host, _, port = args.phone.partition(':')
        if host == 'adb':
            adb = shutil.which('adb') or str(Path.home() / 'Android/Sdk/platform-tools/adb')
            try: r = subprocess.run([adb, 'forward', 'tcp:5277', 'tcp:5277'], capture_output=True, text=True, timeout=20)
            except (OSError, subprocess.TimeoutExpired) as e: self.say('adb does not work', str(e)); return None
            if r.returncode: self.say('Connect your phone', 'By cable, with USB debugging allowed. adb says: ' + r.stderr.strip()); return None
            host, port = '127.0.0.1', '5277'
        try: s = socket.create_connection((host, int(port or 5277)), 3)
        except OSError as e: self.say('Connect your phone', f"{e}. In Android Auto's settings, menu: Start head unit server."); return None
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        return s

    def talk(self, link):                                # 1: the phone has said something
        S, h = self.set, self.set['resolution']
        if args.portrait: w, h = 720, 1280
        else: w = {480: 800, 720: 1280, 1080: 1920}[h]
        used_w, used_h = w, h
        if args.portrait: used_h = round(w * FULL_H / FULL_W) & ~3
        else: used_w = min(w, h * FULL_W // FULL_H + 2 & ~3)
        c = Config(width=w, height=h, fps=S['fps'], margin_w=w - used_w, margin_h=h - used_h, dpi=160 * used_w * S['size'] // (FULL_W * 100), touch_w=used_w, touch_h=used_h,
                   unacked=4 if not args.phone or args.phone == 'adb' else 8, mic=S['mic'], protocol=args.protocol, name=b'Android Auto+', version=VERSION_NAME.encode(), seed=(C.c_ubyte * 32)(*os.urandom(32)))
        if args.second: c.second, c.second_margin_w, c.second_margin_h, c.second_dpi = {'cluster': 1, 'navigation': 2}[args.second], 800 - SECOND_W, 480 - SECOND_H, 140
        with self.lock:
            self.generation += 1; self.decoded = self.second_decoded = self.second_on = 0; self.frame = self.second_frame = None; self.later.clear(); self.fingers.clear(); self.music = False
            self.crop, self.asked, self.used = ((w - used_w) // 2, (h - used_h) // 2, used_w, used_h), (w, h), (used_w, used_h)
            self.ui.update(phone='', turn='', distance='', songTitle='', songArtist='', sign=0)
            self.start(C.byref(c)); self.L.aa_driving(self.s, 27 if self.driving else 0); self.L.aa_night(self.s, self.is_night()); self.L.aa_video_focus(self.s, self.on_screen)
        link.setblocking(False)
        out, got, ticked, leaving = b'', 0, 0, 0
        while IDLE < self.stage <= RUNNING:
            while len(out) < 65536 and (n := self.next_out(self.buffer, 0x4000)) > 0: out += self.buffer.raw[:n]
            r, w_, _ = select.select([link], [link] if out else [], [], .005)
            try:
                if w_: out = out[link.send(out):]
                if r:
                    b = link.recv(65536)
                    if not b: self.drop(b'the connection was closed by the phone'); break
                    got = 1; self.feed(b, len(b))
            except BlockingIOError: pass
            except OSError as e: self.drop(str(e).encode()); break
            while self.later:
                with self.lock: self.later.pop(0)()
            if ms() - ticked >= 100: ticked = ms(); self.tick()
            if (self.again.is_set() or self.over) and not leaving: leaving = ms(); self.bye()
            if leaving and ms() - leaving > 500: self.drop(b'started again')
        while self.later:
            with self.lock: self.later.pop(0)()
        return got

    # -- the driver --
    def is_night(self): return int(self.set['night0'] == 2 or self.set['night0'] == 0 and self.night)
    def tell_car(self): self.locked(self.L.aa_night, self.is_night()); self.locked(self.L.aa_driving, 27 if self.driving else 0)
    def screen(self, on):
        if on != self.on_screen: self.on_screen = on; self.video_focus(on)
    def press(self, code): self.key(code, 1); self.key(code, 0)
    def finger(self, kind, i, x, y):                     # session_touch
        if self.stage != RUNNING: return
        f, (w, h) = self.fingers, self.used
        if kind == 0 and len(f) < 10: f[i] = [min(set(range(10)) - {v[0] for v in f.values()}), 0, 0]
        if kind != 3 and i not in f: return
        if kind != 3: f[i][1:] = x * w // 10000, y * h // 10000
        if kind == 2 or not f: return
        points = sorted(f.values())
        index = 0 if kind == 3 else points.index(f[i])
        action = 2 if kind == 3 else (0 if len(f) == 1 else 5) if kind == 0 else (1 if len(f) == 1 else 6)
        self.touch(action, index, (Point * len(points))(*map(tuple, points)), len(points))
        if kind == 1: del f[i]
    def command(self, what, v):                          # onCommand of shell.cpp
        if what == 1: self.again.set()
        elif what == 2: self.video_focus(1)
        elif what in (3, 4, 5, 6, 7, 8, 11):
            self.set[{3: 'resolution', 4: 'fps', 5: 'size', 6: 'night0', 7: 'mic', 8: 'wireless', 11: 'display'}[what]] = v
            if what == 6: self.tell_car()
        elif what == 10 and v in (85, 87, 88): self.press(v)
    def quit(self):
        self.over = True; self.again.set(); self.thread.join(2)
        self.microphone(0)


# ---- the make-believe phone: the protocol is that of the app's tests/phone.py, the screen is painted here ----
class Demo:
    now = None
    @classmethod
    def connect(cls):
        ours, theirs = socket.socketpair()
        cls.now = cls(theirs)
        return ours
    def __init__(self, link):
        sys.path.insert(0, str(SRC / 'tests')); sys.dont_write_bytecode = True
        import phone
        self.pb, self.unpb, self.one = phone.pb, phone.unpb, phone.one
        certs = CACHE / 'phone'
        if not (certs / 'phone.pem').is_file() or time.time() - (certs / 'phone.pem').stat().st_mtime > 25 * 86400: phone.certificates(str(certs))
        self.p = phone.Phone(str(certs / 'phone.pem'), str(certs / 'phone.key'))
        self.link, self.spots, self.count, self.playing, self.tone, self.touched, self.keys, self.assist = link, [], 0, False, 0, 0, [], 0
        self.focus = 0
        threading.Thread(target=self.guarded, daemon=True).start()
    def guarded(self):
        try: self.run()
        except OSError: pass
        except Exception:
            if not (UNIT and UNIT.over): log('the make-believe phone has found a mistake:'); traceback.print_exc()
        finally: self.link.close()

    def run(self):
        p, pb = self.p, self.pb
        opened = started = second = False; second_at = second_sent = 0
        sent = at = sound_at = 0
        self.link.setblocking(False)
        while True:
            r, w, _ = select.select([self.link], [self.link] if p.out else [], [], .003)
            if r:
                b = self.link.recv(65536)
                if not b: return
                p.feed(b)
            if w: p.out = p.out[self.link.send(p.out):]
            for ch, _, mid, m in p.got:
                if (ch, mid) == (1, 0x8008):
                    on = self.one(m, 1) == 1
                    if on != started:
                        started = on
                        if on: p.message(1, 0x8001, pb((1, 1), (2, 0))); self.encoder(); sent = p.acks.get(1, 0)
                        else: p.message(1, 0x8002)
                elif (ch, mid) == (11, 0x8008):
                    on = self.one(m, 1) in (1, 4)
                    if on != second:
                        second = on
                        if on: p.message(11, 0x8001, pb((1, 2), (2, 0))); self.map = self.new_encoder(800, 480, 30); second_sent = p.acks.get(11, 0)
                        else: p.message(11, 0x8002)
                elif (ch, mid) == (0, 15): p.message(0, 16)
                elif (ch, mid) == (0, 19): self.focus = self.one(m, 1); self.playing = self.focus == 1
                elif (ch, mid) == (3, 0x8003):
                    for f, v in m:
                        if f == 10: self.night = self.one(self.unpb(v), 1, 0)
                        if f == 13: self.driving = self.one(self.unpb(v), 1, 0)
            p.got.clear(); p.log.clear()
            if p.services and not opened:
                opened = True
                self.asks()
                p.open_all()
                p.message(9, 0x8003, pb((1, 1))); p.message(9, 0x8004, pb((1, 'Harbour Street'), (2, 2), (3, 4))); p.message(9, 0x8005, pb((1, 350), (2, 20)))
                self.song()
            for t in p.touches: self.finger(t)
            p.touches.clear()
            for code, down in p.keys:
                if down: self.key(code)
            p.keys.clear()
            if p.holds: p.holds.clear(); self.assist = time.monotonic() + 3; self.keys.append('voice')
            now = time.monotonic()
            if started and now >= at and sent - p.acks.get(1, 0) < 4:
                at = max(at + 1 / self.fps, now - .1)
                for b in self.picture(): p.data(1, int(now * 1e6), b); sent += 1
            if second and now >= second_at and second_sent - p.acks.get(11, 0) < 4:
                second_at = max(second_at + 1 / 30, now - .1)
                for b in self.map_picture(): p.data(11, int(now * 1e6), b); second_sent += 1
            if self.playing and now >= sound_at:
                sound_at = max(sound_at, now - .2) + 1024 / 48000
                t = (np.arange(1024) + self.tone) / 48000; self.tone += 1024
                note = (262, 330, 392, 523)[self.tone // 24000 % 4]
                a = (np.sin(2 * np.pi * note * t) * 2500).astype('<i2')
                p.data(4, int(now * 1e6), np.repeat(a, 2).tobytes())

    night, driving = 0, 27
    def asks(self):
        """what the unit has said about its screen"""
        v = self.unpb(self.one(self.p.services[1][1], 4)); g = lambda n: self.one(v, n, 0)
        self.w, self.h = {1: (800, 480), 2: (1280, 720), 3: (1920, 1080), 6: (720, 1280)}[g(1)]
        self.fps = 60 if g(2) == 1 else 30
        self.mw, self.mh, self.dpi = g(3), g(4), g(5)
        self.canvas = QImage(self.w, self.h, QImage.Format_RGB32)
    def encoder(self): self.enc = self.new_encoder(self.w, self.h, self.fps); self.pts = 0
    def new_encoder(self, w, h, fps):
        e = av.CodecContext.create('libx264', 'w')
        e.width, e.height, e.pix_fmt, e.time_base, e.framerate = w, h, 'yuv420p', Fraction(1, fps), fps
        e.bit_rate, e.gop_size = 4_000_000, 60
        e.options = {'preset': 'ultrafast', 'tune': 'zerolatency', 'profile': 'baseline'}
        return e
    maps = 0
    def map_picture(self):
        """the second display: roads that move, magenta in the margins"""
        v = self.unpb(self.one(self.p.services[11][1], 4)); w, h = 800 - self.one(v, 3, 0), 480 - self.one(v, 4, 0)
        image = QImage(800, 480, QImage.Format_RGB32); q = QPainter(image)
        q.fillRect(0, 0, 800, 480, QColor('#ff00ff')); q.translate((800 - w) / 2, (480 - h) / 2); q.setClipRect(0, 0, w, h)
        q.fillRect(0, 0, w, h, QColor('#101820')); s = h / 4; shift = self.maps * 2 % s
        for i in range(-1, 9): q.fillRect(QRectF(0, i * s + shift, w, s / 8), QColor('#38444c')); q.fillRect(QRectF(i * s, 0, s / 8, h), QColor('#38444c'))
        q.fillRect(QRectF(w / 2 - s / 12, 0, s / 6, h * .7), QColor('#ff7800'))
        f = QFont('sans-serif'); f.setPixelSize(max(12, h // 16)); q.setFont(f); q.setPen(QColor('white')); q.drawText(QRectF(12, 8, w - 24, h / 4), 0, f'Second display {w}x{h}\npicture {self.maps}'); q.end()
        a = np.frombuffer(image.constBits(), np.uint8).reshape(480, 800, 4)
        f = av.VideoFrame.from_ndarray(a, format='bgra'); f.pts = self.maps; self.maps += 1
        return [bytes(x) for x in self.map.encode(f)]
    def picture(self):
        self.paint()
        a = np.frombuffer(self.canvas.constBits(), np.uint8).reshape(self.h, self.canvas.bytesPerLine(), 1)[:, :self.w * 4].reshape(self.h, self.w, 4)
        f = av.VideoFrame.from_ndarray(a, format='bgra'); f.pts = self.pts; self.pts += 1
        return [bytes(x) for x in self.enc.encode(f)]
    def areas(self):
        w, h = self.w - self.mw, self.h - self.mh
        b = h / 9
        return {n: QRectF(w * i / 4 + 6, h - b - 6, w / 4 - 12, b) for i, n in enumerate(('back', 'play', 'next', 'exit'))}
    def paint(self):
        self.count += 1
        w, h = self.w - self.mw, self.h - self.mh
        q = QPainter(self.canvas)
        q.fillRect(0, 0, self.w, self.h, QColor('#ff00ff'))        # the margins: must never be seen
        q.translate(self.mw / 2, self.mh / 2); q.setClipRect(0, 0, w, h)
        q.setRenderHint(QPainter.Antialiasing)
        q.fillRect(0, 0, w, h, QColor('#101820' if self.night else '#e8ece8'))
        ink = QColor('#ffffff' if self.night else '#202020')
        q.setPen(Qt.NoPen); q.setBrush(QColor('#28343c' if self.night else '#c8d0c8'))
        s = h / 6; shift = self.count * 1.5 % s                    # a street map that moves
        for i in range(-1, 8): q.drawRect(QRectF(0, i * s + shift, w, s / 6)); q.drawRect(QRectF(i * s + s / 3, 0, s / 6, h))
        q.setBrush(QColor('#ff7800')); q.drawEllipse(QRectF(w / 2 - s / 6, h * .6, s / 3, s / 3))
        f = QFont('sans-serif'); f.setPixelSize(max(12, h // 28)); q.setFont(f); q.setPen(ink)
        text = (f'Make-believe phone\n{self.w}x{self.h}, shown {w}x{h}, {self.dpi} dpi\npicture {self.count}, touches {self.touched}\n'
                f'{"driving" if self.driving else "parked"}, {"night" if self.night else "day"}, sound {({1: "ours", 3: "taken", 2: "a moment", 7: "speech"}).get(self.focus, "-")}\nlast key: {self.keys[-1] if self.keys else "-"}')
        q.fillRect(QRectF(8, 8, w - 16, h * .22), QColor(0, 0, 0, 160)); q.setPen(QColor('white')); q.drawText(QRectF(18, 14, w - 36, h * .22), 0, text)
        if time.monotonic() < self.assist: q.fillRect(QRectF(0, h * .4, w, h * .12), QColor('#3531e0')); q.drawText(QRectF(0, h * .4, w, h * .12), Qt.AlignCenter, 'Listening ...')
        for n, r in self.areas().items():
            q.setPen(Qt.NoPen); q.setBrush(QColor('#ed5b00' if n == 'play' and self.playing else '#404850')); q.drawRoundedRect(r, 12, 12)
            q.setPen(QColor('white')); q.drawText(r, Qt.AlignCenter, 'pause' if n == 'play' and self.playing else n)
        q.setPen(Qt.NoPen); q.setBrush(QColor(255, 0, 0, 200))
        for x, y, _ in self.spots: q.drawEllipse(QPoint(x, y), h // 24, h // 24)
        q.end()
    def finger(self, t):
        action, index, points = t
        if action in (0, 5): self.touched += 1
        if action == 0:
            for n, r in self.areas().items():
                if r.contains(points[0][0], points[0][1]): self.tap(n)
        self.spots = [x for i, x in enumerate(points) if not (action in (1, 6) and i == index)]
    def tap(self, n):
        self.keys.append('tap ' + n)
        if n == 'play': self.play()
        elif n == 'exit': self.p.message(1, 0x8007, self.pb((1, 0), (2, 2), (3, 1)))
    def key(self, code):
        self.keys.append({85: 'play/pause', 87: 'next', 88: 'previous', 4: 'back', 84: 'search'}.get(code, str(code)))
        if code == 85: self.play()
    def play(self):
        self.p.message(0, 18, self.pb((1, 4 if self.playing else 1)))
        self.playing = False                             # until the car has answered
        self.song()
    def song(self): self.p.message(10, 0x8003, self.pb((1, 'Four Notes'), (2, 'The Simulators'), (3, 'Test'))); self.p.message(10, 0x8001, self.pb((1, 2)))


# ---- the window: what src/shell.cpp does ----
class Picture(QQuickPaintedItem):
    image = None
    def paint(self, painter):
        if self.image is not None:
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.drawImage(self.boundingRect(), self.image)


class Window(QObject):
    PLACES = {3: (8, 320, 748, 576, 499), 4: (10, 56, 748, 856, 56)}
    def __init__(self, unit):
        super().__init__()
        self.unit, self.told, self.layout, self.problems = unit, {}, 4, []
        self.view = v = QQuickView()
        v.setTitle('Android Auto+ simulator'); v.setResizeMode(QQuickView.SizeRootObjectToView); v.setColor(QColor('#304050')); v.resize(768, 1024)
        v.setMinimumSize(v.size()); v.setMaximumSize(v.size())         # the page counts in the unit's own points
        v.engine().warnings.connect(lambda ws: [self.problems.append(w.toString()) or log('qml: ' + w.toString()) for w in ws])
        v.setSource(QUrl.fromLocalFile(str(SRC / 'qml/main.qml')))
        self.root = v.rootObject()
        if not self.root: sys.exit('main.qml does not load')
        self.picture = Picture(); self.picture.setParentItem(v.contentItem()); self.picture.setZ(10); self.picture.setVisible(False)
        self.root.command.connect(unit.command); self.root.finger.connect(unit.finger)
        self.root.fullScreenAsked.connect(lambda: self.place(4))
        self.set(mouseOnly=1, version=VERSION_NAME + ' (simulator)')
        self.place(4)
        v.installEventFilter(self); v.show()
        self.second, self.second_taken = None, 0
        if args.second:
            self.second = w = QQuickWindow(); w.setTitle("Driver's display"); w.setColor(QColor('black')); w.resize(SECOND_W, SECOND_H)
            self.second_picture = Picture(); self.second_picture.setParentItem(w.contentItem()); self.second_picture.setSize(w.size().toSizeF()); w.show()
            w.installEventFilter(self)
        self.timer = QTimer(self); self.timer.setTimerType(Qt.PreciseTimer); self.timer.timeout.connect(self.beat); self.timer.start(10)
    def set(self, **k):
        for n, v in k.items():
            if self.told.get(n) != v:
                self.told[n] = v
                if not self.root.setProperty(n, v): self.problems.append('no property ' + n)
    def place(self, state):
        x, y, w, h, free = self.PLACES[state]
        self.layout = state
        self.set(safeX=x, safeY=y, safeWidth=w, safeHeight=h, freeY=free, layoutState=state)
        self.picture.setPosition(QPoint(x, y)); self.picture.setSize(QRectF(0, 0, w, h).size())
        self.unit.screen(int(state == 4))
    def beat(self):
        u = self.unit
        u.ui['dark'] = u.is_night()
        self.set(**u.ui, **u.set)
        show = self.layout == 4 and u.ui['projecting'] == 1 and u.frame is not None
        if show and u.taken != u.decoded:
            u.taken, a = u.decoded, u.frame
            self.picture.image = QImage(a.data, a.shape[1], a.shape[0], a.shape[1] * 4, QImage.Format_RGB32).copy(); self.picture.update()
        if show != self.picture.isVisible(): self.picture.setVisible(show)
        if self.second and self.second_taken != u.second_decoded and (a := u.second_frame) is not None:
            self.second_taken = u.second_decoded
            self.second_picture.image = QImage(a.data, a.shape[1], a.shape[0], a.shape[1] * 4, QImage.Format_RGB32).copy(); self.second_picture.update()
    def shot(self, path):
        self.view.grabWindow().save(str(path)); log(f'picture: {path}')
        if self.second: self.second.grabWindow().save(str(Path(path).with_suffix('')) + '-second.png')
    def eventFilter(self, _, e):
        if e.type() == QEvent.Close: QGuiApplication.quit()
        if e.type() != QEvent.KeyPress or e.isAutoRepeat(): return False
        u, k = self.unit, e.key()
        if k == Qt.Key_F: self.place(4)
        elif k == Qt.Key_T: self.place(3)
        elif k == Qt.Key_N: u.night ^= 1; u.tell_car()
        elif k == Qt.Key_D: u.driving ^= 1; u.tell_car()
        elif k == Qt.Key_R: u.take_radio()
        elif k == Qt.Key_V: log('voice button: %s' % {1: 'the phone is asked to listen', -1: 'it listens already', 0: 'no phone'}[u.voice()])
        elif k == Qt.Key_B: u.press(4)
        elif k in (Qt.Key_Space, Qt.Key_MediaPlay, Qt.Key_MediaTogglePlayPause): u.press(85)
        elif k == Qt.Key_Right: u.press(87)
        elif k == Qt.Key_Left: u.press(88)
        elif k == Qt.Key_S: self.shot(Path.cwd() / time.strftime('aa-sim-%H%M%S.png'))
        elif k == Qt.Key_Q: QGuiApplication.quit()
        else: return False
        return True


# ---- the test ----
def test(app, unit, win):
    from PySide6.QtTest import QTest
    args.test.mkdir(parents=True, exist_ok=True)
    fails = []
    def check(what, ok, detail=''):
        print(('PASS  ' if ok else 'FAIL  ') + what + ('' if ok else f'  -> {detail}'), flush=True)
        if not ok: fails.append(what)
    def wait(t):                                         # QTest.qWait would hold up the other threads
        end = time.monotonic() + t / 1000
        while time.monotonic() < end: app.processEvents(); time.sleep(.003)
    def until(what, s=10):
        end = time.monotonic() + s
        while time.monotonic() < end:
            wait(15)
            if what(): return True
        return False
    def shot(name): win.shot(args.test / (name + '.png'))
    def tap(x, y): QTest.mouseClick(win.view, Qt.LeftButton, Qt.NoModifier, QPoint(int(x), int(y)))
    def on_phone(name):                                  # where a button of the phone lies in the window
        r, (w, h) = Demo.now.areas()[name].center(), unit.used
        return 10 + r.x() * 748 / w, 56 + r.y() * 856 / h
    key = lambda k: QTest.keyClick(win.view, k)
    check('the page loads without a complaint', not win.problems, win.problems)
    check('from the greeting to pictures', until(lambda: unit.stage == RUNNING and win.picture.isVisible() and unit.decoded > 30, 20), (unit.stage, unit.decoded, unit.ui['head']))
    d = Demo.now
    n, t = unit.decoded, time.monotonic(); wait(3000); rate = (unit.decoded - n) / (time.monotonic() - t)
    check(f'pictures keep coming: {rate:.0f} a second of {unit.set["fps"]}', rate > unit.set['fps'] * .8)
    a = unit.frame; w, h = unit.used
    check(f'only the part inside the margins is shown: {a.shape[1]}x{a.shape[0]} of {d.w}x{d.h}', a.shape[:2] == (h, w) and not ((a[:, [0, -1], 1] < 60) & (a[:, [0, -1], 0] > 200)).any())
    if args.second:
        n, t = unit.second_decoded, time.monotonic(); wait(3000); rate = (unit.second_decoded - n) / (time.monotonic() - t); b = unit.second_frame
        check(f'the second picture runs beside it: {rate:.0f} a second', rate > 24, rate)
        check(f'and is cut to its own area: {b.shape[1]}x{b.shape[0]}', b.shape[:2] == (SECOND_H, SECOND_W) and not ((b[:, [0, -1], 1] < 60) & (b[:, [0, -1], 0] > 200)).any() and win.second_picture.image is not None)
    shot('1-phone')
    n = d.touched; x, y = 300, 500
    QTest.mousePress(win.view, Qt.LeftButton, Qt.NoModifier, QPoint(x, y)); ok = until(lambda: d.spots, 3)
    px, py = (d.spots or [(0, 0, 0)])[0][:2]
    check('a finger arrives where it is put', ok and abs(px - (x - 10) * w / 748) < 3 and abs(py - (y - 56) * h / 856) < 3, d.spots)
    wait(200); shot('2-finger')
    QTest.mouseRelease(win.view, Qt.LeftButton, Qt.NoModifier, QPoint(x, y)); check('and leaves', until(lambda: not d.spots, 3) and d.touched == n + 1)
    tap(*on_phone('play')); check('music: the phone asks, the car gives the sound, and it comes', until(lambda: d.focus == 1 and unit.sound.got[0] > 48000 * 4, 5), (d.focus, unit.sound.got))
    key(Qt.Key_R); check('the radio takes the sound: the phone stops', until(lambda: d.focus == 3 and not d.playing, 3), d.focus)
    key(Qt.Key_R); check('and goes on after it', until(lambda: d.focus == 1 and d.playing, 3), d.focus)
    key(Qt.Key_N); key(Qt.Key_D); check('night and driving are told', until(lambda: d.night == 1 and d.driving == 27, 3), (d.night, d.driving))
    key(Qt.Key_V); check('the voice button', until(lambda: 'voice' in d.keys, 3), d.keys)
    wait(500); shot('3-night')
    key(Qt.Key_T); check('on the tile the picture goes', until(lambda: not win.picture.isVisible() and unit.ui['projecting'] == 0, 3)); wait(200); shot('4-tile')
    if args.second: n = unit.second_decoded; wait(1000); check('the second one goes on meanwhile', unit.second_decoded > n + 20, unit.second_decoded - n)
    n = unit.decoded; key(Qt.Key_F); check('and comes back', until(lambda: win.picture.isVisible() and unit.decoded > n + 5, 5))
    tap(*on_phone('exit')); check('the way out leads to the app', until(lambda: not win.picture.isVisible(), 3)); wait(200); shot('5-app')
    tap(234, 436); check('and its button back', until(lambda: win.picture.isVisible(), 5), unit.ui['projecting'])
    tap(*on_phone('exit')); until(lambda: not win.picture.isVisible(), 3)
    tap(384, 862); wait(300); shot('6-settings')
    tap(634, 862); wait(300); shot('7-log')
    old = Demo.now; unit.set['resolution'] = 480 if not args.portrait else 720; unit.command(1, 0)
    check('a new start, with another resolution', until(lambda: Demo.now is not old and unit.stage == RUNNING and unit.decoded > 5, 15) and Demo.now.h == (480 if not args.portrait else 1280), (unit.stage, unit.decoded))
    check('nothing to complain about in the page', not win.problems, win.problems)
    print(f'{len(fails)} failed' if fails else 'all passed')
    return bool(fails)


VERSION_NAME = re.search(r'^VersionName\s*=\s*(\S+)', (SRC / 'app.conf').read_text(), re.M)[1]
UNIT = None
def main():
    global UNIT
    app = QGuiApplication(sys.argv[:1])
    UNIT = unit = Unit()
    win = Window(unit)
    if args.test: code = test(app, unit, win)
    else:
        import signal
        signal.signal(signal.SIGINT, lambda *_: app.quit())
        print(__doc__.split('\n\n')[-1])
        code = app.exec()
    win.timer.stop(); unit.quit()
    sys.stdout.flush(); os._exit(int(code))              # threads may still be in the core


if __name__ == '__main__': main()
