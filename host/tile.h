/* SPDX-License-Identifier: MIT
 * tile.cpp is the view program of a tile app: the same for every app. What an app adds is in its own host/ and qml/:
 *
 *   qml/main.qml     the page
 *   host/page.def    the signals of the page that the program hears, and the function for each (tools/ihu-slots.py)
 *   host/ *.c *.cpp  those functions, and any of the moments below; all are called on Qt's thread
 *
 * An app that needs no program of its own has neither host/ nor page.def. */
#pragma once
#include <ihu/ihu.h>
#ifdef __cplusplus
extern "C" {
#endif
enum { SCREEN_W = 768, SCREEN_H = 1024 };
enum { TILE_COLLAPSED = 2, TILE_HALF = 3, TILE_FULL = 4 };
/* where the page draws; in a half tile below the banner, in which the unit takes the touches */
typedef struct { int x, y, w, h, banner, state; } TilePlace;

/* ---- moments: an app writes those it needs, in host/ or in Rust, and tile.cpp calls the ones it finds there (tools/ihu-slots.py) ---- */
void on_start(void);                 /* once: the page is loaded and has its place */
void on_beat(void);                  /* every 20 ms, on the screen or not */
void on_fast(void);                  /* every 5 ms, while tile_fast(1) */
void on_shown(int shown);            /* it comes to the screen (before the window is shown) or has left it */
void on_placed(const TilePlace *p);  /* another place or size */
void on_frame(void);                 /* Qt has put a frame on the screen */
void on_draw(void);                  /* Qt has drawn a frame and not yet shown it: OpenGL of the app's own goes over the page */
void on_event(int type);             /* every event of the window, by QEvent's number: 2 a mouse button, 194 a touch */
void on_end(void);                   /* the unit closes the app. It may also end it without a word: keep nothing for this */

/* ---- what the program may ask for; on Qt's thread unless it says otherwise ---- */
void tile_set(const char *name, int value);                            /* a property of the root of main.qml */
void tile_set_text(const char *name, const wchar_t *text, int length);
void tile_full_screen(void);
void tile_redraw(void);              /* a new frame, as soon as Qt likes */
void tile_fast(int on);
const TilePlace *tile_place(void);
int tile_shown(void);
const wchar_t *tile_base(void);      /* "\HDD3\Qt\0x000000B6\", from any thread: data\ in it is the app's own and stays over an update */
const wchar_t *tile_dir(void);       /* "\HDD3\Qt\0x000000B6\app\": the package */
const wchar_t *tile_version(void);
int host_thread(DWORD (*work)(void *), void *arg);                     /* a second thread, a little below Qt's; 0 if there is none */
void host_log(const wchar_t *line);  /* from any thread, as ihu_log */
void host_fail(void);                /* the logs to the sticks, and the end */
#ifdef __cplusplus
}
#endif
