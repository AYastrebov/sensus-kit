/* SPDX-License-Identifier: MIT
 * Draws a test pattern on the driver display, in a thread with an OpenGL context of its own. Nothing here runs before somebody presses Start.
 *
 * Where it draws: "surface 1" of the unit's GraphicsLib.dll, 640x480, the plane that the navigation's map uses (see ../README.md).
 * All of that was read in the unit's code; this program is there to find out whether it is true.
 *
 * It measures too. The third word of NGFX_GetSurfaceInfo is the buffer on display, so it can tell whether a frame of ours got there, and how
 * often somebody else (the navigation) changes the picture: watched for two seconds before the drawing and three after it.
 *
 * It never calls NGFX_Hide: the navigation shares that switch and would not know. At the end both buffers are wiped to transparent.
 * It never calls eglTerminate: Qt uses the same display in this process. */
extern "C" {
#include <ihu/egl.h>
#include <ihu/gles2.h>
}

enum { DIM_W = 640, DIM_H = 480, DIM_DRAW = 10000, DIM_BEFORE = 2000, DIM_AFTER = 3000 };
enum DimStep { DIM_IDLE, DIM_LIBRARY, DIM_SURFACE, DIM_WATCH, DIM_DISPLAY, DIM_CONFIG, DIM_CONTEXT, DIM_WINDOW, DIM_CURRENT, DIM_SHOW, DIM_PATTERN, DIM_WIPE,
  DIM_WATCH_AFTER };
enum DimResult { DIM_NONE, DIM_RUNNING, DIM_DONE, DIM_STOPPED, DIM_FAILED };
static struct {
  volatile int step, result, stop, busy, frames, flips, before, after, left;
} dim;

struct DimInfo { int w, h, zero; DWORD shown, back; DWORD more; };
struct DimWindow { int w, h; DWORD first, second; int spare[8]; };       /* Qt's plugin gives a larger one too; the window layer reads four words */
static void (*dim_info)(int, unsigned, DimInfo *);
static void (*dim_show)(unsigned);

static void dim_at(int step) { dim.step = step; ihu_log(L"[dim] step %d", step); }

static DWORD dim_shown() { DimInfo i = {}; dim_info(0, 1, &i); return i.shown; }

/* how often the picture changes without us */
static int dim_watch(DWORD ms)
{
  DWORD begin = GetTickCount(), was = dim_shown();
  int n = 0;
  while (!dim.stop && GetTickCount() - begin < ms) {
    Sleep(20);
    DWORD now = dim_shown();
    if (now != was) n++;
    was = now;
  }
  return n;
}

static void dim_box(int x, int y, int w, int h, float r, float g, float b)        /* from the top left */
{
  glScissor(x, DIM_H - y - h, w, h);
  glClearColor(r, g, b, 1);
  glClear(GL_COLOR_BUFFER_BIT);
}

static void dim_pattern(DWORD t)
{
  dim_box(0, 0, DIM_W, DIM_H, 1, 1, 1);                                            /* a white frame shows how much of it can be seen */
  dim_box(6, 6, DIM_W - 12, DIM_H - 12, 0.04f, 0.10f, 0.25f);
  dim_box(20, 20, 70, 70, 0.9f, 0.1f, 0.1f);                                       /* red is top left, green top right, blue bottom left, yellow bottom right */
  dim_box(DIM_W - 90, 20, 70, 70, 0.1f, 0.8f, 0.2f);
  dim_box(20, DIM_H - 90, 70, 70, 0.2f, 0.4f, 1);
  dim_box(DIM_W - 90, DIM_H - 90, 70, 70, 1, 0.9f, 0.1f);
  dim_box(DIM_W / 2 - 1, 120, 2, 240, 0.6f, 0.6f, 0.6f);
  int at = (int)(t % 4000);                                                        /* there and back in four seconds */
  if (at > 2000) at = 4000 - at;
  dim_box(20 + at * (DIM_W - 80) / 2000, 200, 40, 80, 1, 0.47f, 0);
  int left = (int)((DIM_DRAW - (t < DIM_DRAW ? t : DIM_DRAW)) / 1000);             /* a square for each second to come */
  for (int i = 0; i < left; i++) dim_box(160 + i * 36, 50, 24, 24, 1, 1, 1);
}

/* true: went to its end or was stopped */
static bool dim_draw(EGLDisplay d, EGLSurface s)
{
  DWORD begin = GetTickCount(), was = 0, slowest = 0;
  bool good = true;
  while (!dim.stop) {
    DWORD t = GetTickCount() - begin;
    if (t >= DIM_DRAW) break;
    dim.left = (int)((DIM_DRAW - t + 999) / 1000);
    DWORD now = dim_shown();
    if (dim.frames && now != was) dim.flips++;                                     /* the frame before this one is on display */
    was = now;
    dim_pattern(t);
    DWORD swap = GetTickCount();
    if (!eglSwapBuffers(d, s)) { ihu_log(L"[dim] eglSwapBuffers: error %x", (int)eglGetError()); good = false; break; }
    swap = GetTickCount() - swap;
    if (swap > slowest) slowest = swap;
    if (++dim.frames == 1) ihu_log(L"[dim] first frame given, after %u ms", swap);
    Sleep(15);
  }
  int e = (int)glGetError();
  ihu_log(L"[dim] %d frames in %u ms, %d of them seen on display, slowest swap %u ms, OpenGL error %x", dim.frames, GetTickCount() - begin, dim.flips, slowest, e);
  dim.left = 0;
  return good;
}

static bool dim_test()
{
  dim_at(DIM_LIBRARY);
  HANDLE dll = LoadLibraryW(L"GraphicsLib.dll");
  if (!dll) { ihu_log(L"[dim] GraphicsLib.dll: error %u", GetLastError()); return false; }
  dim_info = (void (*)(int, unsigned, DimInfo *))GetProcAddressW(dll, L"NGFX_GetSurfaceInfo");
  dim_show = (void (*)(unsigned))GetProcAddressW(dll, L"NGFX_Show");
  if (!dim_info || !dim_show) { ihu_log(L"[dim] GraphicsLib.dll lacks a function"); return false; }

  dim_at(DIM_SURFACE);
  DimInfo i = {};
  dim_info(0, 1, &i);
  ihu_log(L"[dim] surface 1: %d x %d, buffers %x and %x", i.w, i.h, i.shown, i.back);
  /* anything else than what was read in the code of the 3.2: hands off */
  if (i.w != DIM_W || i.h != DIM_H || !i.shown || !i.back || i.shown == i.back || ((i.shown | i.back) & 15) || i.shown == 0xffffffff || i.back == 0xffffffff) {
    ihu_log(L"[dim] that is not the surface this test is for");
    return false;
  }
  dim_at(DIM_WATCH);
  dim.before = dim_watch(DIM_BEFORE);
  ihu_log(L"[dim] before: the picture changed %d times in %d ms", dim.before, (int)DIM_BEFORE);
  if (dim.stop) return true;

  dim_at(DIM_DISPLAY);
  EGLDisplay d = eglGetDisplay(EGL_DEFAULT_DISPLAY);
  if (!d || !eglInitialize(d, 0, 0)) { ihu_log(L"[dim] eglInitialize: error %x", (int)eglGetError()); return false; }
  dim_at(DIM_CONFIG);
  static const EGLint WANT[] = { EGL_BUFFER_SIZE, 32, EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8, EGL_SURFACE_TYPE, EGL_WINDOW_BIT,
                                 EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT, EGL_NONE };
  EGLConfig config = 0;
  EGLint n = 0;
  if (!eglChooseConfig(d, WANT, &config, 1, &n) || n < 1) { ihu_log(L"[dim] eglChooseConfig: %d, error %x", n, (int)eglGetError()); return false; }
  dim_at(DIM_CONTEXT);
  static const EGLint ES2[] = { EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE };
  EGLContext c = eglCreateContext(d, config, EGL_NO_CONTEXT, ES2);
  if (!c) { ihu_log(L"[dim] eglCreateContext: error %x", (int)eglGetError()); return false; }
  dim_at(DIM_WINDOW);
  bool good = false;
  dim_info(0, 1, &i);                                                              /* the two may have changed places meanwhile */
  static DimWindow window;                                                         /* EGL keeps the address */
  window.w = i.w; window.h = i.h; window.first = i.shown; window.second = i.back;
  EGLSurface s = i.w == DIM_W && i.h == DIM_H && i.shown && i.back ? eglCreateWindowSurface(d, config, (EGLNativeWindowType)&window, 0) : EGL_NO_SURFACE;
  if (!s) ihu_log(L"[dim] eglCreateWindowSurface: error %x", (int)eglGetError());
  else {
    dim_at(DIM_CURRENT);
    if (!eglMakeCurrent(d, s, s, c)) ihu_log(L"[dim] eglMakeCurrent: error %x", (int)eglGetError());
    else {
      eglSwapInterval(d, 1);
      glEnable(GL_SCISSOR_TEST);
      dim_at(DIM_SHOW);
      dim_show(1);                                                                 /* only noted; the next flip carries it out */
      dim_at(DIM_PATTERN);
      good = dim_draw(d, s);
      dim_at(DIM_WIPE);
      for (int k = 0; k < 3; k++) {                                                /* both buffers, and one more in case a frame was lost */
        glDisable(GL_SCISSOR_TEST);
        glClearColor(0, 0, 0, 0);
        glClear(GL_COLOR_BUFFER_BIT);
        if (!eglSwapBuffers(d, s)) { ihu_log(L"[dim] wiping: error %x", (int)eglGetError()); good = false; break; }
      }
      glFinish();
      eglMakeCurrent(d, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
    }
    eglDestroySurface(d, s);
  }
  eglDestroyContext(d, c);
  if (good) {
    dim_at(DIM_WATCH_AFTER);
    dim.after = dim_watch(DIM_AFTER);
    ihu_log(L"[dim] after: the picture changed %d times in %d ms", dim.after, (int)DIM_AFTER);
  }
  return good;
}

static DWORD dim_thread(void *)
{
  bool good = dim_test();
  dim.left = 0;
  dim.result = !good ? DIM_FAILED : dim.stop ? DIM_STOPPED : DIM_DONE;
  ihu_log(good ? dim.stop ? L"[dim] stopped" : L"[dim] done" : L"[dim] failed at step %d", dim.step);
  __atomic_store_n(&dim.busy, 0, __ATOMIC_RELEASE);
  return 0;
}

static void dim_start()
{
  if (dim.busy) return;
  dim.step = dim.stop = dim.frames = dim.flips = dim.before = dim.after = dim.left = 0;
  dim.result = DIM_RUNNING;
  dim.busy = 1;
  ihu_log(L"[dim] start");
  HANDLE t = CreateThread(0, 0, dim_thread, 0, 0, 0);
  if (!t) { ihu_log(L"[dim] no thread: error %u", GetLastError()); dim.result = DIM_FAILED; dim.busy = 0; return; }
  CloseHandle(t);
}

static void dim_stop() { if (dim.busy && !dim.stop) { ihu_log(L"[dim] asked to stop"); dim.stop = 1; } }

/* The unit closes the app: let the thread wipe its picture, but do not hang on a driver that does not answer. */
static void dim_end()
{
  dim_stop();
  for (int i = 0; i < 100 && dim.busy; i++) Sleep(10);
  if (dim.busy) ihu_log(L"[dim] still busy at step %d: not waiting any longer", dim.step);
}

/* Called every half a second. Tells once if the thread does not get on. */
static void dim_beat()
{
  static int step, frames, still;
  if (!dim.busy || dim.step == DIM_WATCH || dim.step == DIM_WATCH_AFTER || dim.step != step || dim.frames != frames) { step = dim.step; frames = dim.frames; still = 0; return; }
  if (++still == 6) ihu_log(L"[dim] no progress for three seconds, at step %d after %d frames", dim.step, dim.frames);
}
