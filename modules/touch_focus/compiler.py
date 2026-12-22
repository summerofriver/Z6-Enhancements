"""Freestanding Cortex-A7 objects for the optional RC11 focus module."""
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
HOST = HERE.parents[1] / 'core' / 'z6'
CPU = ['--target=armv7a-none-eabi', '-mcpu=cortex-a7', '-mthumb', '-mfloat-abi=soft']
ENTRY = """ENTRY(first_photo) SECTIONS {
    . = 0x11fb0000; .text : { *(.text*) } payload = 0x11fb0400;
    /DISCARD/ : { *(.ARM.exidx*) }
}"""
SHUTTER = """ENTRY(half) SECTIONS {
    . = 0x11fb3800; .half : { *(.half) }
    . = 0x11fb3840; .release : { *(.release) } .text : { *(.text*) *(.rodata*) }
    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) }
}"""


def compile_module(llvm, out, profile):
    def run(tool, *args):
        exe = tool + ('.exe' if os.name == 'nt' else '')
        return subprocess.check_output([llvm / exe, *args], cwd=out, text=True)

    def binary(name):
        run('llvm-objcopy', '-O', 'binary', name+'.elf', name+'.raw')
        return (out / (name+'.raw')).read_bytes()

    def stub(name, script, opts, optimization):
        (out / (name+'.ld')).write_text(script, encoding='ascii')
        run('clang', *CPU, optimization, '-ffreestanding', '-Wall', '-Werror',
            '-include', profile, *opts, '-c', HERE / (name+'.c'), '-o', name+'.o')
        run('ld.lld', '-T', name+'.ld', name+'.o', '-o', name+'.elf')
        return binary(name)

    objects = []
    for path in (HERE/'v6_wheel.c', HOST/'v5_page.c', HOST/'v5_worker.c',
                 HERE/'ui_guest.c', HOST/'v5_transport.c', HERE/'v5_panel.c'):
        obj = path.stem+'.o'
        run('clang', *CPU, '-std=c99', '-ffreestanding', '-ffunction-sections',
            '-fpie', '-fvisibility=hidden', '-Oz', '-DRC4_MOTOR', '-DTOUCH_MF_STAGE_LEVEL=3',
            '-Wall', '-Wextra', '-Werror', '-I', HOST, '-include', profile,
            '-c', path, '-o', obj)
        objects.append(obj)
    exports = 'ui_status ui_touch ui_arm ui_enter ui_update ui_exit ui_dispatch ui_probe ui_motor_status v5_panel'.split()
    run('ld.lld', '--gc-sections', '-T', HERE/'ui_guest.ld',
        *[arg for name in exports for arg in ('-u', name)], *objects, '-o', 'display.elf')
    symbols = {s[2]: int(s[0], 16) for line in run('llvm-nm', 'display.elf').splitlines()
               if len(s := line.split()) == 3}
    if run('llvm-nm', '-u', 'display.elf').strip() or not {'ui_band11','ui_origin10','v5_wheel_step'} <= symbols.keys():
        raise ValueError('Incomplete touch focus module')
    display = binary('display')
    span = (symbols['end_guest'] + 63) & ~63
    entry_opts = [f'-D{name}_UI={symbols[sym]+1}' for name, sym in
                  [('ARM','ui_arm'), ('GPU','v5_panel'), ('ENTER','ui_enter'),
                   ('EXIT','ui_exit'), ('UPDATE','ui_update')]]
    entry_opts.extend([f'-DSPAN={span}', f'-DIMAGE_LEN={len(display)}'])
    entry = stub('sim_entry', ENTRY, entry_opts, '-Os')
    fields = 'ui_enter ui_exit ui_update slot route suspended stopped panel_failed show visible_band'
    shutter = stub('shutter', SHUTTER, [f'-D{k.upper()}={symbols[k]}' for k in fields.split()], '-Oz')
    return entry, display, shutter
