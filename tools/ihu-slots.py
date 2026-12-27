#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Writes what Qt's moc would write for the object that gets the signals of an app's page, for host/tile.cpp.

  ihu-slots.py host/page.def build/slots.inc [the app's own sources...]

page.def names the signals of the root of main.qml and the C function in the app's host/ that each one calls:

  # signal             function
  lapped(int,int,int)  keep_lap           void keep_lap(int, int, int)
  asked(QString)       app_ask            void app_ask(const wchar_t *text, int length)
  reset()              keep_reset         void keep_reset(void)

Arguments are int or QString. A missing or empty file is an app whose page tells the program nothing of its own.
It also looks through the app's sources for the moments of host/tile.h (on_start, on_beat, ...) that the app has, so that
tile.cpp calls those and no others.
The unit has no moc and no Qt headers; the tables are those of Qt 5.1.0 (revision 7 of QMetaObject)."""
import re
import sys
from pathlib import Path

FIXED = ['onWill', 'onDid', 'onDraw', 'onFrame', 'onFull']   # tile.cpp's own, in this order
TYPES = {'int': 2, 'QString': 10}                            # QMetaType
VOID = 43
MOMENTS = {'start': 'void', 'beat': 'void', 'fast': 'void', 'shown': 'int', 'placed': 'const TilePlace *', 'frame': 'void', 'draw': 'void', 'event': 'int', 'end': 'void'}


def read(text):
    """[(signal, [types], function)]"""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.split('#')[0].strip()
        if not line: continue
        m = re.fullmatch(r'([a-z][A-Za-z0-9]*)\(([A-Za-z, ]*)\)\s+([A-Za-z_][A-Za-z0-9_]*)', line)
        if not m: sys.exit(f'page.def, line {n}: not "signal(types) function": {line}')
        types = [t.strip() for t in m[2].split(',') if t.strip()]
        for t in types:
            if t not in TYPES: sys.exit(f'page.def, line {n}: {t} is neither int nor QString')
        if 'on' + m[1][0].upper() + m[1][1:] in FIXED or m[1] == 'wantsFullScreen': sys.exit(f'page.def, line {n}: {m[1]} is the kit\'s own')
        if m[1] in [s for s, _, _ in out]: sys.exit(f'page.def, line {n}: {m[1]} is there twice')
        out.append((m[1], types, m[3]))
    return out


def tables(own, fixed=FIXED):
    """(the strings with a 0 between them, [(index, offset, length)], the numbers of tile_data)"""
    slots = [(s, []) for s in fixed] + [('on' + s[0].upper() + s[1:], t) for s, t, _ in own]
    names = ['TileShell', slots[0][0], ''] + [s for s, _ in slots[1:]]
    at, entries = 0, []
    for i, s in enumerate(names):
        entries.append((i, at, len(s)))
        at += len(s) + 1
    data = [7, 0, 0, 0, len(slots), 14, 0, 0, 0, 0, 0, 0, 0, 0]
    place = 14 + 5 * len(slots)
    for i, (_, types) in enumerate(slots):
        data += [1 if i == 0 else i + 2, len(types), place, 2, 0x0a]      # name, arguments, where they are, tag "", public slot
        place += 1 + 2 * len(types)
    for _, types in slots:
        data += [VOID] + [TYPES[t] for t in types] + [2] * len(types)     # what it returns, the types, and the names: all ""
    return '\\0'.join(names), entries, data + [0]


def moments(sources):
    """which of them the sources define: C, C++ or Rust"""
    found = set()
    for text in sources:
        found |= set(re.findall(r'\bvoid\s+on_([a-z]+)\s*\([^;{]*\)\s*\{', text)) | set(re.findall(r'\bfn\s+on_([a-z]+)\s*\(', text))
    for m in sorted(found - set(MOMENTS)): sys.exit(f'on_{m} is no moment of host/tile.h: {", ".join("on_" + k for k in MOMENTS)}')
    return found


def write(own, has=()):
    names, entries, data = tables(own)
    n = len(entries)
    c = ['/* written by ihu-slots.py from host/page.def: do not edit */',
         f'#define NAMES "{names}"',
         f'static const struct {{ QByteArrayData d[{n}]; char s[sizeof NAMES]; }} tile_strings = {{',
         '  { ' + ', '.join(f'{{ -1, {size}, 0, {n * 16 - i * 16 + at} }}' for i, at, size in entries) + ' }, NAMES };',
         'static const unsigned tile_data[] = { ' + ', '.join(map(str, data)) + ' };',
         f'enum {{ SLOTS = {len(FIXED) + len(own)}, OWN_FROM = {len(FIXED)} }};',
         'extern "C" {']
    c += [f'void {f}({", ".join("const wchar_t *, int" if t == "QString" else "int" for t in types) or "void"});' for _, types, f in own]
    c += ['}', 'static void own_slot(int id, void **a)', '{', '  (void)a;', '  switch (id) {']
    for i, (_, types, f) in enumerate(own):
        args, before = [], ''
        for k, t in enumerate(types, 1):
            if t == 'int': args.append(f'*(int *)a[{k}]')
            else:
                before += f'const wchar_t *s{k} = (const wchar_t *)static_cast<const QString *>(a[{k}])->utf16(); '
                args += [f's{k}', f'(int)ihu_wcslen(s{k})']
        c.append(f'    case {i}: {{ {before}{f}({", ".join(args)}); break; }}')
    c += ['  }', '}', 'static void own_links(QObject *root, TileShell *to)', '{', '  (void)root; (void)to;']
    for s, types, _ in own:
        sig = f'{s}({",".join(types)})'
        c.append(f'  link(root, "2{sig}", to, "1on{s[0].upper() + s[1:]}({",".join(types)})");')
    c += ['}', 'extern "C" {']
    c += [f'void on_{m}({a});' for m, a in MOMENTS.items() if m in has]
    c += ['}'] + [f'static void (*const m_{m})({a}) = {"on_" + m if m in has else 0};' for m, a in MOMENTS.items()]
    return '\n'.join(c + [''])


if __name__ == '__main__':
    if len(sys.argv) < 3: sys.exit(__doc__)
    src = Path(sys.argv[1])
    Path(sys.argv[2]).write_text(write(read(src.read_text() if src.exists() else ''), moments(Path(f).read_text() for f in sys.argv[3:])))
