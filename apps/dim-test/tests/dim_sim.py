#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["unicorn>=2.1", "glfw>=2.7"]
# ///
"""ihu-tile-sim.py with a driver display: the arguments are the same.

GraphicsLib.dll's surface 1 is played as we read it in the unit's code (../README.md): two buffers, a picture on display, a layer that a flip switches on, and a
navigation that draws into the same two buffers. A second thread gets an OpenGL context of its own. This shows that the program does what we think is
right. It cannot show that the unit works as we read it.

Set by the environment: DIM_OUT folder for pictures; DIM_NAV flips a second by the navigation; DIM_FAIL one of
  library function size same surface context current swap noflip stuck"""
import importlib.util
import os
import struct
import sys
import threading
import time
from pathlib import Path

SIM = Path(__file__).resolve().parents[3] / 'sim/ihu-tile-sim.py'
spec = importlib.util.spec_from_file_location('tile_sim', SIM)
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)
S, glfw, C = M.S, M.glfw, M.S.C
W, H = 640, 480
OUT, NAV, FAIL = os.environ.get('DIM_OUT'), float(os.environ.get('DIM_NAV', 0)), os.environ.get('DIM_FAIL', '')
CLEAR = bytes(W * H * 4)


class DimSim(M.TileSim):
    second_draws = True

    def __init__(self, o):
        self.dim_win = self.surface = self.bound = None
        self.is_on, self.pending, self.shown, self.turn_of, self.ours, self.nav_count = False, False, 0, 0, 0, 0
        self.pictures, self.nav_next, self.seen = [CLEAR, CLEAR], 0, []
        super().__init__(o)
        self.addr = [0x30000000, 0x3012C000]                 # never touched by the program itself

    def second(self): return threading.get_ident() != self.gui

    def find(self, dll, name):
        if dll == 'graphicslib.dll':
            if FAIL == 'function' and name == 'NGFX_Show': return None
            return getattr(self, 'g_' + name, None)
        return super().find(dll, name)

    def LoadLibraryW(self, name, *_):
        if self.wstr(name).lower() == 'graphicslib.dll':
            if not self.second(): self.problem('GraphicsLib.dll is loaded before Start')
            if FAIL == 'library': self.last_error = 126; return 0
        return super().LoadLibraryW(name)

    def GetProcAddressW(self, mod, name, *_):
        if FAIL == 'function' and self.wstr(name) == 'NGFX_Show': return 0
        return super().GetProcAddressW(mod, name)

    def q_show_QWindow(self, *_):
        super().q_show_QWindow()
        if not self.dim_win:                                 # only the first thread may make windows
            glfw.window_hint(glfw.VISIBLE, not self.o.exit_after and not self.o.close_at)
            glfw.window_hint(glfw.ALPHA_BITS, 8)
            self.dim_win = glfw.create_window(W, H, 'driver display, surface 1', None, None)
            glfw.make_context_current(self.win)
        return 0

    # ---- the layer ----
    def navigation(self):
        """draws into the buffer that is not on display, and flips"""
        if not NAV: return
        while self.now() >= self.nav_next:
            self.nav_next = max(self.nav_next + 1 / NAV, self.now() - 1)
            self.shown ^= 1
            self.pictures[self.shown] = b'\x20\x60\x20\xff' * (W * H)
            self.nav_count += 1

    def flip(self, i):
        self.navigation()
        if FAIL != 'noflip': self.shown = i
        if self.pending: self.is_on, self.pending = True, False

    def g_NGFX_GetSurfaceInfo(self, kind, n, out, *_):
        if (kind, n) != (0, 1): self.problem(f'NGFX_GetSurfaceInfo({kind}, {n}): not the driver display')
        self.navigation()
        w, h = (768, 1024) if FAIL == 'size' else (W, H)
        a, b = self.addr[self.shown], self.addr[self.shown ^ 1]
        self.wr(out, struct.pack('<6I', w, h, 0, a, a if FAIL == 'same' else b, 0x41BF7360))
        return 0

    def g_NGFX_Show(self, n, *_):
        if n != 1: self.problem(f'NGFX_Show({n})')
        self.pending = True
        return 0

    def g_NGFX_Hide(self, *_): self.problem('NGFX_Hide: the navigation would not know'); return 0

    # ---- EGL ----
    def eglTerminate(self, *_): self.problem('eglTerminate: Qt uses the same display'); return 1
    def eglGetError(self, *_): return 0x3003 if FAIL in ('surface', 'context', 'current', 'swap') else 0x3000
    def eglSwapInterval(self, d, n, *_): return 1 if self.second() else super().eglSwapInterval(d, n)

    def eglCreateContext(self, *a):
        if self.second() and FAIL == 'context': return 0
        return super().eglCreateContext(*a)

    def eglCreateWindowSurface(self, d, cfg, w, *rest):
        if not self.second(): return super().eglCreateWindowSurface(d, cfg, w, *rest)
        if FAIL == 'surface': return 0
        self.navigation()
        want, got = (W, H, self.addr[self.shown], self.addr[self.shown ^ 1]), struct.unpack('<4I', self.rd(w, 16))
        if got[:2] != want[:2] or set(got[2:]) != set(want[2:]): self.problem(f'eglCreateWindowSurface gets {got}, not {want}')
        self.pictures, self.order, self.surface = [CLEAR, CLEAR], [self.addr.index(a) for a in got[2:]], 22
        self.flip(self.order[1])
        self.turn_of = 0
        return 22

    def eglMakeCurrent(self, d, draw, *rest):
        if not self.second(): return super().eglMakeCurrent(d, draw, *rest)
        if draw and FAIL == 'current': return 0
        if draw not in (0, self.surface): self.problem(f'eglMakeCurrent({draw})')
        glfw.make_context_current(self.dim_win if draw else None)
        self.bound = draw
        return 1

    def eglDestroySurface(self, d, s, *_):
        if s != self.surface or self.bound: self.problem('eglDestroySurface: another one, or still in use')
        self.surface = None
        return 1

    def eglSwapBuffers(self, *a):
        if not self.second(): return super().eglSwapBuffers()
        if FAIL == 'swap' and self.ours == 3: return 0
        while FAIL == 'stuck' and self.ours == 3: self.rest(0.05)
        e = self.gl.glGetError()
        if e: self.problem(f'OpenGL error {e:#x} on the driver display')
        px = C.create_string_buffer(W * H * 4)
        self.gl.glReadPixels(0, 0, W, H, 0x1908, 0x1401, px)
        i = self.order[self.turn_of]
        self.pictures[i], self.turn_of, self.ours = px.raw, self.turn_of ^ 1, self.ours + 1
        self.flip(i)
        glfw.swap_buffers(self.dim_win)
        if OUT and self.ours in (1, 60, 150): S.write_png(f'{OUT}/dim-{self.ours}.png', W, H, px.raw)
        self.rest(0.012)
        return 1

    def report(self):
        clean = all(p == CLEAR for p in self.pictures)
        print(f'sim: driver display: layer {"on" if self.is_on else "off"}, {self.ours} frames of ours, {self.nav_count} of the navigation, '
              f'buffers {"transparent" if clean else "with a picture"}, surface {"left behind" if self.surface else "given back"}', flush=True)


M.TileSim = DimSim
made = []
init = DimSim.__init__
def keep(self, o): init(self, o); made.append(self)
DimSim.__init__ = keep
leave = S.os._exit
def with_report(code):
    if made: made[0].report()
    leave(code)


class Os:                                                    # only the simulator's own way out tells how things ended
    def __getattr__(self, k): return with_report if k == '_exit' else getattr(os, k)


S.os = Os()
M.main()
