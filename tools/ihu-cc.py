#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compiles for the unit, and makes the code safe against a fault in its kernel.

  ihu-cc.py COMPILER [flags] -c IN -o OUT.o        as the compiler alone, for C and C++
  ihu-cc.py --check PROGRAM.exe                    every address of our code that the finished program keeps must begin with the nops
  ihu-cc.py --rust LIBRARY.lib OUT.lib             a Rust static library built with --emit=asm,link and one codegen unit: made again from its assembly

The fault: when a call into the unit's system returns, kernel.dll sets only the low byte of the saved status (`msr SPSR_c`). The bits above it
that say "the next instructions are conditional" (Thumb's IT blocks) stay as the last interrupted Thumb code left them. The system's own code
is ARM and takes no notice; the first Thumb code after it takes them for its own and may skip up to four instructions (lab: seen in the
emulator as a crash of NES Player, once in some minutes; whether a car's processor does it is not known).

So wherever ARM code can hand over to ours, four `nop` come first and use the bits up: after every call (the callee may be the system, or end
in a jump to it), and at the start of every function (the system may call it). The SDK's import stubs have them too: Qt calls some as slots of
our classes. They are put in between the compiler and the assembler."""
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

CALL = re.compile(r'\tblx?(?:eq|ne|cs|cc|hs|lo|mi|pl|vs|vc|hi|ls|ge|lt|gt|le)?\s')
LABEL = re.compile(r'("[^"]+"|[^\s"@:]+):')
NOPS = ['\tnop'] * 4


def pad(lines):
    """the assembly with the nops in it"""
    out, starts, prologue = [], False, False
    counted = [x for n in NOPS for x in (n, '\t.seh_nop')]       # in a prologue: the unwind table names each instruction
    for i, ln in enumerate(lines):
        out.append(ln)
        if ln.startswith('\t.thumb_func'): starts = True
        elif starts and LABEL.match(ln):
            starts = False
            if not lines[i + 1].startswith('.seh_proc'): out += NOPS
        elif ln.startswith('.seh_proc'):
            out += counted
            prologue = True
        elif ln.startswith('\t.seh_endprologue'): prologue = False
        elif CALL.match(ln): out += counted if prologue else NOPS
    return wide(out)


def wide(lines):
    """Jump tables of bytes become tables of halves: the code between a jump and its targets has grown."""
    out, table = [], False
    for ln in lines:
        if m := re.match(r'\ttbb\t\[pc, (\w+)\]', ln): ln, table = f'\ttbh\t[pc, {m[1]}, lsl #1]', True
        elif table and ln.startswith('\t.byte\t('): ln = ln.replace('.byte', '.short', 1)
        elif re.match(r'\t[a-z]', ln): table = False
        out.append(ln)
    return out


def assemble(lines, out, flags):
    """As the assembler finds places out of reach of what they need, bring it nearer, until there is none."""
    fresh = 0
    for _ in range(40):
        with tempfile.NamedTemporaryFile('w', suffix='.s') as f:
            f.write('\n'.join(lines) + '\n'); f.flush()
            p = subprocess.run([*flags, '-Wno-unused-command-line-argument', '-c', f.name, '-o', out], capture_output=True, text=True)
        if not p.returncode: return
        far = sorted({int(n) for n in re.findall(r'\.s:(\d+):\d+: error: (?:out of range|.*misaligned or out of range|.*fixup)', p.stderr)})
        if not far: sys.exit(p.stderr[:3000])
        value = values(lines)                                    # before anything moves
        for n in reversed(far):
            fresh += 1
            first, new = nearer(lines, n - 1, value, f'.LFAR{fresh}')
            lines[first:n] = new
    sys.exit('ihu-cc: still out of reach after 40 rounds')


SIZE = {'.long': 4, '.word': 4, '.quad': 8}


def values(lines):
    """{label: its first one or two lines of data}"""
    v = {}
    for k, ln in enumerate(lines):
        if m := LABEL.match(ln):
            data = []
            for x in lines[k + 1:k + 3]:
                if not re.match(r'\t\.(long|word|quad)\t', x): break
                data.append(x)
                if '.quad' in x: break
            v[m[1]] = data
    return v


def nearer(lines, at, value, new):
    """-> the line from which on up to `at` the text is replaced, and the new text"""
    ln = lines[at]
    if m := re.match(r'\t(cbn?z)\t(\w+), (\S+)', ln):
        other = 'cbz' if m[1] == 'cbnz' else 'cbnz'
        return at, [f'\t{other}\t{m[2]}, {new}', f'\tb.w\t{m[3]}', f'{new}:']
    if m := re.match(r'\t(v?ldr\S*\t(\w+), )(\.L\w+)$', ln):
        size = 8 if ln.startswith('\tvldr') and m[2][0] == 'd' else 4
        const = value.get(m[3], [])
        if len(const) > 1 and size == 4: const = const[:1]
        # a copy of the constant goes right before, but not into a conditional block
        first = next((j for j in range(at - 1, max(at - 5, -1), -1) if (t := re.match(r'\ti(t[te]*)\b', lines[j])) and at - j <= len(t[1])), at)
        if sum(SIZE[c.split()[0]] for c in const) == size: return first, [f'\tb\t{new}b', '\t.p2align\t2', f'{new}:', *const, f'{new}b:', *lines[first:at], f'\t{m[1]}{new}']
    sys.exit(f'ihu-cc: out of reach, and no way known: {ln}')


def compile_c(args):
    out, src = args[args.index('-o') + 1], args[args.index('-c') + 1]
    if src.endswith(('.s', '.S')): sys.exit(subprocess.run(args).returncode)       # written by hand: it sees to itself
    flags = [a for a in args if a not in ('-c', '-o', out, src)]
    with tempfile.TemporaryDirectory() as d:
        s = Path(d) / 'a.s'
        if code := subprocess.run([*flags, '-S', src, '-o', str(s)]).returncode: sys.exit(code)
        assemble(pad(s.read_text().split('\n')), out, ['clang', *(a for a in flags if a.startswith(('--target', '-mcpu', '-mfpu', '-mthumb')))])


def names(file):
    return sorted(ln.split()[-1] for ln in subprocess.run(['llvm-nm', '--defined-only', '--extern-only', file], capture_output=True, text=True, check=True).stdout.splitlines() if ln[:1].isalnum() and len(ln.split()) == 3)


def rust(library, out):
    """each object of the library has its assembly beside it, by the name before the first dot"""
    have = subprocess.run(['llvm-ar', 't', library], capture_output=True, text=True, check=True).stdout.split()
    with tempfile.TemporaryDirectory() as d:
        made = []
        for o in have:
            found = list(Path(library).parent.rglob(o.split('.')[0] + '.s'))
            if len(found) != 1: sys.exit(f'ihu-cc: {len(found)} assembly files for {o} of {library}: cargo needs --emit=asm,link and codegen-units = 1')
            made.append(f'{d}/{o}')
            assemble(pad(found[0].read_text().split('\n')), made[-1], ['clang', '--target=thumbv7-pc-windows-msvc', '-mcpu=cortex-a9', '-mfpu=neon-fp16', '-mthumb'])
        Path(out).unlink(missing_ok=True)
        subprocess.run(['llvm-ar', 'rcs', out, *made], check=True)
    lost = re.findall(r'^\s*U ((?:_R|_ZN)\S+)', subprocess.run(['llvm-nm', '--undefined-only', out], capture_output=True, text=True, check=True).stdout, re.M)
    if lost: sys.exit(f'ihu-cc: {library} is not one program ({lost[0]} is in another part of it): Cargo.toml needs lto = true and crate-type = ["staticlib"] alone')
    if names(library) != names(out): sys.exit(f'ihu-cc: the assembly of {library} is not what is in it')


def check(exe):
    """The relocation table names each word that holds an address. An odd one in the code is a Thumb function that somebody may call."""
    d = Path(exe).read_bytes()
    u = lambda a, f='<I': struct.unpack_from(f, d, a)[0]
    pe = u(60); opt = pe + 24; base = u(opt + 28)
    secs = [struct.unpack_from('<8s6I', d, opt + u(pe + 20, '<H') + 40 * i) for i in range(u(pe + 6, '<H'))]
    at = lambda rva: next((rva - s[2] + s[4] for s in secs if s[2] <= rva < s[2] + max(s[1], s[3])), None)
    code = next(s for s in secs if s[0].startswith(b'.text'))
    kept, p, end = set(), at(u(opt + 136)), at(u(opt + 136)) + u(opt + 140)
    while p < end:
        page, size = u(p), u(p + 4)
        for k in range(p + 8, p + size, 2):
            if u(k, '<H') >> 12 == 3: kept.add(u(at(page + (u(k, '<H') & 0xFFF))) - base)
        p += size
    ours = sorted(a for a in kept if a & 1 and code[2] <= a < code[2] + code[1])
    bad = [a for a in ours if d[at(a - 1):at(a - 1) + 8] != b'\x00\xbf' * 4]
    if bad or not ours: sys.exit(f'ihu-cc: {len(bad)} of {len(ours)} functions that the unit may call do not begin with four nops: {", ".join(hex(base + a) for a in bad[:8])}')
    print(f'ihu-cc: OK, {len(ours)} functions that the unit may call')


if len(sys.argv) == 3 and sys.argv[1] == '--check': sys.exit(check(sys.argv[2]))
if len(sys.argv) < 4: sys.exit(__doc__)
if sys.argv[1] == '--rust': rust(*sys.argv[2:4])
else: compile_c(sys.argv[1:])
