"""Build a checked Z6 MAIN locally. No downloads or device access."""
import argparse
from binascii import crc_hqx
from hashlib import blake2s
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from core.cinema import apply_cinema

V5 = '4cd8bf043b6c72e1cce33a81189e604cd0545592c546089bf22c0ba2bdd77976'
OUTPUTS = {
    None: '0eae9f63d57a76d92853dd6f3d5c3362c5352c37bc936b9e19b5f44829b0844d',
    'ttartisan-85': '0f881ff96a503886814e2c75b08646b6d79ab0e1ce25fdf35a9a84cc77b21c9f',
}


def build(source, lens=None, llvm=None, frozen=False):
    if len(source) != 33502842 or lens not in OUTPUTS:
        raise ValueError('Unsupported MAIN or profile')
    if frozen or lens:
        if not llvm or not llvm.is_dir():
            raise ValueError('Provide --llvm-bin pointing to the LLVM bin directory')
        llvm = llvm.resolve()
    if frozen:
        from core.v5 import restore_v5
        old = os.environ.get('PATH', '')
        try:
            os.environ['PATH'] = str(llvm) + os.pathsep + old
            source = restore_v5(source)
        finally:
            os.environ['PATH'] = old
    if blake2s(source).hexdigest() != V5:
        raise ValueError('Expected the exact full V5 MAIN, not stock firmware or RC11')
    result = apply_cinema(source)
    if lens:
        from modules.touch_focus.compiler import compile_module
        from modules.touch_focus.install import install
        profile = Path(__file__).resolve().parent / 'lenses' / 'ttartisan_85.h'
        with TemporaryDirectory() as tmp:
            result = install(result, *compile_module(llvm, Path(tmp), profile))
    if crc_hqx(result, 0) or blake2s(result).hexdigest() != OUTPUTS[lens]:
        raise ValueError('Output differs from reference; check toolchain and source')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True, help='Full V5 MAIN unless --frozen')
    parser.add_argument('--output', type=Path, required=True, help='New file only')
    parser.add_argument('--frozen', action='store_true', help='Rebuild V5 from pre-V5 frozen MAIN')
    parser.add_argument('--lens', choices=['ttartisan-85'], help='Include optional touch focus')
    parser.add_argument('--llvm-bin', type=Path, help='Required for --frozen or --lens')
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError('Refusing to overwrite an existing file')
        data = build(args.input.read_bytes(), args.lens, args.llvm_bin, args.frozen)
        with args.output.open('xb') as file:
            file.write(data)
        if args.output.read_bytes() != data:
            raise ValueError('Output readback failed')
    except (AssertionError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc) or 'Baseline validation failed')
    print(f"Verified {args.lens or 'core'}: {args.output}")


if __name__ == '__main__':
    main()
