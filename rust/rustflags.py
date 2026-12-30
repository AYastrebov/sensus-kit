"""The flags of .cargo/config.toml, plus ones that keep this computer's folder names out of the program, and two that every build needs."""
import subprocess
import tomllib
from pathlib import Path

flags = tomllib.loads(Path('.cargo/config.toml').read_text())['build']['rustflags']
root = subprocess.run(['rustc', '--print', 'sysroot'], capture_output=True, text=True, check=True).stdout.strip()
for folder, name in ((Path.home() / '.cargo/registry/src', 'crates'), (root, 'rust'), (Path.cwd(), 'app'), (Path(__file__).resolve().parent, 'kit')):
    flags.append(f'--remap-path-prefix={folder}={name}')
flags.append('--emit=asm,link')               # tools/ihu-cc.py makes the library again from the assembly
flags.append('-Zdirect-access-external-data=yes')     # with +no-movt a static of another crate is otherwise read as if it were its own address, unless LTO made one program of them
print('\x1f'.join(flags), end='')
