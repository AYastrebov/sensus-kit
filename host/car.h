/* SPDX-License-Identifier: MIT
 * What an app may use of the car, in host/car/. app.mk makes a library of it: only what an app calls becomes part of its program.
 * In Rust it is `sensus::sound` and `sensus::ask`. Learnt from the unit's own programs and from aaayd's Android Auto+. */
#pragma once
#include <ihu/ihu.h>
#include "tile.h"
#include "log.h"
#ifdef __cplusplus
extern "C" {
#endif

/* ---- ask.c: a call that ends the app must not end it at every start. data\\<name> is there while the first one is under way, with this version in it ---- */
int may_ask(const wchar_t *name);                         /* 0: the app ended in it the last time */
void asked_well(const wchar_t *name);                     /* it came back */

/* ---- sound.c: the car's music output, 16 bit stereo. One thread only, but for sound_whose. The manifest needs Category = 1 for an app that plays on while it is hidden ---- */
enum { SOUND_FRAMES = 2048, SOUND_BUFFERS = 16 };
int sound_open(int rate);                                 /* 1 good, 0 not possible, -1 the car has given it to another */
int sound_put(const short *stereo, int number);           /* SOUND_FRAMES of them; waits for room. 1 taken, 0 it cannot go on */
int sound_waiting(int *playing);                          /* buffers that are not played yet, and the number given to the one that plays */
void sound_close(void);
void sound_idle(void);                                    /* nothing is to play: the car gets its output back */
void sound_ask(void);                                     /* while it is another's, each second: the car may give it back without a word */
int sound_whose(void);                                    /* 1 ours, 0 another's, -1 nobody was asked */

/* ---- dim.c: four lines and a picture on the driver display, for the app that has the music output; the thread of the sound ---- */
int dim_say(const char *const *line, const char *picture);        /* UTF-8; picture: the path of a BMP of 100 x 100, or "". 1 taken, 0 refused, -1 not on this unit */
#ifdef __cplusplus
}
#endif
