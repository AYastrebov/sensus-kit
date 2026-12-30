#!/usr/bin/env -S uv run -q --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["unicorn>=2.1", "glfw>=2.7"]
# ///
# SPDX-License-Identifier: MIT
"""Does the simulator make each instruction of a second thread once, although it stops the thread every few milliseconds? Some seconds.

  tools/sim-test.py

A loop counts its rounds in a register, and in memory with every kind of store. At the end all must agree. In the same loop a lock is taken and freed,
which nobody else wants: it must never look taken. The last two lines say what unicorn does without run_a_while: once they say "nothing", that can go."""
import importlib.util
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'sim'))
spec = importlib.util.spec_from_file_location('tile_sim', ROOT / 'sim/ihu-tile-sim.py')
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)
S, A = T.S, T.S.A
CODE, DATA = 0x10000, 0x12000
KINDS = {'strex': 0x100, 'strexh': 0x110, 'strexd': 0x120, 'strexb': 0x130, 'str': 0x140, 'strd': 0x40, 'vstr': 0x160}      # places in DATA
one = lambda kind, size: f'''add r8, r0, #{KINDS[kind]}
1: ldrex{size} r2, [r8]
add r2, r2, #1
mov r1, #99
strex{size} r1, r2, [r8]
cmp r1, #0
bne 1b
'''
LOOP = f'''0: add r4, r4, #1
{one('strex', '')}{one('strexh', 'h')}{one('strexb', 'b')}add r8, r0, #{KINDS['strexd']}
1: ldrexd r2, r3, [r8]
adds r2, r2, #1
adc r3, r3, #0
strexd r1, r2, r3, [r8]
cmp r1, #0
bne 1b
ldr r5, [r0, #{KINDS['str']}]
add r5, r5, #1
str r5, [r0, #{KINDS['str']}]
ldrd r2, r3, [r0, #{KINDS['strd']}]
adds r2, r2, #1
adc r3, r3, #0
strd r2, r3, [r0, #{KINDS['strd']}]
vldr d0, [r0, #{KINDS['vstr']}]
vadd.i64 d0, d0, d1
vstr d0, [r0, #{KINDS['vstr']}]
push {{r4, r5, lr}}
pop {{r1, r2, lr}}
str r4, [r6], #4
str r4, [r6], #-4
mov r2, #1
1: ldrexb r3, [r0]
strexb r1, r2, [r0]
cmp r1, #0
bne 1b
dmb
cmp r3, #0
bne 9f
dmb
strb r3, [r0]
b 0b
9: b 9b
'''


def program(mode):
    with tempfile.TemporaryDirectory() as d:
        Path(d, 'a.s').write_text(f'.syntax unified\n.fpu neon\n.{mode}\n{LOOP}')
        subprocess.run(['clang', '--target=armv7a-none-eabi', '-c', f'{d}/a.s', '-o', f'{d}/a.o'], check=True)
        subprocess.run(['llvm-objcopy', '-O', 'binary', '-j', '.text', f'{d}/a.o', f'{d}/a.bin'], check=True)
        return Path(d, 'a.bin').read_bytes()


def run(code, thumb, go, stops=400):
    """-> rounds, what is wrong"""
    u = S.Uc(S.UC_ARCH_ARM, S.UC_MODE_ARM)
    u.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A9)
    u.mem_map(CODE, 0x4000)
    u.mem_write(CODE, code)
    u.reg_write(A.UC_ARM_REG_C1_C0_2, u.reg_read(A.UC_ARM_REG_C1_C0_2) | 0xF << 20)
    u.reg_write(A.UC_ARM_REG_FPEXC, 1 << 30)
    for r, v in ((A.UC_ARM_REG_R0, DATA), (A.UC_ARM_REG_R6, DATA + 0x200), (A.UC_ARM_REG_SP, CODE + 0x4000), (A.UC_ARM_REG_D1, 1)): u.reg_write(r, v)
    pc = CODE | thumb
    for _ in range(stops):
        go(u, pc, 0xFFFFFFFE, 60)
        pc = u.reg_read(A.UC_ARM_REG_PC) | u.reg_read(A.UC_ARM_REG_CPSR) >> 5 & 1
        if u.reg_read(A.UC_ARM_REG_R3) == 1 and pc & ~1 == CODE + len(code) - (2 if thumb else 4): return u.reg_read(A.UC_ARM_REG_R4), {'its own lock looks taken'}
    n, bad = u.reg_read(A.UC_ARM_REG_R4), set()
    for kind, at in KINDS.items():
        bits = {'strexh': 16, 'strexb': 8, 'strex': 32, 'str': 32}.get(kind, 64)
        if (n - struct.unpack('<Q', u.mem_read(DATA + at, 8))[0]) % (1 << bits) > 1: bad.add(f'{kind} counts another number')
    if u.reg_read(A.UC_ARM_REG_R6) - DATA - 0x200 not in (0, 4): bad.add('an address is moved twice')
    if CODE + 0x4000 - u.reg_read(A.UC_ARM_REG_SP) not in (0, 12): bad.add('the stack is moved twice')
    return n, bad


failed = False
bare = lambda u, pc, end, us: u.emu_start(pc, end, timeout=us)
for name, go in (('a thread that is stopped', T.run_a_while), ('without run_a_while', bare)):
    for mode in ('arm', 'thumb'):
        code, rounds, bad = program(mode), 0, set()
        for _ in range(25): n, b = run(code, mode == 'thumb', go); rounds += n; bad |= b
        if go is bare: print(f'      {name}, {mode}: {", ".join(sorted(bad)) or "nothing"}'); continue
        if rounds < 10000: bad.add(f'only {rounds} rounds')
        failed |= bool(bad)
        print('FAIL' if bad else 'PASS', f'{name}: each instruction once, {mode}', *sorted(bad), sep='  ')
sys.exit(failed)
