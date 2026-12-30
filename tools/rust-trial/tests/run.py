#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""tools/trial.py runs this: the parts of the crate `sensus` in the simulator."""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(os.environ['KIT']) / 'sim'))
from ihu_app import App  # noqa: E402

app = App(sys.argv[1], sys.argv[2], sys.argv[3:])


def wants(log, bad, *parts):
    """all of them, in this order"""
    at = 0
    for t in parts:
        k = log.find(t, at)
        if k < 0: bad.append(f'no {t!r} after {log[max(at - 60, 0):at]!r}')
        else: at = k + len(t)
    return bad


def rust():
    log, bad, _ = app.unit('rust', '--state 0.3,3 --signal 1,named,Jo|é --signal 1.2,placed2,3,-4 --close-at 3')
    return wants(log, bad, '[trial] start', '[trial] ten beats', '[trial] shown true, 1 times', 'gets said Hello Jo', '[trial] two 3 -4', '[trial] end after shown 1') + wants(log, [], '[trial] disk Ok(5), beats go on: true')


def rust_early():
    """without the HMI the window is shown before the app has started: it hears of it right after"""
    log, bad, _ = app.unit('rust-early', '--without iviextension.dll --exit-after 1')
    return wants(log, bad, '[host] shown', '[trial] start', '[trial] shown true, 1 times')


def rust_kept():
    """what `later` holds is on the disk as soon as the app has left the screen, and when it is closed in good order"""
    bad = []
    for n, how in ((7, '--state 0.3,3 --signal 1,counted,{} --state 1.1,2 --exit-after 1.4'), (8, '--state 0.3,3 --signal 1,counted,{} --close-at 1.2')):
        bad += app.unit('rust-kept', how.format(n))[1]
        log, again, _ = app.unit('rust-kept', '--state 0.3,3 --exit-after 1')
        bad += again + [f'{n} is not given back'] * (f'main.qml gets back {n}' not in log)
    return bad


def rust_full():
    """a disk that takes nothing: a line in the log and no more"""
    log, bad, _ = app.unit('rust-full', '--fail disk --state 0.3,3 --signal 1,counted,7 --exit-after 2.5')
    return wants(log, bad, '[trial] not saved: error ')


def rust_panic():
    log, bad, _ = app.unit('rust-panic', '--state 0.3,3 --signal 1,named,fail --exit-after 3')
    bad = [b for b in bad if 'panicked at' not in b and b != 'exit code 3']
    if not re.search(r'\[trial\] panicked at src/lib\.rs:\d+', log): bad.append('the place of the panic is not in the log')
    if 'the-users-secret' in log: bad.append('its message is')
    return bad


app.report(app.together({'rust': rust, 'rust-early': rust_early, 'rust-kept': rust_kept, 'rust-full': rust_full, 'rust-panic': rust_panic}))
