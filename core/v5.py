#!/usr/bin/env python3
"""
Nikon Z6 C3.80 — Dual Native In-Camera Image Areas + Movie-Only N-Log + Quick Focus Shift Menu (v5):
  - Slot 2 (0x0402 = 2): Native Medium Format 4:3 (32x24)  -> 5376x4024 L / 4032x3016 M / 2688x2016 S
  - Slot 3 (0x0402 = 3): Native Cinema 2.39:1 (36x15)      -> 6048x2520 L / 4528x1888 M / 3024x1264 S
  - Existing native FX (3:2), DX (24x16), 1:1 (24x24), 16:9 (36x20) remain 100% intact.

v5 Addition (Quick-Access Focus Shift Shooting in Photo Shooting Menu Page 0x29):
  - Reorders Page 0x29 (33 items @0x113f05ec, 33 actions @0x1143c384): moves
    `Focus shift shooting` (item_id=0x1577, act=0x11438ca4) from index [31] (bottom of page 4)
    up to index [4] (Page 1, right below `Choose image area`, visible immediately without scrolling!).

v4 Fix (Photo / Video N-Log Separation — requested after v3 real-camera confirmation):
  - [MOVIE-ONLY N-LOG GATE] 0x1023AD10 (target of 0x1019B406 ISP tone-curve/LUT loader):
    Previously checked only `0x10164BFA(0x1389) == 1 && 0x10164BFA(0x116E) == 1`, applying the flat
    N-Log LUT even in Photo mode (making still photos & Photo LV look flat/grey).
    Now gates N-Log behind `0x10164BFA(0x138D) == 1` (physical Photo=0 / Movie=1 selector switch):
      * Photo mode (0x138D == 0): N-Log is ALWAYS OFF -> normal Picture Control for Photo LV & Stills!
      * Movie mode (0x138D == 1): N-Log activates normally when 0x1389 == 1 && 0x116E == 1!

v3 Fixes (real-camera verified working!):
  1. [PRIMARY STRETCH FIX #1] 0x1016FEB0 (master still-capture [state+0x484] -> [job+0x18e] writer):
     v2 left stock TBB mapping area 3 -> 0 (3:2) and area 2 -> 2 (repurposed 2.39:1!), causing Stage-2 ISP
     to vertically stretch 6048x2520 stills into 1620x1080 Preview 2 & 640x424 Preview 1 (and breaking 4:3!).
     Hook @0x1016FEB0 maps: 0,1->0 (3:2), 2->3 (4:3), 3->2 (2.39:1), 4..7->1 (16:9), 8->4 (1:1).
  2. [PRIMARY STRETCH FIX #2] 0x1006E406 (still-capture [r4,#3] aspect enum writer, caller 0x10140D00):
     Hook @0x1006E406 with identical mapping (0,1->0, 2->3, 3->2, 4..7->1, 8->4, >=9->5).
  3. [PLAYBACK PREVIEW BY AREA] 0x10311E96 (callers 0x10312278 / 0x10317BE2 / 0x10317C1A):
     v2 still returned (1620x1080)/(640x424) for area 3 and (1350x1080)/(600x480) for area 2!
     Hook @0x10311E96 maps area -> aspect and reads directly from 0x1152A044/0x1152A058!
  4. [PLAYBACK PREVIEW BY ASPECT] 0x10311F44 (callers 0x103121FA / 0x10317B38 / 0x10317B78):
     v2 still returned (1350x1080)/(600x480) for aspect 2!
     Hook @0x10311F44 reads directly from 0x1152A044/0x1152A058 (single source of truth!).
  5. [PLAYBACK CLASSIFIER uxtb OVERFLOW] 0x10311FB2 (callers 0x103121D0 / 0x10314A86 / 0x10317B0A):
     (6048 << 7) / 2520 = 307 (0x133) -> stock `uxtb` truncated to 0x33 (51) -> returned 4 (1:1)!
     Hook @0x10311FB2 checks r0 > 0xF3 -> returns 2 (2.39:1) before `uxtb`, preserving stock thresholds.
  6. [PLAYBACK PREV1/THUMB CLASSIFIER] 0x10311E68 (inside 0x10311E12):
     2-byte patch `bhi 0x10311E8A -> bhi 0x10311E52` so r0 > 0xF3 returns aspect 2 (640x268 & 160x68).
  7. [PREVIEW 2 Q1 DMA BUFFER] 0x11528840[2] (read @0x10125C98):
     Expand (1312256, 656384, 328192) -> (1382400, 691200, 345600) using exact Nikon formula for 1920x800.
  8. [READOUT CLASS TWIN] 0x1006E3E7 (tbb[3] of 0x1006E3D8, caller 0x10140CF8): 0x05 -> 0x04 (area 3 -> 0 FX).
  9. [LENS DISTORTION/VIGNETTE TABLES] 0x114C78B8..0x114C78EE (read @0x100F11CE/100F1AA4):
     Update diagonal R & vertical H/R for slot 2 (4:3: 3786, 2454) & slot 3 (2.39:1: 3694, 1575).

v2 Fixes (kept 100% intact):
  1. [FATAL Err FIX] 0x10072B61 (tbb[3] of 0x10072B50): 0x05 -> 0x04 (area 3 -> FX IMX410 readout).
  2. [OOB FIX] stub_cls (0x101BAC44): return 2 when (w*36)/h > 72 (in-bounds 0x1152A058[2] = 1920x800).
  3. [DMA BUFFER FIX] 0x115287E0[2]: expand Preview 2 Q0 DMA buffers to (998912, 499712, 250368).
  4. [AF/TRACKING ROI FIX] 0x11F873E0[2] & [5] + 0x100C7256: movs r5, #3.
  5. [AE METERING FIX] 0x100E5392 & 0x100E539A: NOP DX-crop jumps for sm=0x05/0x17.
  6. [PDAF GRID FIX] 0x101A7B3B & 0x101DD14D: route area 3 -> index 5.
  7. [IMPU/ISP CLASS FIX] 0x100B2CC9: 0x08 -> 0x19 (area 3 -> FX class 0).

Builds a verified EG162080.BIN from frozen MAIN without touching frozen MAIN.
"""

import hashlib
import re
import subprocess as sp
import tempfile
from pathlib import Path
from struct import pack, unpack_from

EXPECTED_FROZEN_SHA256 = '01b25be8b29bee30ca27597d1ca32921beb846ca7276666ba11ae0e6ad8799c3'
BASE = 0x10020000
CAVE_VA = 0x11FA0000  # 509 KB zero padding 0x11F971E5..0x12013678, XN=0 executable
CAVE_END = 0x11FB0000  # 64 KB reserved budget inside 509 KB free cave


def ceil_align(val: int, align: int) -> int:
    return (val + align - 1) & ~(align - 1)


def assemble_thumb(asm_src: str) -> bytes:
    with tempfile.TemporaryDirectory() as td:
        s_path = Path(td) / 'code.s'
        o_path = Path(td) / 'code.o'
        s_path.write_text(asm_src, encoding='utf8')
        sp.run([
            'clang', '-target', 'armv7-apple-ios', '-mcpu=cortex-a7',
            '-mthumb', '-c', str(s_path), '-o', str(o_path)
        ], check=True)
        out = sp.check_output(['llvm-objdump', '--macho', '--private-headers', str(o_path)], text=True)
        m = re.search(
            r'sectname __text\s+segname __TEXT.*?size\s+0x([0-9a-f]+).*?offset\s+(\d+)',
            out, re.S
        )
        assert m, "Could not locate __TEXT,__text"
        size = int(m.group(1), 16)
        offset = int(m.group(2))
        return o_path.read_bytes()[offset : offset + size]


def disassemble_region(buf: bytes, start_va: int, length: int) -> str:
    with tempfile.TemporaryDirectory() as td:
        seg = Path(td) / 'seg'
        segs = Path(td) / 'seg.s'
        sego = Path(td) / 'seg.o'
        seg.write_bytes(buf[start_va - BASE : start_va - BASE + length])
        segs.write_text(f'.text\n.incbin "{seg.as_posix()}"\n')
        sp.run(['clang', '-target', 'armv7-apple-ios', '-c', str(segs), '-o', str(sego)],
               check=True)
        out = sp.check_output([
            'llvm-objdump', '-d', '--mcpu=cortex-a7', '--triple=thumbv7-apple-ios', str(sego)
        ], text=True)
        lines = []
        for line in out.splitlines():
            m = re.match(r'\s*([\da-f]+):\s+((?:[\da-f]{4}\s+){1,2})\s*(.*)', line)
            if not m:
                continue
            pc = start_va + int(m.group(1), 16)
            hx = m.group(2).strip()
            ins = m.group(3).split('@')[0].strip()
            p = re.search(r'\[pc, #(0x[0-9a-f]+|\d+)\]', ins)
            comment = ''
            if p:
                at = ((pc + 4) & ~3) + int(p.group(1), 0)
                if BASE <= at < BASE + len(buf) - 4:
                    comment = f' ; [{at:08x}]={unpack_from("<I", buf, at - BASE)[0]:08x}'
            ins = re.sub(r'0x([0-9a-f]+) <_?[^>]*>', lambda x: f'{(start_va + int(x.group(1), 16)) & 0xffffffff:08x}', ins)
            lines.append(f'{pc:08x}  {hx:<10s}  {ins}{comment}')
        assert lines, 'Empty disassembly'
        return '\n'.join(lines)


def make_abs_jump_ip(target_va: int) -> bytes:
    """10-byte Thumb-2 absolute jump via ip (r12) to Thumb target_va."""
    t = target_va | 1
    code = assemble_thumb(f"""
        .syntax unified
        .thumb
        movw ip, #0x{t & 0xffff:04x}
        movt ip, #0x{(t >> 16) & 0xffff:04x}
        bx   ip
    """)
    assert len(code) == 10
    return code


def encode_thumb_bl(from_va: int, to_va: int) -> bytes:
    diff = to_va - (from_va + 4)
    assert -(1 << 24) <= diff < (1 << 24) and (diff & 1) == 0
    S = (diff >> 24) & 1
    I1 = (diff >> 23) & 1
    I2 = (diff >> 22) & 1
    imm10 = (diff >> 12) & 0x3FF
    imm11 = (diff >> 1) & 0x7FF
    J1 = (1 - I1) ^ S
    J2 = (1 - I2) ^ S
    hw1 = 0xF000 | (S << 10) | imm10
    hw2 = 0xD000 | (J1 << 13) | (1 << 12) | (J2 << 11) | imm11
    return pack('<HH', hw1, hw2)


def crc16_xmodem(data):
    from binascii import crc_hqx
    return crc_hqx(data, 0)


def compute_buffers(out_lms, raw_lms, lv_raw_w, lv_raw_h):
    """Compute exact 512-byte-aligned Nikon DMA buffer sizes."""
    raw18 = []
    for w, h in raw_lms:
        px = w * h
        b_full = ceil_align(int(px * 1.505), 512)
        b_comp = ceil_align(int(px * 1.055), 512)
        raw18.extend([b_full, b_full, b_comp])
    for w, h in raw_lms:
        px = w * h
        b_full = ceil_align(int(px * 1.755), 512)
        b_comp = ceil_align(int(px * 1.305), 512)
        raw18.extend([b_full, b_full, b_comp])

    jpg18 = []
    for factors in ((0.65, 0.325, 0.1625), (0.90, 0.45, 0.225)):
        for w, h in out_lms:
            px = w * h
            for f in factors:
                jpg18.append(ceil_align(int(px * f) + 512, 512))

    yuv3 = [ceil_align(w * h * 3, 512) for (w, h) in out_lms]
    lv_raw_buf = ceil_align((ceil_align(lv_raw_w, 16) * lv_raw_h * 3) // 4, 512)
    return raw18, jpg18, yuv3, lv_raw_buf


def put_u16_pair(buf: bytearray, va: int, a: int, b: int):
    buf[va - BASE : va - BASE + 4] = pack('<2H', a, b)


def put_u32(buf: bytearray, va: int, val: int):
    buf[va - BASE : va - BASE + 4] = pack('<I', val)


def set_u16_at(buf_arr: bytearray, off: int, val: int):
    buf_arr[off : off + 2] = pack('<H', val)


def verify_formulas_against_stock(orig: bytes):
    for area in (0, 1, 4, 8):
        p_out = unpack_from('<I', orig, 0x11f677a8 - BASE + area * 4)[0]
        yuvs = unpack_from('<3I', orig, 0x11528738 - BASE + area * 12)
        for i in range(3):
            w, h = unpack_from('<2H', orig, p_out - BASE + i * 4)
            assert yuvs[i] == ceil_align(w * h * 3, 512)
    assert unpack_from('<I', orig, 0x1152881C - BASE + 4 * 4)[0] == ceil_align((ceil_align(1516, 16) * 862 * 3) // 4, 512)
    # Verify Preview 2 Q1 DMA formula @0x11528840 against all 5 stock aspect slots
    for asp in range(5):
        w, h = unpack_from('<2H', orig, 0x1152A058 - BASE + asp * 4)
        got = unpack_from('<3I', orig, 0x11528840 - BASE + asp * 12)
        exp = tuple(ceil_align(int(w * h * f), 512) for f in (0.90, 0.45, 0.225))
        assert got == exp, f"Prev2 Q1 formula mismatch at asp={asp}: {got} != {exp}"
    print("[OK] Verified Nikon DMA/stride/LV/Prev2-Q1 buffer formulas against stock FX/DX/16:9/1:1")


def check_hook_mid_collisions(orig: bytes, hooks: list):
    """Scan +/-4KB around every hook site for any branch landing INSIDE (va+2 .. va+size-1)."""
    text_end = 0x700000
    collisions = []
    for name, va, sz in hooks:
        lo = max(0, (va - BASE) - 4096)
        hi = min(text_end - 4, (va - BASE) + 4096)
        dis_out = disassemble_region(orig, BASE + lo, hi - lo)
        for line in dis_out.splitlines():
            parts = line.split()
            if len(parts) < 3:
                continue
            pc = int(parts[0], 16)
            if va <= pc < va + sz:
                continue  # instructions inside the overwritten hook range itself
            m = re.search(r'\b(b|b\.\w+|beq|bne|bcs|bhs|bcc|blo|bmi|bpl|bvs|bvc|bhi|bls|bge|blt|bgt|ble|cbz|cbnz|bl|blx)\b.*\b(10[0-9a-f]{6})\b', line)
            if m:
                tgt = int(m.group(2), 16)
                if va < tgt < va + sz:
                    collisions.append((name, pc, tgt, line.strip()))
    assert not collisions, f"MID-HOOK BRANCH COLLISIONS DETECTED: {collisions}"
    print(f"[OK] Automated mid-hook branch collision audit PASSED across all {len(hooks)} hooks (0 collisions)")


class CaveAllocator:
    def __init__(self, orig: bytes, patched: bytearray, start_va: int, end_va: int):
        assert all(b == 0 for b in orig[start_va - BASE : end_va - BASE]), "Cave region not zero!"
        self.patched = patched
        self.cur = start_va
        self.start_va = start_va
        self.end_va = end_va
        self.allocs = []

    def alloc_bytes(self, name: str, data: bytes, align: int = 4) -> int:
        self.cur = ceil_align(self.cur, align)
        va = self.cur
        end = va + len(data)
        assert end <= self.end_va, f"Cave overflow allocating {name}: 0x{end:08x} > 0x{self.end_va:08x}"
        self.patched[va - BASE : end - BASE] = data
        self.cur = end
        self.allocs.append((name, va, len(data)))
        return va

    def alloc_code(self, name: str, asm_src: str) -> int:
        code = assemble_thumb(asm_src)
        return self.alloc_bytes(name, code, align=4)


def restore_v5(orig):
    if not __debug__:
        raise ValueError('V5 build requires Python assertions')
    assert hashlib.sha256(orig).hexdigest() == EXPECTED_FROZEN_SHA256, "Frozen MAIN SHA mismatch!"
    assert crc16_xmodem(orig) == 0, "Frozen MAIN CRC16/XMODEM != 0"
    verify_formulas_against_stock(orig)

    patched = bytearray(orig)
    cave = CaveAllocator(orig, patched, CAVE_VA, CAVE_END)
    hook_registry = []

    def install_hook(name: str, va: int, code: bytes):
        patched[va - BASE : va - BASE + len(code)] = code
        hook_registry.append((name, va, len(code)))

    # =========================================================================
    # A. Setting 0x0402 allowlist & property enum:
    #    - Unblock value 2 (4:3) at 0x1014D96E & 0x1014D994
    #    - Expand property 0x0402 enum table @0x114CEA14: [0,1,2,4,8] (5) -> [0,1,2,3,4,8] (6)
    # =========================================================================
    for va, expected_hex in [(0x1014D96E, '24d0'), (0x1014D994, '11d0')]:
        assert orig[va - BASE : va - BASE + 2].hex() == expected_hex
        patched[va - BASE : va - BASE + 2] = bytes.fromhex('00bf')  # nop

    assert unpack_from('<2I', orig, 0x114CEA14 - BASE) == (5, 0x114CEA00)
    assert unpack_from('<5I', orig, 0x114CEA00 - BASE) == (0, 1, 2, 4, 8)
    va_0402_vals = cave.alloc_bytes('0402_vals', pack('<6I', 0, 1, 2, 3, 4, 8))
    put_u32(patched, 0x114CEA14, 6)
    put_u32(patched, 0x114CEA18, va_0402_vals)

    # =========================================================================
    # B. Menu (2, 0x33) "Choose image area" -> 6 native items:
    #      [0] FX (36x24)       item=0x1541  icon=0x026F  str=0x0629  val=0
    #      [1] DX (24x16)       item=0x12F9  icon=0x026E  str=0x0362  val=1
    #      [2] 4:3 (32x24)      item=0x153F  icon=0x026D  str=0x035F  val=2
    #      [3] 2.39:1 (36x15)   item=0x15BE  icon=0x13E9  str=0x062B  val=3 (NEW!)
    #      [4] 1:1 (24x24)      item=0x1540  icon=0x1013  str=0x062A  val=8
    #      [5] 16:9 (36x20)     item=0x15BC  icon=0x13E9  str=0x0690  val=4
    # =========================================================================
    ITEM_ID_239 = 0x15BE
    STR_ID_239  = 0x062B  # Unused Z7-only 45MP string slot, 0 UI/code refs in Z6

    # B1. Cave UTF-16-LE string "2.39:1 (36x15)" (14 chars = 28 bytes) + string getter hook @0x104C0132
    str_239_bytes = '2.39:1 (36\u00d715)'.encode('utf-16-le')
    assert len(str_239_bytes) == 28
    va_str_239 = cave.alloc_bytes('str_239_utf16', str_239_bytes)

    assert orig[0x104C0132 - BASE : 0x104C013C - BASE] == bytes.fromhex('89581a183260081a2860')
    va_stub_str = cave.alloc_code('stub_str', f"""
        .syntax unified
        .thumb
        ldr  r1, [r1, r2]
        adds r2, r3, r0
        subs r0, r1, r0
        ldr  r1, [sp, #4]
        movw r3, #0x{STR_ID_239:04x}
        cmp  r1, r3
        bne  1f
        movw r2, #0x{va_str_239 & 0xffff:04x}
        movt r2, #0x{(va_str_239 >> 16) & 0xffff:04x}
        movs r0, #{len(str_239_bytes)}
    1:
        str  r2, [r6]
        str  r0, [r5]
        movw ip, #0x013d
        movt ip, #0x104c
        bx   ip
    """)
    install_hook('stub_str', 0x104C0132, make_abs_jump_ip(va_stub_str))

    # B2. Click handler set_0402_3 + cloned 320B action struct + 6-item & 6-action tables
    va_set_0402_3 = cave.alloc_code('set_0402_3', """
        .syntax unified
        .thumb
        movs r1, #3
        movw r0, #0x402
        movw ip, #0x9241       @ 0x10409240 | 1
        movt ip, #0x1040
        bx   ip
    """)
    act_239 = bytearray(orig[0x11407624 - BASE : 0x11407624 - BASE + 0x140])  # clone FX act[0]
    for off in (0x064, 0x074, 0x0C4):
        assert unpack_from('<I', act_239, off)[0] == 0x104A0101
        act_239[off : off + 4] = pack('<I', va_set_0402_3 | 1)
    va_act_239 = cave.alloc_bytes('act_239', bytes(act_239))

    orig_items = [orig[0x113F0B80 - BASE + i * 28 : 0x113F0B80 - BASE + (i + 1) * 28] for i in range(5)]
    item_239 = pack('<7I', STR_ID_239, 0xFFFF, 0xFFFF, 1, 0x1001, 0x13E9, ITEM_ID_239)
    items_6 = b''.join([orig_items[0], orig_items[1], orig_items[2], item_239, orig_items[3], orig_items[4]])
    va_items_6 = cave.alloc_bytes('menu_items_6', items_6)

    orig_acts = list(unpack_from('<5I', orig, 0x1143C450 - BASE))
    acts_6 = pack('<6I', orig_acts[0], orig_acts[1], orig_acts[2], va_act_239, orig_acts[3], orig_acts[4])
    va_acts_6 = cave.alloc_bytes('menu_acts_6', acts_6)

    assert unpack_from('<I', orig, 0x11F0AF40 - BASE)[0] == 0x1144582C
    assert unpack_from('<3I', orig, 0x11F0AF48 - BASE) == (0x113F0B80, 0x1143C450, 0x00050005)
    put_u32(patched, 0x11F0AF40, 0x1144583C)
    put_u32(patched, 0x11F0AF48, va_items_6)
    put_u32(patched, 0x11F0AF4C, va_acts_6)
    put_u32(patched, 0x11F0AF50, 0x00060006)

    # B3. Menu open callback @0x1049951C + layout pointer [0x10499748] -> 6-item 0x11445B1C
    assert orig[0x1049951C - BASE : 0x1049951E - BASE] == bytes.fromhex('0421')
    patched[0x1049951C - BASE : 0x1049951E - BASE] = bytes.fromhex('0621')  # movs r1, #6
    assert unpack_from('<I', orig, 0x10499748 - BASE)[0] == 0x11445AFC
    put_u32(patched, 0x10499748, 0x11445B1C)

    va_stub_menu_sel = cave.alloc_code('stub_menu_sel', f"""
        .syntax unified
        .thumb
        cmp  r0, #2
        bne  1f
        movw r4, #0x153f
        b    done_m
    1:
        cmp  r0, #3
        bne  done_m
        movw r4, #0x{ITEM_ID_239:04x}
    done_m:
        movw ip, #0x9539       @ 0x10499538 | 1
        movt ip, #0x1049
        bx   ip
    """)
    menu_patch = (
        assemble_thumb(".syntax unified\n.thumb\nmovw r0, #0x402\n")
        + encode_thumb_bl(0x10499528, 0x10409234)
        + make_abs_jump_ip(va_stub_menu_sel)
        + bytes.fromhex('00bf')
    )
    assert len(menu_patch) == 20
    install_hook('stub_menu_sel', 0x10499524, menu_patch)

    # B4. Top-level menu status icon hook @0x10497B7C (supports 2 -> 0x026D, 3 -> 0x13E9)
    assert orig[0x10497B7C - BASE : 0x10497B86 - BASE] == bytes.fromhex('042807d0082807d102e0')
    va_stub_icon = cave.alloc_code('stub_icon', """
        .syntax unified
        .thumb
        cmp  r0, #2
        bne  1f
        movw r5, #0x026d
        b    done_ic
    1:
        cmp  r0, #3
        bne  2f
        movw r5, #0x13e9
        b    done_ic
    2:
        cmp  r0, #4
        bne  3f
        movw r5, #0x13e9
        b    done_ic
    3:
        cmp  r0, #8
        bne  done_ic
        mov  r5, r9
    done_ic:
        movw ip, #0x7b95       @ 0x10497B94 | 1
        movt ip, #0x1049
        bx   ip
    """)
    install_hook('stub_icon', 0x10497B7C, make_abs_jump_ip(va_stub_icon))

    # B5. Update "5:4 (30x24)" -> "4:3 (32x24)" in-place across all 36 language packs
    pat_54 = '5:4'.encode('utf-16-le')
    pos = 0
    str_count = 0
    while True:
        idx = orig.find(pat_54, pos)
        if idx == -1:
            break
        window = orig[idx : idx + 36].decode('utf-16-le', errors='replace')
        assert '30' in window and '24' in window
        patched[idx : idx + 6] = '4:3'.encode('utf-16-le')
        sub_off = orig.find('30'.encode('utf-16-le'), idx, idx + 36)
        assert sub_off != -1
        patched[sub_off : sub_off + 4] = '32'.encode('utf-16-le')
        str_count += 1
        pos = idx + 6
    assert str_count == 36
    print(f"[OK] Menu upgraded to 6 items ('4:3 (32x24)' + '2.39:1 (36x15)'); updated {str_count} language strings")

    # B6. [v5] Move 'Focus shift shooting' (0x1577) in PHOTO SHOOTING MENU (Page 0x29)
    #     from index [31] (bottom of page 4) to index [4] (Page 1, right below 'Choose image area')!
    p29_items = [orig[0x113F05EC - BASE + i * 28 : 0x113F05EC - BASE + (i + 1) * 28] for i in range(33)]
    p29_acts  = list(unpack_from('<33I', orig, 0x1143C384 - BASE))
    assert unpack_from('<I', p29_items[3], 24)[0] == 0x12F8   # Choose image area
    assert unpack_from('<I', p29_items[31], 24)[0] == 0x1577  # Focus shift shooting
    assert p29_acts[31] == 0x11438CA4
    fs_item = p29_items.pop(31)
    fs_act  = p29_acts.pop(31)
    p29_items.insert(4, fs_item)
    p29_acts.insert(4, fs_act)
    assert len(p29_items) == 33 and len(p29_acts) == 33
    assert unpack_from('<I', p29_items[4], 24)[0] == 0x1577 and p29_acts[4] == 0x11438CA4
    patched[0x113F05EC - BASE : 0x113F05EC - BASE + 33 * 28] = b''.join(p29_items)
    patched[0x1143C384 - BASE : 0x1143C384 - BASE + 33 * 4]  = pack('<33I', *p29_acts)
    print("[OK] Moved 'Focus shift shooting' (0x1577) in Photo Shooting Menu from [31] -> [4] (Page 1, right below 'Choose image area')")

    # =========================================================================
    # C. LV Crop Origin / Binned Size / Aspect Adjuster / Aspect Classifier / AF Mapping
    # =========================================================================
    # C1. Full-res crop origin hook @0x101B3438 (area 2 -> (344, 8); area 3 -> (8, 760))
    assert orig[0x101B3438 - BASE : 0x101B3442 - BASE] == bytes.fromhex('437840f22840092b09d2')
    va_stub_off = cave.alloc_code('stub_off', """
        .syntax unified
        .thumb
        ldrb r3, [r0, #1]
        cmp  r3, #2
        bne  chk_a3_off
        movw r0, #344          @ 336 + 8
        strh r0, [r1]
        strh r2, [r1, #2]      @ r2 == 8
        b    ret_3358
    chk_a3_off:
        cmp  r3, #3
        bne  orig_off
        strh r2, [r1]          @ r2 == 8 (0 + 8)
        movw r0, #760          @ 752 + 8
        strh r0, [r1, #2]
    ret_3358:
        movw ip, #0x3359       @ 0x101B3358 | 1
        movt ip, #0x101b
        bx   ip
    orig_off:
        movw r0, #0x428
        cmp  r3, #9
        bhs  fb_56
        movw ip, #0x3443       @ 0x101B3442 | 1 (tbb [pc, r3])
        movt ip, #0x101b
        bx   ip
    fb_56:
        movw ip, #0x3457       @ 0x101B3456 | 1
        movt ip, #0x101b
        bx   ip
    """)
    install_hook('stub_off', 0x101B3438, make_abs_jump_ip(va_stub_off))

    # C2. Binned 1/4 crop origin: area 2 -> (89, 3); area 3 -> (3, 189)
    assert orig[0x101B349A - BASE : 0x101B34A0 - BASE] == bytes.fromhex('00200880e0e7')
    patched[0x101B349A - BASE : 0x101B34A0 - BASE] = bytes.fromhex('5920088008e0')

    assert orig[0x101B347E - BASE : 0x101B3488 - BASE] == bytes.fromhex('427840f20910092a16d2')
    va_stub_binoff = cave.alloc_code('stub_binoff', """
        .syntax unified
        .thumb
        ldrb r2, [r0, #1]
        cmp  r2, #3
        bne  orig_binoff
        strh r4, [r1]          @ r4 == 3
        movs r0, #189          @ 0xBD (188 + 1)
        strh r0, [r1, #2]
        movw ip, #0x3359       @ 0x101B3358 | 1
        movt ip, #0x101b
        bx   ip
    orig_binoff:
        movw r0, #0x109
        cmp  r2, #9
        bhs  fb_b6
        movw ip, #0x3489       @ 0x101B3488 | 1 (tbb [pc, r2])
        movt ip, #0x101b
        bx   ip
    fb_b6:
        movw ip, #0x34b7       @ 0x101B34B6 | 1
        movt ip, #0x101b
        bx   ip
    """)
    install_hook('stub_binoff', 0x101B347E, make_abs_jump_ip(va_stub_binoff))

    # C3. Binned 1/4 active LV size hook @0x101B356E (area 2 -> (1336, 1000); area 3 -> (1508, 628))
    assert orig[0x101B356E - BASE : 0x101B3578 - BASE] == bytes.fromhex('417840f2e83009290fd2')
    va_stub_binsz = cave.alloc_code('stub_binsz', """
        .syntax unified
        .thumb
        ldrb r1, [r0, #1]
        movw r0, #1000
        cmp  r1, #2
        bne  chk_a3_sz
        movw r1, #1336
        strh r1, [r4]
        strh r0, [r4, #2]
        b    ret_3552
    chk_a3_sz:
        cmp  r1, #3
        bne  orig_binsz
        movw r1, #1508
        movw r0, #628
        strh r1, [r4]
        strh r0, [r4, #2]
    ret_3552:
        movw ip, #0x3553       @ 0x101B3552 | 1
        movt ip, #0x101b
        bx   ip
    orig_binsz:
        cmp  r1, #9
        bhs  fb_98
        movw ip, #0x3579       @ 0x101B3578 | 1 (tbb [pc, r1])
        movt ip, #0x101b
        bx   ip
    fb_98:
        movw ip, #0x3599       @ 0x101B3598 | 1
        movt ip, #0x101b
        bx   ip
    """)
    install_hook('stub_binsz', 0x101B356E, make_abs_jump_ip(va_stub_binsz))

    # C4. Aspect coordinate adjuster @0x101B3640 (area 2 -> w=h*4/3; area 3 -> h=w*5/12)
    assert orig[0x101B3652 - BASE : 0x101B3660 - BASE] == bytes.fromhex('05eb85000e9ac11700eb91708010')
    adj_43 = assemble_thumb("""
        .syntax unified
        .thumb
        lsls r0, r5, #2
        movs r1, #3
        sdiv r0, r0, r1
        ldr  r2, [sp, #0x38]
        nop
        nop
    """)
    assert len(adj_43) == 14
    patched[0x101B3652 - BASE : 0x101B3660 - BASE] = adj_43

    assert orig[0x101B3640 - BASE : 0x101B3652 - BASE] == bytes.fromhex('022806d0042815d0052813d008282cd121e0')
    va_stub_adj = cave.alloc_code('stub_adj', """
        .syntax unified
        .thumb
        cmp  r0, #2
        bne  1f
        movw ip, #0x3653       @ 0x101B3652 | 1 (4:3)
        movt ip, #0x101b
        bx   ip
    1:
        cmp  r0, #3
        bne  2f
        add.w r0, r4, r4, lsl #2   @ r0 = r4 * 5
        movs r1, #12
        sdiv r0, r0, r1            @ r0 = r4 * 5 / 12 (exact 2.40:1)
        ldr  r2, [sp, #0x3c]
        movw ip, #0x3683       @ 0x101B3682 | 1 (vertical centering shared with 16:9!)
        movt ip, #0x101b
        bx   ip
    2:
        cmp  r0, #4
        beq  go_169
        cmp  r0, #5
        beq  go_169
        cmp  r0, #8
        bne  go_done
        movw ip, #0x3697       @ 0x101B3696 | 1 (1:1)
        movt ip, #0x101b
        bx   ip
    go_169:
        movw ip, #0x3675       @ 0x101B3674 | 1 (16:9)
        movt ip, #0x101b
        bx   ip
    go_done:
        movw ip, #0x36ab       @ 0x101B36AA | 1
        movt ip, #0x101b
        bx   ip
    """)
    install_hook('stub_adj', 0x101B3640, make_abs_jump_ip(va_stub_adj))

    # C5. [v2 BUG #2 FIX] Aspect classifier @0x101BAC34 (used by 0x1016710C/0x1016716C -> 0x101E4CBC(r0)):
    #     Return index 2 (NOT 5!) when (w*36)/h > 72 so 0x101E4CBC(2) reads 0x1152A058[2] = (1920, 800)!
    assert orig[0x101BAC44 - BASE : 0x101BAC50 - BASE] == bytes.fromhex('b2fbf1f13b2901d901207047')
    va_stub_cls = cave.alloc_code('stub_cls', """
        .syntax unified
        .thumb
        udiv r1, r2, r1
        cmp  r1, #72
        bls  1f
        movs r0, #2            @ 0x1152A058[2] = 1920x800 (exact 2.39:1, in-bounds!)
        bx   lr
    1:
        cmp  r1, #0x3b
        bls  2f
        movs r0, #1            @ 0x1152A058[1] = 1920x1080 (16:9)
        bx   lr
    2:
        movw ip, #0xac51       @ 0x101BAC50 | 1
        movt ip, #0x101b
        bx   ip
    """)
    install_hook('stub_cls', 0x101BAC44, make_abs_jump_ip(va_stub_cls))
    assert patched[0x101BAC4E - BASE : 0x101BAC50 - BASE] == bytes.fromhex('7047')

    # C6. AF Focus-point coordinate mapping @0x10509210 & @0x1050924E
    for va, exp_hex, insn in [
        (0x1050924E, '41f2a633', "movw r3, #5376"),
        (0x1050925C, 'a0f2fd12', "subw r2, r0, #336"),
        (0x1050927A, 'a1f2fd11', "subw r1, r1, #336"),
    ]:
        assert orig[va - BASE : va - BASE + 4].hex() == exp_hex
        patched[va - BASE : va - BASE + 4] = assemble_thumb(f".syntax unified\n.thumb\n{insn}\n")

    assert orig[0x10509210 - BASE : 0x1050921C - BASE] == bytes.fromhex('96f8d121092a7dd2dfe802f0')
    va_stub_af = cave.alloc_code('stub_af_map', """
        .syntax unified
        .thumb
        ldrb.w r2, [r6, #0x1d1]
        cmp  r2, #2
        beq  go_43
        cmp  r2, #3
        beq  do_239
        cmp  r2, #4
        beq  go_169
        cmp  r2, #5
        beq  go_169
        cmp  r2, #8
        beq  go_11
        movw ip, #0x932d       @ 0x1050932C | 1 (FX/DX default)
        movt ip, #0x1050
        bx   ip
    go_43:
        movw ip, #0x924d       @ 0x1050924C | 1
        movt ip, #0x1050
        bx   ip
    go_169:
        movw ip, #0x92f5       @ 0x105092F4 | 1
        movt ip, #0x1050
        bx   ip
    go_11:
        movw ip, #0x9289       @ 0x10509288 | 1
        movt ip, #0x1050
        bx   ip
    do_239:
        cmp  r5, #1
        movw r3, #2520
        beq  port_239
        cmp  r5, #3
        beq  port_239
        ldrh.w r5, [r4, #0x12c]
        sxth r1, r1
        ldrh.w r2, [r4, #0x12e]
        smulbb r5, r0, r5
        sdiv r1, r5, r1
        bfi  r0, r1, #0, #16
        asrs r1, r0, #16
        subw r1, r1, #752
        movw ip, #0x927f       @ 0x1050927E | 1
        movt ip, #0x1050
        bx   ip
    port_239:
        ldrh.w r6, [r4, #0x12c]
        subw r2, r0, #752
        movw ip, #0x929d       @ 0x1050929C | 1
        movt ip, #0x1050
        bx   ip
    """)
    install_hook('stub_af_map', 0x10509210, make_abs_jump_ip(va_stub_af) + bytes.fromhex('00bf'))

    # =========================================================================
    # D. Populate ALL 9-slot .rodata tables for Slot 2 (4:3) AND Slot 3 (2.39:1)
    # =========================================================================
    # --- Slot 2 (4:3): 5376x4024 ---
    out_43 = [(5376, 4024), (4032, 3016), (2688, 2016)]
    raw_43 = [(5392, 4040), (4624, 3462), (4048, 3030)]
    raw18_43, jpg18_43, yuv3_43, lvbuf_43 = compute_buffers(out_43, raw_43, 1348, 1010)

    assert unpack_from('<I', orig, 0x11F67784 - BASE + 2 * 4)[0] == 0x1152A0F4
    assert unpack_from('<I', orig, 0x11F677A8 - BASE + 2 * 4)[0] == 0x1152A160
    assert unpack_from('<I', orig, 0x11F677CC - BASE + 2 * 4)[0] == 0x1152A1CC
    assert unpack_from('<I', orig, 0x11F677F0 - BASE + 2 * 4)[0] == 0x1152A268
    assert unpack_from('<I', orig, 0x11F67814 - BASE + 2 * 4)[0] == 0x1152A340
    assert unpack_from('<I', orig, 0x11F67838 - BASE + 2 * 4)[0] == 0x1152A418

    for i, (w, h) in enumerate(raw_43):
        put_u16_pair(patched, 0x1152A0F4 + i * 4, w, h)
        put_u16_pair(patched, 0x1152A1CC + i * 4, w, h)
    for i, (w, h) in enumerate(out_43):
        put_u16_pair(patched, 0x1152A160 + i * 4, w, h)
    for i, (c, m, f) in enumerate(zip(
        [(5376, 4024), (5376, 4024), (5376, 4024), (4612, 3450), (4612, 3450), (4036, 3018)],
        [(8, 8), (8, 8), (8, 8), (6, 6), (6, 6), (6, 6)],
        [(0, 0)] * 6,
    )):
        put_u16_pair(patched, 0x1152A268 + i * 4, *c)
        put_u16_pair(patched, 0x1152A340 + i * 4, *m)
        put_u16_pair(patched, 0x1152A418 + i * 4, *f)

    put_u16_pair(patched, 0x1152A094 + 2 * 4, 336, 0)
    put_u16_pair(patched, 0x1152887C + 2 * 4, 336, 0)
    put_u16_pair(patched, 0x115288A0 + 2 * 4, 5376, 4024)
    put_u16_pair(patched, 0x115288C4 + 2 * 4, 5392, 4040)
    put_u16_pair(patched, 0x115288E8 + 2 * 4, 336, 0)
    put_u16_pair(patched, 0x1152890C + 2 * 4, 5376, 4024)
    for i in range(3):
        put_u16_pair(patched, 0x115279B0 + 2 * 12 + i * 4, 336, 0)

    put_u16_pair(patched, 0x115275F4 + 2 * 4, 4624, 3462)
    put_u16_pair(patched, 0x11527618 + 2 * 4, 4048, 3030)
    put_u16_pair(patched, 0x11527650 + 2 * 4, 1348, 1010)
    put_u16_pair(patched, 0x11527674 + 2 * 4, 1156, 866)
    put_u16_pair(patched, 0x11527698 + 2 * 4, 1012, 758)
    put_u16_pair(patched, 0x11527728 + 2 * 4, 674, 505)
    put_u16_pair(patched, 0x1152774C + 2 * 4, 578, 433)
    put_u16_pair(patched, 0x11527770 + 2 * 4, 506, 379)
    put_u32(patched, 0x115276BC + 2 * 4, ceil_align((1348 * 9 + 1) // 2, 16))
    put_u32(patched, 0x115276E0 + 2 * 4, ceil_align((1156 * 9 + 1) // 2, 16))
    put_u32(patched, 0x11527704 + 2 * 4, ceil_align((1012 * 9 + 1) // 2, 16))
    put_u32(patched, 0x11527794 + 2 * 4, ceil_align(674 * 3, 16))
    put_u32(patched, 0x115277B8 + 2 * 4, ceil_align(578 * 3, 16))
    put_u32(patched, 0x115277DC + 2 * 4, ceil_align(506 * 3, 16))

    put_u16_pair(patched, 0x11527A1C + 2 * 4, 1338, 1002)
    put_u16_pair(patched, 0x11527A40 + 2 * 4, 88, 2)
    put_u16_pair(patched, 0x11527A64 + 2 * 4, 1336, 1000)
    put_u16_pair(patched, 0x11527A88 + 2 * 4, 1, 1)
    put_u16_pair(patched, 0x11527AAC + 2 * 4, 1728, 1280)
    put_u16_pair(patched, 0x11528004 + 2 * 4, 1336, 1006)
    put_u16_pair(patched, 0x11528028 + 2 * 4, 6, 2)
    put_u16_pair(patched, 0x1152804C + 2 * 4, 1336, 1006)
    put_u16_pair(patched, 0x11528094 + 2 * 4, 1728, 1280)
    put_u16_pair(patched, 0x11529FD8 + 2 * 4, 1348, 1010)
    put_u16_pair(patched, 0x11529FFC + 2 * 4, 6, 2)
    put_u16_pair(patched, 0x1152A020 + 2 * 4, 1336, 1006)
    put_u16_pair(patched, 0x1152A490 + 2 * 4, 1024, 768)
    put_u16_pair(patched, 0x1152A4B4 + 2 * 4, 640, 480)
    put_u16_pair(patched, 0x1152A4D8 + 2 * 4, 320, 240)
    for i, v in enumerate(raw18_43): put_u32(patched, 0x1152812C + 2 * 72 + i * 4, v)
    for i, v in enumerate(jpg18_43): put_u32(patched, 0x115283B4 + 2 * 72 + i * 4, v)
    for i, v in enumerate(yuv3_43):  put_u32(patched, 0x11528738 + 2 * 12 + i * 4, v)
    put_u32(patched, 0x1152881C + 2 * 4, lvbuf_43)
    assert unpack_from('<3I', orig, 0x11535C28 - BASE + 2 * 12) == (113, 100, 2)
    put_u32(patched, 0x11535C28 + 2 * 12, 108)

    # --- Slot 3 (Cinema 2.39:1): 6048x2520 ---
    out_239 = [(6048, 2520), (4528, 1888), (3024, 1264)]
    raw_239 = [(6064, 2536), (5196, 2176), (4548, 1904)]
    raw18_239, jpg18_239, yuv3_239, lvbuf_239 = compute_buffers(out_239, raw_239, 1516, 642)

    assert unpack_from('<I', orig, 0x11F67784 - BASE + 3 * 4)[0] == 0x1152A100
    assert unpack_from('<I', orig, 0x11F677A8 - BASE + 3 * 4)[0] == 0x1152A16C
    assert unpack_from('<I', orig, 0x11F677CC - BASE + 3 * 4)[0] == 0x1152A1D8
    assert unpack_from('<I', orig, 0x11F677F0 - BASE + 3 * 4)[0] == 0x1152A280
    assert unpack_from('<I', orig, 0x11F67814 - BASE + 3 * 4)[0] == 0x1152A358
    assert unpack_from('<I', orig, 0x11F67838 - BASE + 3 * 4)[0] == 0x1152A430

    for i, (w, h) in enumerate(raw_239):
        put_u16_pair(patched, 0x1152A100 + i * 4, w, h)
        put_u16_pair(patched, 0x1152A1D8 + i * 4, w, h)
    for i, (w, h) in enumerate(out_239):
        put_u16_pair(patched, 0x1152A16C + i * 4, w, h)
    for i, (c, m, f) in enumerate(zip(
        [(6048, 2520), (6048, 2520), (6048, 2520), (5184, 2164), (5184, 2164), (4536, 1892)],
        [(8, 8), (8, 8), (8, 8), (6, 6), (6, 6), (6, 6)],
        [(0, 0)] * 6,
    )):
        put_u16_pair(patched, 0x1152A280 + i * 4, *c)
        put_u16_pair(patched, 0x1152A358 + i * 4, *m)
        put_u16_pair(patched, 0x1152A430 + i * 4, *f)

    put_u16_pair(patched, 0x1152A094 + 3 * 4, 0, 752)       # 752 + 2536 + 752 == 4040!
    put_u16_pair(patched, 0x1152887C + 3 * 4, 0, 752)
    put_u16_pair(patched, 0x115288A0 + 3 * 4, 6048, 2520)
    put_u16_pair(patched, 0x115288C4 + 3 * 4, 6064, 2536)
    put_u16_pair(patched, 0x115288E8 + 3 * 4, 0, 0)
    put_u16_pair(patched, 0x1152890C + 3 * 4, 6048, 2520)

    put_u16_pair(patched, 0x115275F4 + 3 * 4, 5196, 2176)
    put_u16_pair(patched, 0x11527618 + 3 * 4, 4548, 1904)
    put_u16_pair(patched, 0x11527650 + 3 * 4, 1516, 634)
    put_u16_pair(patched, 0x11527674 + 3 * 4, 1299, 544)
    put_u16_pair(patched, 0x11527698 + 3 * 4, 1137, 476)
    put_u16_pair(patched, 0x11527728 + 3 * 4, 758, 317)
    put_u16_pair(patched, 0x1152774C + 3 * 4, 650, 272)
    put_u16_pair(patched, 0x11527770 + 3 * 4, 569, 238)
    put_u32(patched, 0x115276BC + 3 * 4, ceil_align((1516 * 9 + 1) // 2, 16))
    put_u32(patched, 0x115276E0 + 3 * 4, ceil_align((1299 * 9 + 1) // 2, 16))
    put_u32(patched, 0x11527704 + 3 * 4, ceil_align((1137 * 9 + 1) // 2, 16))
    put_u32(patched, 0x11527794 + 3 * 4, ceil_align(758 * 3, 16))
    put_u32(patched, 0x115277B8 + 3 * 4, ceil_align(650 * 3, 16))
    put_u32(patched, 0x115277DC + 3 * 4, ceil_align(569 * 3, 16))

    assert unpack_from('<2H', orig, 0x11527800 - BASE + 3 * 4) == (0, 0)
    assert unpack_from('<2H', orig, 0x115278D8 - BASE + 3 * 4) == (0, 0)
    put_u16_pair(patched, 0x11527800 + 3 * 4, 379, 252)
    put_u16_pair(patched, 0x115278D8 + 3 * 4, 190, 126)

    put_u16_pair(patched, 0x11527A1C + 3 * 4, 1510, 630)
    put_u16_pair(patched, 0x11527A40 + 3 * 4, 2, 188)
    put_u16_pair(patched, 0x11527A64 + 3 * 4, 1508, 628)
    put_u16_pair(patched, 0x11527A88 + 3 * 4, 1, 1)
    put_u16_pair(patched, 0x11527AAC + 3 * 4, 1920, 800)
    put_u16_pair(patched, 0x11528004 + 3 * 4, 1512, 630)
    put_u16_pair(patched, 0x11528028 + 3 * 4, 2, 6)
    put_u16_pair(patched, 0x1152804C + 3 * 4, 1512, 630)
    put_u16_pair(patched, 0x11528094 + 3 * 4, 1920, 800)
    put_u16_pair(patched, 0x11529FD8 + 3 * 4, 1516, 642)
    put_u16_pair(patched, 0x11529FFC + 3 * 4, 2, 6)
    put_u16_pair(patched, 0x1152A020 + 3 * 4, 1512, 630)
    put_u16_pair(patched, 0x1152A490 + 3 * 4, 1024, 428)
    put_u16_pair(patched, 0x1152A4B4 + 3 * 4, 640, 268)
    put_u16_pair(patched, 0x1152A4D8 + 3 * 4, 320, 132)
    for i, v in enumerate(raw18_239): put_u32(patched, 0x1152812C + 3 * 72 + i * 4, v)
    for i, v in enumerate(jpg18_239): put_u32(patched, 0x115283B4 + 3 * 72 + i * 4, v)
    for i, v in enumerate(yuv3_239):  put_u32(patched, 0x11528738 + 3 * 12 + i * 4, v)
    put_u32(patched, 0x1152881C + 3 * 4, lvbuf_239)
    assert unpack_from('<3I', orig, 0x11535C28 - BASE + 3 * 12) == (120, 100, 3)
    put_u32(patched, 0x11535C28 + 3 * 12, 111)

    # =========================================================================
    # E. Embedded Preview / Thumbnail / Overview 5-entry Aspect Tables (#0x18e):
    #    - Repurpose retired index [2] -> exact 2.39:1 (640x268, 1920x800, 160x68, 570x238)
    #    - [v2 BUG #3 FIX] Expand Preview 2 DMA buffer sizes @0x115287E0[2] for 1920x800!
    # =========================================================================
    assert unpack_from('<2H', orig, 0x115280B8 - BASE + 2 * 4) == (600, 480)
    assert unpack_from('<I',  orig, 0x115280CC - BASE + 2 * 4)[0] == 1200
    assert unpack_from('<2H', orig, 0x115280E0 - BASE + 2 * 4) == (1350, 1080)
    assert unpack_from('<I',  orig, 0x115280F4 - BASE + 2 * 4)[0] == 2700
    assert unpack_from('<2H', orig, 0x1152A044 - BASE + 2 * 4) == (600, 480)
    assert unpack_from('<2H', orig, 0x1152A058 - BASE + 2 * 4) == (1350, 1080)
    assert unpack_from('<2H', orig, 0x1152A06C - BASE + 2 * 4) == (150, 120)
    assert unpack_from('<2H', orig, 0x1152A080 - BASE + 2 * 4) == (468, 375)
    assert unpack_from('<3I', orig, 0x115287E0 - BASE + 2 * 12) == (947712, 474112, 237056)

    put_u16_pair(patched, 0x115280B8 + 2 * 4, 640, 268)
    put_u32(patched,      0x115280CC + 2 * 4, 1280)
    put_u16_pair(patched, 0x115280E0 + 2 * 4, 1920, 800)
    put_u32(patched,      0x115280F4 + 2 * 4, 3840)
    put_u16_pair(patched, 0x1152A044 + 2 * 4, 640, 268)
    put_u16_pair(patched, 0x1152A058 + 2 * 4, 1920, 800)
    put_u16_pair(patched, 0x1152A06C + 2 * 4, 160, 68)
    put_u16_pair(patched, 0x1152A080 + 2 * 4, 570, 238)
    # Preview 2 JPEG DMA buffers for 1920x800 (1,536,000 px):
    #   Q0 @0x115287E0[2]: (998912, 499712, 250368)
    #   Q1 @0x11528840[2] [v3 FIX #7]: (1382400, 691200, 345600) — exact Nikon formula ceil_align(w*h*f, 512)
    prev2_239 = [ceil_align(int(1920 * 800 * f) + 512, 512) for f in (0.65, 0.325, 0.1625)]
    assert prev2_239 == [998912, 499712, 250368]
    for i, v in enumerate(prev2_239):
        put_u32(patched, 0x115287E0 + 2 * 12 + i * 4, v)

    assert unpack_from('<3I', orig, 0x11528840 - BASE + 2 * 12) == (1312256, 656384, 328192)
    prev2_q1_239 = [ceil_align(int(1920 * 800 * f), 512) for f in (0.90, 0.45, 0.225)]
    assert prev2_q1_239 == [1382400, 691200, 345600]
    for i, v in enumerate(prev2_q1_239):
        put_u32(patched, 0x11528840 + 2 * 12 + i * 4, v)

    # Patch all 6 [#0x18e] writer sites (area 2 -> 3, area 3 -> 2, area 4/5 -> 1, area 8 -> 4, else -> 0)
    def make_18e_stub(name: str, in_reg: str, tmp_reg: str, base_reg: str, ret_va: int,
                      pre_asm: str = "", skip_zero: bool = False) -> int:
        zero_asm = "b done_18e" if skip_zero else f"movs {tmp_reg}, #0\nstrb.w {tmp_reg}, [{base_reg}, #0x18e]\nb done_18e"
        return cave.alloc_code(name, f"""
            .syntax unified
            .thumb
            {pre_asm}
            cmp  {in_reg}, #2
            bne  1f
            movs {tmp_reg}, #3
            b    st_18e
        1:
            cmp  {in_reg}, #3
            bne  2f
            movs {tmp_reg}, #2
            b    st_18e
        2:
            cmp  {in_reg}, #4
            beq  is_169
            cmp  {in_reg}, #5
            beq  is_169
            cmp  {in_reg}, #8
            bne  is_zero
            movs {tmp_reg}, #4
            b    st_18e
        is_169:
            movs {tmp_reg}, #1
        st_18e:
            strb.w {tmp_reg}, [{base_reg}, #0x18e]
            b    done_18e
        is_zero:
            {zero_asm}
        done_18e:
            movw ip, #0x{(ret_va | 1) & 0xffff:04x}
            movt ip, #0x{((ret_va | 1) >> 16) & 0xffff:04x}
            bx   ip
        """)

    assert orig[0x103123C8 - BASE : 0x103123D2 - BASE] == bytes.fromhex('4ad004294cd005294ad0')
    va_18e_1 = make_18e_stub('stub_18e_1', 'r1', 'r0', 'r4', 0x103123DA)
    install_hook('stub_18e_1', 0x103123C8, make_abs_jump_ip(va_18e_1))

    assert orig[0x10312EF8 - BASE : 0x10312F04 - BASE] == bytes.fromhex('4ff0020b092812d2dfe800f0')
    va_18e_2 = make_18e_stub('stub_18e_2', 'r0', 'r0', 'r5', 0x10312F32, pre_asm="mov.w r11, #2")
    install_hook('stub_18e_2', 0x10312EF8, make_abs_jump_ip(va_18e_2))

    assert orig[0x10313086 - BASE : 0x10313090 - BASE] == bytes.fromhex('09280cd2dfe800f00b0b')
    va_18e_3 = make_18e_stub('stub_18e_3', 'r0', 'r0', 'r5', 0x103130B0)
    install_hook('stub_18e_3', 0x10313086, make_abs_jump_ip(va_18e_3))

    assert orig[0x10313452 - BASE : 0x1031345C - BASE] == bytes.fromhex('09280fd2dfe800f00e0e')
    va_18e_4 = make_18e_stub('stub_18e_4', 'r0', 'r0', 'r5', 0x1031347A)
    install_hook('stub_18e_4', 0x10313452, make_abs_jump_ip(va_18e_4))

    assert orig[0x10313854 - BASE : 0x1031385E - BASE] == bytes.fromhex('02290bd0042906d00529')
    va_18e_5 = make_18e_stub('stub_18e_5', 'r1', 'r1', 'r0', 0x103137E4)
    install_hook('stub_18e_5', 0x10313854, make_abs_jump_ip(va_18e_5))

    assert orig[0x1031526A - BASE : 0x10315274 - BASE] == bytes.fromhex('02281ad004281bd00528')
    va_18e_6 = make_18e_stub('stub_18e_6', 'r0', 'r0', 'r7', 0x103152B6, skip_zero=True)
    install_hook('stub_18e_6', 0x1031526A, make_abs_jump_ip(va_18e_6))

    # =========================================================================
    # E2. [v3 PRIMARY STRETCH & PLAYBACK FIXES!]
    #     1) 0x1016FEB0: Master still-capture [state+0x484] -> [job+0x18e] writer
    #     2) 0x1006E406: Still-capture [r4,#3] aspect enum writer (caller 0x10140D00)
    #     3) 0x1006E3E7: Readout class twin 0x1006E3D8 (area 3 -> 0 FX, caller 0x10140CF8)
    #     4) 0x10311F44: Playback Preview 1/2 dims by aspect (reads 0x1152A044/0x1152A058)
    #     5) 0x10311E96: Playback Preview 1/2 dims by area (maps area -> aspect -> stub_311f44)
    #     6) 0x10311FB2: Playback aspect classifier (fix 8-bit uxtb overflow on 6048x2520!)
    #     7) 0x10311E68: Playback Prev1/Thumb classifier (r0 > 0xF3 -> aspect 2 = 640x268/160x68)
    #     8) 0x114C78B8..0x114C78EE: Lens distortion / vignette R & H/R tables
    # =========================================================================
    # v3 #1: Master still-capture [state+0x484] -> [job+0x18e] mapper @0x1016FEB0..0x1016FED6
    assert orig[0x1016FEB0 - BASE : 0x1016FEBC - BASE] == bytes.fromhex('d5f8340109280ed2dfe800f0')
    va_stub_16feb0 = cave.alloc_code('stub_16feb0', """
        .syntax unified
        .thumb
        ldr.w r0, [r5, #0x134]
        cmp   r0, #9
        bhs   done_16feb0
        cmp   r0, #2
        beq   m16_43
        cmp   r0, #3
        beq   m16_239
        cmp   r0, #8
        beq   m16_11
        cmp   r0, #4
        blo   m16_32
        movs  r0, #1           @ 4, 5, 6, 7 -> 1 (16:9)
        b     st_16feb0
    m16_32:
        movs  r0, #0           @ 0, 1 -> 0 (3:2)
        b     st_16feb0
    m16_239:
        movs  r0, #2           @ 3 -> 2 (2.39:1 -> 640x268 / 1920x800)
        b     st_16feb0
    m16_43:
        movs  r0, #3           @ 2 -> 3 (4:3 -> 640x480 / 1440x1080)
        b     st_16feb0
    m16_11:
        movs  r0, #4           @ 8 -> 4 (1:1 -> 480x480 / 1080x1080)
    st_16feb0:
        strb  r0, [r4, #0x14]
    done_16feb0:
        movw  ip, #0xfed7      @ 0x1016FED6 | 1
        movt  ip, #0x1016
        bx    ip
    """)
    install_hook('stub_16feb0', 0x1016FEB0, make_abs_jump_ip(va_stub_16feb0))

    # v3 #2: Still-capture aspect enum function @0x1006E406 (caller 0x10140D00 -> [r4, #3])
    assert orig[0x1006E406 - BASE : 0x1006E412 - BASE] == bytes.fromhex('01460520092907d2dfe801f0')
    va_stub_6e406 = cave.alloc_code('stub_6e406', """
        .syntax unified
        .thumb
        cmp   r0, #9
        bhs   e406_r5
        cmp   r0, #2
        beq   e406_r3
        cmp   r0, #3
        beq   e406_r2
        cmp   r0, #8
        beq   e406_r4
        cmp   r0, #4
        blo   e406_r0
        movs  r0, #1
        bx    lr
    e406_r0:
        movs  r0, #0
        bx    lr
    e406_r2:
        movs  r0, #2
        bx    lr
    e406_r3:
        movs  r0, #3
        bx    lr
    e406_r4:
        movs  r0, #4
        bx    lr
    e406_r5:
        movs  r0, #5
        bx    lr
    """)
    install_hook('stub_6e406', 0x1006E406, make_abs_jump_ip(va_stub_6e406))

    # v3 #3: Readout class twin @0x1006E3D8 (tbb[3] @0x1006E3E7: 0x05 -> 0x04 so area 3 -> 0 FX)
    assert orig[0x1006E3E4 - BASE : 0x1006E3EA - BASE] == bytes.fromhex('040304050403')
    patched[0x1006E3E7 - BASE] = 0x04

    # v3 #4: Playback Preview 1/2 dims by aspect @0x10311F44 (reads directly from 0x1152A044/0x1152A058!)
    assert orig[0x10311F44 - BASE : 0x10311F4E - BASE] == bytes.fromhex('10b5dab1052940f28022')
    va_stub_311f44 = cave.alloc_code('stub_311f44', """
        .syntax unified
        .thumb
        cmp   r1, #5
        bhs   f44_done
        cmp   r2, #0
        bne   f44_p1
        movw  r3, #0xa058      @ 0x1152A058 (Preview 2 table)
        movt  r3, #0x1152
        b     f44_copy
    f44_p1:
        movw  r3, #0xa044      @ 0x1152A044 (Preview 1 table)
        movt  r3, #0x1152
    f44_copy:
        add.w r3, r3, r1, lsl #2
        ldrh  r1, [r3]
        ldrh  r2, [r3, #2]
        strh  r1, [r0]
        strh  r2, [r0, #2]
    f44_done:
        bx    lr
    """)
    install_hook('stub_311f44', 0x10311F44, make_abs_jump_ip(va_stub_311f44))

    # v3 #5: Playback Preview 1/2 dims by area @0x10311E96 (maps area -> aspect, tail-calls stub_311f44!)
    assert orig[0x10311E96 - BASE : 0x10311EA0 - BASE] == bytes.fromhex('70b5eab1092940f28022')
    va_stub_311e96 = cave.alloc_code('stub_311e96', f"""
        .syntax unified
        .thumb
        cmp   r1, #9
        bhs   e96_done
        cmp   r1, #2
        beq   e96_43
        cmp   r1, #3
        beq   e96_239
        cmp   r1, #8
        beq   e96_11
        cmp   r1, #4
        blo   e96_32
        movs  r1, #1           @ 4, 5, 6, 7 -> 1 (16:9)
        b     e96_go
    e96_32:
        movs  r1, #0           @ 0, 1 -> 0 (3:2)
        b     e96_go
    e96_239:
        movs  r1, #2           @ 3 -> 2 (2.39:1)
        b     e96_go
    e96_43:
        movs  r1, #3           @ 2 -> 3 (4:3)
        b     e96_go
    e96_11:
        movs  r1, #4           @ 8 -> 4 (1:1)
    e96_go:
        movw  ip, #0x{(va_stub_311f44 | 1) & 0xffff:04x}
        movt  ip, #0x{((va_stub_311f44 | 1) >> 16) & 0xffff:04x}
        bx    ip
    e96_done:
        bx    lr
    """)
    install_hook('stub_311e96', 0x10311E96, make_abs_jump_ip(va_stub_311e96))

    # v3 #6: Playback aspect classifier @0x10311FB2 (fix 8-bit uxtb truncation on 6048x2520 -> 307 -> 51!)
    assert orig[0x10311FB2 - BASE : 0x10311FBE - BASE] == bytes.fromhex('b0f90010b0f90200c90191fb')
    va_stub_311fb2 = cave.alloc_code('stub_311fb2', """
        .syntax unified
        .thumb
        ldrsh.w r1, [r0]
        ldrsh.w r0, [r0, #2]
        lsls  r1, r1, #7
        sdiv  r0, r1, r0
        cmp   r0, #0xf3        @ > 1.90:1 (6048x2520 -> 307) BEFORE uxtb!
        bgt   fb2_r2
        uxtb  r0, r0
        cmp   r0, #0x90
        bls   fb2_r4
        cmp   r0, #0xa5
        bls   fb2_r2
        cmp   r0, #0xb6
        bls   fb2_r3
        cmp   r0, #0xd2
        bls   fb2_r0
        movs  r0, #1
        bx    lr
    fb2_r0:
        movs  r0, #0
        bx    lr
    fb2_r2:
        movs  r0, #2
        bx    lr
    fb2_r3:
        movs  r0, #3
        bx    lr
    fb2_r4:
        movs  r0, #4
        bx    lr
    """)
    install_hook('stub_311fb2', 0x10311FB2, make_abs_jump_ip(va_stub_311fb2))

    # v3 #7: Playback Prev1/Thumb classifier @0x10311E68 (2-byte patch: bhi 0x10311E8A -> bhi 0x10311E52 => aspect 2)
    assert orig[0x10311E66 - BASE : 0x10311E6C - BASE] == bytes.fromhex('f3280fd80120')
    assert orig[0x10311E52 - BASE : 0x10311E56 - BASE] == bytes.fromhex('02200ae0')  # movs r0,#2; b 0x10311E6C
    patched[0x10311E68 - BASE : 0x10311E6A - BASE] = bytes.fromhex('f3d8')          # bhi 0x10311E52

    # v3 #8: Lens Distortion / Vignette Control 9-slot u16 tables @0x114C78B8..0x114C78EE
    for tbl_va, exp_2, exp_3, new_2, new_3 in [
        (0x114C78B8, 3637, 3427, 3786, 3694),  # R1 = hypot(W,H)/hypot(6048,4024)*4096
        (0x114C78CA, 3637, 3427, 3786, 3694),  # R2
        (0x114C78DC, 2558, 2272, 2454, 1575),  # H1 = H/hypot(W,H)*4096
        (0x114C78EE, 2558, 2272, 2454, 1575),  # H2
    ]:
        assert unpack_from('<2H', orig, tbl_va - BASE + 2 * 2) == (exp_2, exp_3)
        put_u16_pair(patched, tbl_va + 2 * 2, new_2, new_3)

    # =========================================================================
    # E3. [v4 PHOTO / VIDEO N-LOG SEPARATION @0x1023AD10]
    #     Gate ISP N-Log LUT loader (0x1019B406 -> 0x1023AD10) behind hardware
    #     Photo/Movie selector 0x138D == 1 (Movie ONLY) so Photo mode NEVER gets
    #     flat/grey N-Log even while Movie N-Log settings (0x1389 & 0x116E) stay ON!
    # =========================================================================
    assert orig[0x1023AD10 - BASE : 0x1023AD1E - BASE] == bytes.fromhex('2de90e1041f2893029f76fff0128')
    va_stub_nlog_movie = cave.alloc_code('stub_nlog_movie_only', """
        .syntax unified
        .thumb
        movw  r0, #0x138d      @ Hardware Photo (0) / Movie (1) selector switch
        movw  ip, #0x4bfb      @ 0x10164BFA | 1 (get_setting)
        movt  ip, #0x1016
        blx   ip
        cmp   r0, #1
        bne   nlog_off         @ Photo mode -> NEVER apply N-Log!
        movw  r0, #0x1389      @ Existing N-Log condition #1
        movw  ip, #0x4bfb
        movt  ip, #0x1016
        blx   ip
        cmp   r0, #1
        bne   nlog_off
        movw  r0, #0x116e      @ Existing N-Log condition #2
        movw  ip, #0x4bfb
        movt  ip, #0x1016
        blx   ip
        cmp   r0, #1
        bne   nlog_off
        pop.w {r1, r2, r3, r12}
        movw  ip, #0xb40b      @ 0x1019B40A | 1 -> ENABLE N-Log LUTs
        movt  ip, #0x1019
        bx    ip
    nlog_off:
        pop.w {r1, r2, r3, r12}
        movw  ip, #0xb507      @ 0x1019B506 | 1 -> NORMAL Picture Control LUTs
        movt  ip, #0x1019
        bx    ip
    """)
    nlog_trampoline = bytes.fromhex('2de90e10') + make_abs_jump_ip(va_stub_nlog_movie)
    assert len(nlog_trampoline) == 14
    install_hook('stub_nlog_movie_only', 0x1023AD10, nlog_trampoline)

    # =========================================================================
    # F. IMPU LV Band Table 0x114C6D3C + Indexer 0x100B58E8 + Mode Selector 0x100B3A56
    #    + Live View 1/4 Binning Table 0x1152EAA4 + [v2 BUG #1 & #7 FIXES!]
    # =========================================================================
    # [v2 BUG #1 — FATAL Err FIX] 0x10072B50 readout class: area 3 -> 0 (FX readout, NOT 2 = 1.2x!)
    assert orig[0x10072B5E - BASE : 0x10072B64 - BASE] == bytes.fromhex('040304050403')
    patched[0x10072B61 - BASE] = 0x04

    # [v2 BUG #7 FIX] 0x100B2CC2 IMPU/ISP tuning class: area 3 -> 0x19 (FX class 0, NOT 0x08 = class 2!)
    assert orig[0x100B2CC6 - BASE : 0x100B2CCC - BASE] == bytes.fromhex('190519080a0c')
    patched[0x100B2CC9 - BASE] = 0x19

    impu_bands = bytearray(orig[0x114C6D3C - BASE : 0x114C6D3C - BASE + 16 * 10])
    assert impu_bands[2 * 10 : 3 * 10] == bytes(10)
    assert impu_bands[7 * 10 : 8 * 10] == bytes(10)
    impu_bands[2 * 10 : 3 * 10] = pack('<HHBBHH', 10922, 10922, 52, 39, 50, 38)
    impu_bands[7 * 10 : 8 * 10] = pack('<HHBBHH', 10922, 10922, 59, 39, 50, 36)
    impu_bands += pack('<HHBBHH', 10922, 10922, 59, 24, 50, 34)
    va_impu_bands = cave.alloc_bytes('impu_bands_17', bytes(impu_bands))
    assert unpack_from('<I', orig, 0x100B5934 - BASE)[0] == 0x114C6D3C
    put_u32(patched, 0x100B5934, va_impu_bands)

    assert orig[0x100B58E8 - BASE : 0x100B58F2 - BASE] == bytes.fromhex('0929efd2dfe801f00608')
    va_stub_impu_m3 = cave.alloc_code('stub_impu_m3', """
        .syntax unified
        .thumb
        cmp  r1, #0
        beq  r_0
        cmp  r1, #1
        beq  r_1
        cmp  r1, #2
        beq  r_2
        cmp  r1, #3
        beq  r_16
        cmp  r1, #4
        beq  r_4
        cmp  r1, #8
        beq  r_3
        b    r_def
    r_0:  movs r0, #0
          b    r_def
    r_1:  movs r0, #1
          b    r_def
    r_2:  movs r0, #2
          b    r_def
    r_3:  movs r0, #3
          b    r_def
    r_4:  movs r0, #4
          b    r_def
    r_16: movs r0, #16
    r_def:
        movw ip, #0x58cd       @ 0x100B58CC | 1 (pop {r4, pc})
        movt ip, #0x100b
        bx   ip
    """)
    install_hook('stub_impu_m3', 0x100B58E8, make_abs_jump_ip(va_stub_impu_m3))

    assert orig[0x100B3A56 - BASE : 0x100B3A6E - BASE] == bytes.fromhex('51b1022908d0082906d0042904d0012904d0052902d035e0')
    impu_mode_patch = (
        bytes.fromhex('01290bd0')      # cmp r1,#1; beq 100b3a72
        + bytes.fromhex('052909d0')    # cmp r1,#5; beq 100b3a72
        + bytes.fromhex('042905d9')    # cmp r1,#4; bls 100b3a6e (0,2,3,4 -> 2)
        + bytes.fromhex('082903d0')    # cmp r1,#8; beq 100b3a6e (8 -> 2)
        + bytes.fromhex('38e0')        # b 100b3ada
        + bytes.fromhex('00bf00bf00bf')
    )
    assert len(impu_mode_patch) == 24
    install_hook('impu_mode_in_place', 0x100B3A56, impu_mode_patch)

    assert unpack_from('<8I', orig, 0x1152EE44 - BASE) == (1, 1, 1, 1, 1, 1, 1, 1)
    assert unpack_from('<8I', orig, 0x1152EE64 - BASE) == (1, 1, 1, 1, 1, 1, 1, 1)
    patched[0x1152EE44 - BASE : 0x1152EE64 - BASE] = pack('<8I', 1, 3, 1, 3, 3, 4, 3, 4)
    patched[0x1152EE64 - BASE : 0x1152EE84 - BASE] = pack('<8I', 1, 3, 1, 3, 3, 4, 3, 4)

    # =========================================================================
    # G. .data Tables, Area-to-Mode Mappers & [v2 BUG #4, #5, #6 FIXES!]
    # =========================================================================
    data_sm_fixes = [
        (0x11F16544, (2760, 918),  (2020, 1342)),
        (0x11F165EC, (0, 0),       (320, 0)),
        (0x11F16604, (2760, 918),  (2020, 1342)),
        (0x11F1664C, (6928, 5520), (5424, 4040)),
        (0x11F16664, (1380, 918),  (1514, 1006)),
        (0x11F166AC, (1732, 1380), (1348, 1010)),
        (0x11F165F8, (0, 296),     (0, 736)),
        (0x11F16658, (6064, 3448), (6064, 2568)),
        (0x11F166B8, (1516, 862),  (1516, 642)),
    ]
    for va, exp_old, new_val in data_sm_fixes:
        assert unpack_from('<2H', orig, va - BASE) == exp_old, f"Mismatch @0x{va:08x}"
        put_u16_pair(patched, va, *new_val)

    lv_coord_fixes = [
        # Slot 2 (+8)
        (0x11F17B8C, (0, 0), (2, 7)),
        (0x11F17BB0, (0, 0), (6060, 4026)),
        (0x11F17BD4, (0, 0), (2020, 1342)),
        (0x11F17BF8, (0, 0), (2020, 1342)),
        (0x11F17C1C, (0, 0), (1514, 1006)),
        (0x11F17C40, (0, 0), (89, 3)),
        (0x11F17C64, (0, 0), (1336, 1000)),
        (0x11F17CD0, (0, 0), (1514, 1006)),
        # Slot 3 (+12)
        (0x11F17B90, (0, 0), (2, 7)),
        (0x11F17BB4, (0, 0), (6060, 4026)),
        (0x11F17BD8, (0, 0), (2020, 1342)),
        (0x11F17BFC, (0, 0), (2020, 1342)),
        (0x11F17C20, (0, 0), (1514, 1006)),
        (0x11F17C44, (0, 0), (3, 189)),
        (0x11F17C68, (0, 0), (1508, 628)),
        (0x11F17C8C, (0, 0), (1514, 1006)),
        (0x11F17CD4, (0, 0), (1514, 1006)),
    ]
    for va, exp_old, new_val in lv_coord_fixes:
        assert unpack_from('<2H', orig, va - BASE) == exp_old, f"Mismatch @0x{va:08x}"
        put_u16_pair(patched, va, *new_val)

    # G3. .data stride-0x74 descriptor table @0x11F1876C ([2] -> 4:3, [5] -> 2.39:1)
    #     and tbl_40 @0x11F18C68 ([5] h0 -> (8, 4, 196, 370))
    #     + [v2 BUG #6 FIX] Route area 3 (0x101CBFF6(3) == 3) -> index 5 in BOTH 0x101A7B34 & 0x101DD110!
    assert unpack_from('<4H', orig, 0x11F188C0 - BASE) == (5032, 4024, 508, 0)
    patched[0x11F188C0 - BASE : 0x11F188C8 - BASE] = pack('<4H', 5376, 4024, 336, 0)
    assert unpack_from('<4H', orig, 0x11F18A1C - BASE) == (6048, 3402, 0, 312)
    patched[0x11F18A1C - BASE : 0x11F18A24 - BASE] = pack('<4H', 6048, 2520, 0, 752)
    assert unpack_from('<4I', orig, 0x11F18C68 - BASE + 5 * 64) == (4, 4, 558, 370)
    patched[0x11F18C68 - BASE + 5 * 64 : 0x11F18C68 - BASE + 5 * 64 + 16] = pack('<4I', 8, 4, 196, 370)

    assert orig[0x101A7B38 - BASE + 3] == 0x44
    patched[0x101A7B38 - BASE + 3] = 0x16  # -> 0x101A7B64 (mov.w r8, #5)
    assert orig[0x101DD14A - BASE + 3] == 0x06
    patched[0x101DD14A - BASE + 3] = 0x10  # -> 0x101DD16A (movs r0, #5)

    # G4. .data 9x24B & 9x8B rect tables @0x11F19E3C & @0x11F19F74
    assert orig[0x11F19E6C - BASE : 0x11F19E6C - BASE + 24] == bytes(24)
    assert orig[0x11F19E84 - BASE : 0x11F19E84 - BASE + 24] == bytes(24)
    patched[0x11F19E6C - BASE : 0x11F19E6C - BASE + 24] = pack('<12H', 1, 0, 19, 12,  1, 0, 11, 12,  0, 0, 4, 12)
    patched[0x11F19E84 - BASE : 0x11F19E84 - BASE + 24] = pack('<12H', 0, 2, 20, 10,  0, 3, 12, 9,   0, 3, 4, 9)

    assert orig[0x11F19F84 - BASE : 0x11F19F84 - BASE + 8] == bytes(8)
    assert orig[0x11F19F8C - BASE : 0x11F19F8C - BASE + 8] == bytes(8)
    patched[0x11F19F84 - BASE : 0x11F19F84 - BASE + 8] = pack('<4H', 1, 0, 7, 8)
    patched[0x11F19F8C - BASE : 0x11F19F8C - BASE + 8] = pack('<4H', 0, 2, 8, 6)

    # G4b. [v2 BUG #4 FIX] Face/Eye-AF & Subject Tracking ROI table @0x11F873E0 (RAM 0xC18F260C) + 0x100C7256!
    assert unpack_from('<8I', orig, 0x11F873E0 - BASE + 2 * 32) == (1514, 1006, 0, 0, 0, 0, 0, 0)
    assert unpack_from('<8I', orig, 0x11F873E0 - BASE + 5 * 32) == (1514, 1006, 132, 112, 984, 552, 984, 552)
    patched[0x11F873E0 - BASE + 2 * 32 : 0x11F873E0 - BASE + 3 * 32] = pack('<8I', 1514, 1006, 44, 0, 1336, 1000, 1336, 1000)
    patched[0x11F873E0 - BASE + 5 * 32 : 0x11F873E0 - BASE + 6 * 32] = pack('<8I', 1514, 1006, 0, 94, 1508, 628, 1508, 628)
    assert orig[0x100C7256 - BASE : 0x100C7258 - BASE] == bytes.fromhex('0525')  # movs r5, #5
    patched[0x100C7256 - BASE : 0x100C7258 - BASE] = bytes.fromhex('0325')     # movs r5, #3 (area 3!)

    # G5. AE matrix selector @0x100DED1A[0x14] + [v2 BUG #5 FIX] AE full-width coord @0x100E5392/0x100E539A
    assert orig[0x100DED1A - BASE + 0x14] == 0x0E
    patched[0x100DED1A - BASE + 0x14] = 0x12
    assert orig[0x100E5390 - BASE : 0x100E539C - BASE] == bytes.fromhex('05280ad0132808d0172806d0')
    patched[0x100E5392 - BASE : 0x100E5394 - BASE] = bytes.fromhex('00bf')  # nop beq on sm==0x05
    patched[0x100E539A - BASE : 0x100E539C - BASE] = bytes.fromhex('00bf')  # nop beq on sm==0x17

    # G6. Area-to-mode TBBs & validators for Slot 3
    assert orig[0x100C7668 - BASE + 3] == 0x05
    patched[0x100C7668 - BASE + 3] = 0x0E
    assert orig[0x10126142 - BASE + 3] == 0xE1
    patched[0x10126142 - BASE + 3] = 0x05
    assert orig[0x101263CE - BASE + 3] == 0x74
    patched[0x101263CE - BASE + 3] = 0x6F

    # G7. 0x10095134 (stores sensor_mode_id into [0xC1881608+5]): map area 3 -> r3 (=5)
    assert orig[0x10095134 - BASE : 0x10095144 - BASE] == bytes.fromhex('022a26d0082a09d0042a0ad0052a0ad0')
    va_stub_sm5 = cave.alloc_code('stub_sm5', """
        .syntax unified
        .thumb
        cmp  r2, #2
        bne  1f
        strb r0, [r4, #5]      @ r0 == 2
        b    done_sm5
    1:
        cmp  r2, #8
        bne  2f
        movs r2, #3
        strb r2, [r4, #5]
        b    done_sm5
    2:
        cmp  r2, #4
        bne  3f
        strb r1, [r4, #5]      @ r1 == 4
        b    done_sm5
    3:
        cmp  r2, #3
        beq  is_m5
        cmp  r2, #5
        bne  is_fx
    is_m5:
        strb r3, [r4, #5]      @ r3 == 5
        b    done_sm5
    is_fx:
        strb.w r10, [r4, #5]   @ r10 == 0
    done_sm5:
        movw ip, #0x5189       @ 0x10095188 | 1
        movt ip, #0x1009
        bx   ip
    """)
    install_hook('stub_sm5', 0x10095134, make_abs_jump_ip(va_stub_sm5))

    # G8. Area validator 0x1018FC26: preserve area 3 -> return 3
    assert orig[0x1018FC26 - BASE : 0x1018FC30 - BASE] == bytes.fromhex('092810d2dfe800f00f05')
    va_stub_val = cave.alloc_code('stub_val_18fc26', """
        .syntax unified
        .thumb
        cmp  r0, #1
        beq  ok_v
        cmp  r0, #2
        beq  ok_v
        cmp  r0, #3
        beq  ok_v
        cmp  r0, #4
        beq  ok_v
        cmp  r0, #5
        beq  ok_v
        cmp  r0, #8
        beq  ok_v
        movs r0, #0
    ok_v:
        bx   lr
    """)
    install_hook('stub_val_18fc26', 0x1018FC26, make_abs_jump_ip(va_stub_val))

    # =========================================================================
    # H. EXPEED6 SIF / Sensor Readout / Timing / Metering / PDAF Tables
    # =========================================================================
    def clone_expand(name: str, src_va: int, orig_cnt: int, esz: int, extras: list) -> int:
        blob = bytearray(orig[src_va - BASE : src_va - BASE + orig_cnt * esz])
        for e in extras:
            assert len(e) == esz
            blob += e
        return cave.alloc_bytes(name, bytes(blob))

    # 1) M0_T0 (376B, cnt 4 -> 6)
    m0_t0_43 = bytearray(orig[0x1152B430 - BASE : 0x1152B430 - BASE + 376])
    set_u16_at(m0_t0_43, 0x000, 4040)
    set_u16_at(m0_t0_43, 0x002, 0)
    set_u16_at(m0_t0_43, 0x004, 5424)
    set_u16_at(m0_t0_43, 0x006, 320)
    set_u16_at(m0_t0_43, 0x170, 1356)
    set_u16_at(m0_t0_43, 0x172, 5424)

    m0_t0_239 = bytearray(orig[0x1152B430 - BASE : 0x1152B430 - BASE + 376])
    set_u16_at(m0_t0_239, 0x000, 2568)
    set_u16_at(m0_t0_239, 0x002, 736)
    new_m0_t0 = clone_expand('M0_T0', 0x1152B430, 4, 376, [m0_t0_43, m0_t0_239])

    # 2) M3_T0 (376B, cnt 5 -> 7)
    m3_t0_e0 = orig[0x1152BA10 - BASE : 0x1152BA10 - BASE + 376]
    new_m3_t0 = clone_expand('M3_T0', 0x1152BA10, 5, 376, [m3_t0_e0, m3_t0_e0])

    # 3) M0_T1 (148B, cnt 4 -> 6)
    m0_t1_43 = bytearray(orig[0x1152D8E8 - BASE : 0x1152D8E8 - BASE + 148])
    set_u16_at(m0_t1_43, 0x016, 4040)
    set_u16_at(m0_t1_43, 0x01A, 1356)
    set_u16_at(m0_t1_43, 0x06C, 1010)
    set_u16_at(m0_t1_43, 0x07C, 1075)

    m0_t1_239 = bytearray(orig[0x1152D8E8 - BASE : 0x1152D8E8 - BASE + 148])
    set_u16_at(m0_t1_239, 0x016, 2568)
    set_u16_at(m0_t1_239, 0x06C, 642)
    new_m0_t1 = clone_expand('M0_T1', 0x1152D8E8, 4, 148, [m0_t1_43, m0_t1_239])

    # 4) M3_T1 (148B, cnt 5 -> 7)
    m3_t1_e0 = orig[0x1152DB38 - BASE : 0x1152DB38 - BASE + 148]
    new_m3_t1 = clone_expand('M3_T1', 0x1152DB38, 5, 148, [m3_t1_e0, m3_t1_e0])

    # 5) M0_T2 (612B, cnt 4 -> 6)
    m0_t2_43 = bytearray(orig[0x1152FDC4 - BASE : 0x1152FDC4 - BASE + 612])
    set_u16_at(m0_t2_43, 0x000, 216)
    set_u16_at(m0_t2_43, 0x00C, (20 << 8) | 26)
    set_u16_at(m0_t2_43, 0x00E, 28)
    set_u16_at(m0_t2_43, 0x016, (20 << 8) | 26)
    for blk in (0x018, 0x022, 0x02C):
        set_u16_at(m0_t2_43, blk + 0, 30)
        set_u16_at(m0_t2_43, blk + 8, (40 << 8) | 54)
    set_u16_at(m0_t2_43, 0x118, 2); set_u16_at(m0_t2_43, 0x120, 1084); set_u16_at(m0_t2_43, 0x124, 160)
    set_u16_at(m0_t2_43, 0x150, 2); set_u16_at(m0_t2_43, 0x158, 504);  set_u16_at(m0_t2_43, 0x15C, 344)

    m0_t2_239 = bytearray(orig[0x1152FDC4 - BASE + 3 * 612 : 0x1152FDC4 - BASE + 4 * 612])
    set_u16_at(m0_t2_239, 0x002, 756)
    set_u16_at(m0_t2_239, 0x006, 158)
    set_u16_at(m0_t2_239, 0x00A, 158)
    set_u16_at(m0_t2_239, 0x00C, (16 << 8) | 30)
    set_u16_at(m0_t2_239, 0x010, 16)
    set_u16_at(m0_t2_239, 0x014, 38)
    set_u16_at(m0_t2_239, 0x016, (16 << 8) | 30)
    for blk in (0x018, 0x022, 0x02C):
        set_u16_at(m0_t2_239, blk + 2, 32)
        set_u16_at(m0_t2_239, blk + 8, (24 << 8) | 60)
    set_u16_at(m0_t2_239, 0x11A, 2); set_u16_at(m0_t2_239, 0x122, 1088); set_u16_at(m0_t2_239, 0x126, 74)
    set_u16_at(m0_t2_239, 0x152, 2); set_u16_at(m0_t2_239, 0x15A, 504);  set_u16_at(m0_t2_239, 0x15E, 160)
    new_m0_t2 = clone_expand('M0_T2', 0x1152FDC4, 4, 612, [m0_t2_43, m0_t2_239])

    # 6) M3_T2 (612B, cnt 5 -> 7)
    m3_t2_43 = bytearray(orig[0x115309B8 - BASE : 0x115309B8 - BASE + 612])
    set_u16_at(m3_t2_43, 0x000, 152)
    set_u16_at(m3_t2_43, 0x00C, (20 << 8) | 26)
    set_u16_at(m3_t2_43, 0x00E, 106)
    set_u16_at(m3_t2_43, 0x016, (20 << 8) | 26)
    set_u16_at(m3_t2_43, 0x118, 44); set_u16_at(m3_t2_43, 0x120, 1074); set_u16_at(m3_t2_43, 0x124, 160)
    set_u16_at(m3_t2_43, 0x134, 44); set_u16_at(m3_t2_43, 0x140, 640)
    set_u16_at(m3_t2_43, 0x150, 44); set_u16_at(m3_t2_43, 0x158, 502);  set_u16_at(m3_t2_43, 0x15C, 344)

    m3_t2_239 = bytearray(orig[0x115309B8 - BASE + 3 * 612 : 0x115309B8 - BASE + 4 * 612])
    set_u16_at(m3_t2_239, 0x002, 254)
    set_u16_at(m3_t2_239, 0x006, 52)
    set_u16_at(m3_t2_239, 0x00A, 52)
    set_u16_at(m3_t2_239, 0x00C, (16 << 8) | 30)
    set_u16_at(m3_t2_239, 0x010, 198)
    set_u16_at(m3_t2_239, 0x014, 38)
    set_u16_at(m3_t2_239, 0x016, (16 << 8) | 30)
    set_u16_at(m3_t2_239, 0x11A, 94); set_u16_at(m3_t2_239, 0x122, 1088); set_u16_at(m3_t2_239, 0x126, 74)
    set_u16_at(m3_t2_239, 0x136, 94); set_u16_at(m3_t2_239, 0x13C, 267);  set_u16_at(m3_t2_239, 0x13E, 266)
    set_u16_at(m3_t2_239, 0x140, 720); set_u16_at(m3_t2_239, 0x142, 300)
    set_u16_at(m3_t2_239, 0x152, 94); set_u16_at(m3_t2_239, 0x15A, 504);  set_u16_at(m3_t2_239, 0x15E, 160)
    new_m3_t2 = clone_expand('M3_T2', 0x115309B8, 5, 612, [m3_t2_43, m3_t2_239])

    # 7) M15_T2 (612B, cnt 4 -> 6)
    m15_t2_43 = bytearray(orig[0x11533724 - BASE : 0x11533724 - BASE + 612])
    set_u16_at(m15_t2_43, 0x000, 406)
    set_u16_at(m15_t2_43, 0x00C, (20 << 8) | 26)
    set_u16_at(m15_t2_43, 0x00E, 28)
    set_u16_at(m15_t2_43, 0x016, (20 << 8) | 26)
    set_u16_at(m15_t2_43, 0x118, 2); set_u16_at(m15_t2_43, 0x120, 1084); set_u16_at(m15_t2_43, 0x124, 160)
    set_u16_at(m15_t2_43, 0x150, 2); set_u16_at(m15_t2_43, 0x158, 504);  set_u16_at(m15_t2_43, 0x15C, 344)

    m15_t2_239 = bytearray(orig[0x11533724 - BASE + 3 * 612 : 0x11533724 - BASE + 4 * 612])
    set_u16_at(m15_t2_239, 0x002, 756)
    set_u16_at(m15_t2_239, 0x006, 158)
    set_u16_at(m15_t2_239, 0x00A, 158)
    set_u16_at(m15_t2_239, 0x00C, (16 << 8) | 30)
    set_u16_at(m15_t2_239, 0x010, 16)
    set_u16_at(m15_t2_239, 0x014, 38)
    set_u16_at(m15_t2_239, 0x016, (16 << 8) | 30)
    set_u16_at(m15_t2_239, 0x11A, 2); set_u16_at(m15_t2_239, 0x122, 1088); set_u16_at(m15_t2_239, 0x126, 74)
    set_u16_at(m15_t2_239, 0x152, 2); set_u16_at(m15_t2_239, 0x15A, 504);  set_u16_at(m15_t2_239, 0x15E, 160)
    new_m15_t2 = clone_expand('M15_T2', 0x11533724, 4, 612, [m15_t2_43, m15_t2_239])

    # 8) M0/M3/M15 T3
    m0_t3_e0  = orig[0x1153457C - BASE : 0x1153457C - BASE + 32]
    m3_t3_e0  = orig[0x1153461C - BASE : 0x1153461C - BASE + 32]
    m15_t3_e0 = orig[0x1153487C - BASE : 0x1153487C - BASE + 32]
    new_m0_t3  = clone_expand('M0_T3',  0x1153457C, 4, 32, [m0_t3_e0] * 2)
    new_m3_t3  = clone_expand('M3_T3',  0x1153461C, 5, 32, [m3_t3_e0] * 2)
    new_m15_t3 = clone_expand('M15_T3', 0x1153487C, 3, 32, [m15_t3_e0] * 3)

    # 9) M0 & M3 T4
    m0_t4_ptr, m0_t4_cnt = unpack_from('<2I', orig, 0x1152EA1C - BASE + 0 * 8)
    m3_t4_ptr, m3_t4_cnt = unpack_from('<2I', orig, 0x1152EA1C - BASE + 3 * 8)
    assert m0_t4_cnt == 5 and m3_t4_cnt == 6
    new_m0_t4 = clone_expand('M0_T4', m0_t4_ptr, 5, 8, [orig[m0_t4_ptr - BASE : m0_t4_ptr - BASE + 8]])
    new_m3_t4 = clone_expand('M3_T4', m3_t4_ptr, 6, 8, [orig[m3_t4_ptr - BASE : m3_t4_ptr - BASE + 8]])

    # 10) Twin router 0x100F9C16 tables: PDAF_HW & PDAF_U16
    pdaf_m0_43  = pack('<6I', 346, 1028, 3862, 3032, 1856, 1984)
    pdaf_m0_239 = pack('<6I',  36, 1412, 3916, 3032, 2112, 1216)
    pdaf_m3_43  = pack('<6I',  90,  246,  976,  756,  448,  512)
    pdaf_m3_239 = pack('<6I',  36,  342,  966,  756,  512,  320)
    new_pdaf_m0 = clone_expand('PDAF_M0', 0x11527348, 4, 24, [pdaf_m0_43, pdaf_m0_239])
    new_pdaf_m3 = clone_expand('PDAF_M3', 0x115273A8, 5, 24, [pdaf_m3_43, pdaf_m3_239])

    pu16_m0_ptr, pu16_m0_cnt = unpack_from('<2I', orig, 0x115272C0 - BASE + 0 * 8)
    pu16_m3_ptr, pu16_m3_cnt = unpack_from('<2I', orig, 0x115272C0 - BASE + 3 * 8)
    assert pu16_m0_cnt == 5 and pu16_m3_cnt == 6
    new_pu16_m0 = clone_expand('PDAF_U16_M0', pu16_m0_ptr, 5, 2, [pack('<H', 7951)])
    new_pu16_m3 = clone_expand('PDAF_U16_M3', pu16_m3_ptr, 6, 2, [pack('<H', 7951)])

    desc_updates = [
        (0x1152E764, (0x1152B430, 4), (new_m0_t0,    6)),
        (0x1152E77C, (0x1152BA10, 5), (new_m3_t0,    7)),
        (0x1152E7DC, (0x1152B430, 4), (new_m0_t0,    6)),
        (0x1152E7EC, (0x1152D8E8, 4), (new_m0_t1,    6)),
        (0x1152E804, (0x1152DB38, 5), (new_m3_t1,    7)),
        (0x1152E864, (0x1152D8E8, 4), (new_m0_t1,    6)),
        (0x1152E874, (0x1152FDC4, 4), (new_m0_t2,    6)),
        (0x1152E88C, (0x115309B8, 5), (new_m3_t2,    7)),
        (0x1152E8EC, (0x11533724, 4), (new_m15_t2,   6)),
        (0x1152E8FC, (0x1153457C, 4), (new_m0_t3,    6)),
        (0x1152E914, (0x1153461C, 5), (new_m3_t3,    7)),
        (0x1152E974, (0x1153487C, 3), (new_m15_t3,   6)),
        (0x1152EA1C, (m0_t4_ptr,  5), (new_m0_t4,    6)),
        (0x1152EA34, (m3_t4_ptr,  6), (new_m3_t4,    7)),
        (0x11527238, (0x11527348, 4), (new_pdaf_m0,  6)),
        (0x11527250, (0x115273A8, 5), (new_pdaf_m3,  7)),
        (0x115272C0, (pu16_m0_ptr,5), (new_pu16_m0,  6)),
        (0x115272D8, (pu16_m3_ptr,6), (new_pu16_m3,  7)),
    ]
    for dva, exp_old, (new_ptr, new_cnt) in desc_updates:
        assert unpack_from('<2I', orig, dva - BASE) == exp_old, f"Desc mismatch @0x{dva:08x}"
        put_u32(patched, dva, new_ptr)
        put_u32(patched, dva + 4, new_cnt)

    assert orig[0x100F9C16 - BASE : 0x100F9C70 - BASE] == orig[0x100FC57C - BASE : 0x100FC5D6 - BASE]
    assert orig[0x100FC57C - BASE : 0x100FC586 - BASE] == bytes.fromhex('02460846112a0fd2dfe8')
    va_stub_fc57c = cave.alloc_code('stub_fc57c', """
        .syntax unified
        .thumb
        cmp  r1, #2
        beq  do_area2
        cmp  r1, #3
        beq  do_area3
        b    not_custom
    do_area2:
        cmp  r0, #0
        beq  ret_4
        cmp  r0, #15
        beq  ret_4
        cmp  r0, #3
        beq  ret_5
        b    ret_0
    do_area3:
        cmp  r0, #0
        beq  ret_5
        cmp  r0, #15
        beq  ret_5
        cmp  r0, #3
        beq  ret_6
        b    ret_0
    ret_4:
        movs r0, #4
        bx   lr
    ret_5:
        movs r0, #5
        bx   lr
    ret_6:
        movs r0, #6
        bx   lr

    not_custom:
        mov  r2, r0
        mov  r0, r1
        cmp  r2, #17
        bhs  ret_r0
        cmp  r2, #0
        beq  m_0_15
        cmp  r2, #15
        beq  m_0_15
        cmp  r2, #1
        beq  m_1
        cmp  r2, #3
        beq  m_3
        cmp  r2, #16
        beq  m_16
        cmp  r2, #2
        beq  ret_0
        cmp  r2, #7
        beq  ret_0
        cmp  r2, #11
        beq  ret_0
        cmp  r2, #13
        beq  ret_0
        cmp  r2, #14
        beq  ret_0
        cmp  r1, #4
        beq  ret_0
        cmp  r0, #5
        beq  ret_1
        bx   lr
    m_0_15:
        cmp  r1, #8
        beq  ret_2
        cmp  r0, #4
        beq  ret_3
        bx   lr
    m_1:
        cmp  r0, #1
        beq  ret_0
        bx   lr
    m_3:
        cmp  r1, #8
        beq  ret_2
        cmp  r1, #4
        beq  ret_3
        cmp  r0, #5
        beq  ret_4
        bx   lr
    m_16:
        cmp  r0, #1
        bne  ret_0
        bx   lr
    ret_0:
        movs r0, #0
        bx   lr
    ret_1:
        movs r0, #1
        bx   lr
    ret_2:
        movs r0, #2
        bx   lr
    ret_3:
        movs r0, #3
    ret_r0:
        bx   lr
    """)
    hook_fc57c = make_abs_jump_ip(va_stub_fc57c)
    install_hook('stub_fc57c', 0x100FC57C, hook_fc57c)
    install_hook('stub_f9c16', 0x100F9C16, hook_fc57c)

    # =========================================================================
    # I. EXHAUSTIVE AUTOMATED INVARIANT, BOUNDS, COLLISION & PROTECTED-REGION AUDIT
    # =========================================================================
    check_hook_mid_collisions(orig, hook_registry)

    def sim_router(mode: int, area: int) -> int:
        if area == 2:
            return 4 if mode in (0, 15) else (5 if mode == 3 else 0)
        if area == 3:
            return 5 if mode in (0, 15) else (6 if mode == 3 else 0)
        if mode >= 17: return area
        if mode in (0, 15): return 2 if area == 8 else (3 if area == 4 else area)
        if mode == 1: return 0 if area == 1 else area
        if mode == 3: return 2 if area == 8 else (3 if area == 4 else (4 if area == 5 else area))
        if mode == 16: return 1 if area == 1 else 0
        if mode in (2, 7, 11, 13, 14): return 0
        return 0 if area == 4 else (1 if area == 5 else area)

    all_desc_tables = [
        ("T0",       0x1152E764, 376),
        ("T1",       0x1152E7EC, 148),
        ("T2",       0x1152E874, 612),
        ("T3",       0x1152E8FC,  32),
        ("T4",       0x1152EA1C,   8),
        ("PDAF_HW",  0x11527238,  24),
        ("PDAF_U16", 0x115272C0,   2),
    ]
    for mode in range(17):
        for area in (0, 1, 2, 3, 4, 8):
            idx = sim_router(mode, area)
            for tname, tva, esz in all_desc_tables:
                ptr, cnt = unpack_from('<2I', patched, tva - BASE + mode * 8)
                if cnt > 0:
                    assert BASE <= ptr < BASE + len(patched), f"{tname} m{mode} bad ptr"
                    if area in (0, 2, 3):
                        assert idx < cnt, f"{tname} m{mode} area {area}: idx={idx} >= cnt={cnt}!"
                if area in (0, 1, 4, 8):
                    optr, ocnt = unpack_from('<2I', orig, tva - BASE + mode * 8)
                    if ocnt > 0 and idx < ocnt:
                        assert patched[ptr - BASE + idx * esz : ptr - BASE + (idx + 1) * esz] == \
                               orig[optr - BASE + idx * esz : optr - BASE + (idx + 1) * esz], \
                               f"Stock regression in {tname} m{mode} area {area}!"

    # Hardware arithmetic invariants for 4:3 [4] & 2.39:1 [5]
    h, y, w, x = unpack_from('<4H', patched, new_m0_t0 - BASE + 4 * 376)
    hb = unpack_from('<H', patched, new_m0_t1 - BASE + 4 * 148 + 0x7C)[0]
    assert (h, y, w, x) == (4040, 0, 5424, 320) and x + w + x == 6064 and w + hb == 6499

    h, y, w, x = unpack_from('<4H', patched, new_m0_t0 - BASE + 5 * 376)
    h1 = unpack_from('<H', patched, new_m0_t1 - BASE + 5 * 148 + 0x16)[0]
    h4 = unpack_from('<H', patched, new_m0_t1 - BASE + 5 * 148 + 0x6C)[0]
    hb = unpack_from('<H', patched, new_m0_t1 - BASE + 5 * 148 + 0x7C)[0]
    assert (h, y, w, x) == (2568, 736, 6064, 0) and y + h + y == 4040 and h1 == 2568 and h4 * 4 == 2568 and w + hb == 6499

    x0, y0, _, ch0, _, _, g1 = unpack_from('<7H', patched, new_m0_t2 - BASE + 5 * 612)
    x1, y1, cw1, ch1, _ = unpack_from('<5H', patched, new_m0_t2 - BASE + 5 * 612 + 0x0E)
    bx, by, bw, bh, bg = unpack_from('<5H', patched, new_m0_t2 - BASE + 5 * 612 + 0x18)
    assert y0 >= y and y0 + (g1 >> 8) * ch0 <= y + h
    assert y1 + (g1 >> 8) * ch1 <= h4
    assert by + (bg >> 8) * bh <= h4

    m3_x0, m3_y0, _, m3_ch0, _, _, m3_g1 = unpack_from('<7H', patched, new_m3_t2 - BASE + 6 * 612)
    m3_x1, m3_y1, _, m3_ch1, _ = unpack_from('<5H', patched, new_m3_t2 - BASE + 6 * 612 + 0x0E)
    assert m3_y0 + (m3_g1 >> 8) * m3_ch0 <= 1342
    assert m3_y1 + (m3_g1 >> 8) * m3_ch1 <= 1006

    for idx_m0, idx_m3 in [(4, 5), (5, 6)]:
        p0 = unpack_from('<6I', patched, new_pdaf_m0 - BASE + idx_m0 * 24)
        p3 = unpack_from('<6I', patched, new_pdaf_m3 - BASE + idx_m3 * 24)
        assert p0[0] + p0[2] + p0[4] == 6064 and 2 * p0[1] + p0[5] == 4040
        assert p3[0] + p3[2] + p3[4] == 1514 and 2 * p3[1] + p3[5] == 1004

    _, _, bc, br, bmx, bmy = unpack_from('<HHBBHH', patched, va_impu_bands - BASE + 16 * 10)
    assert bc * 24 + 2 * bmx == 1516 and br * 24 + 2 * bmy == 644

    # Verify all 7 v2 bug fixes explicitly in output bytes
    assert patched[0x10072B61 - BASE] == 0x04, "v2 Bug #1 fix missing!"
    assert patched[0x100B2CC9 - BASE] == 0x19, "v2 Bug #7 fix missing!"
    assert unpack_from('<3I', patched, 0x115287E0 - BASE + 2 * 12) == (998912, 499712, 250368), "v2 Bug #3 fix missing!"
    assert unpack_from('<8I', patched, 0x11F873E0 - BASE + 2 * 32) == (1514, 1006, 44, 0, 1336, 1000, 1336, 1000), "v2 Bug #4a fix missing!"
    assert unpack_from('<8I', patched, 0x11F873E0 - BASE + 5 * 32) == (1514, 1006, 0, 94, 1508, 628, 1508, 628), "v2 Bug #4b fix missing!"
    assert patched[0x100C7256 - BASE : 0x100C7258 - BASE] == bytes.fromhex('0325'), "v2 Bug #4c fix missing!"
    assert patched[0x100E5392 - BASE : 0x100E5394 - BASE] == bytes.fromhex('00bf'), "v2 Bug #5a fix missing!"
    assert patched[0x100E539A - BASE : 0x100E539C - BASE] == bytes.fromhex('00bf'), "v2 Bug #5b fix missing!"
    assert patched[0x101A7B38 - BASE + 3] == 0x16, "v2 Bug #6a fix missing!"
    assert patched[0x101DD14A - BASE + 3] == 0x10, "v2 Bug #6b fix missing!"

    # Verify all v3 fixes explicitly in output bytes
    assert patched[0x1006E3E7 - BASE] == 0x04, "v3 Fix #3 (0x1006E3E7) missing!"
    assert patched[0x10311E68 - BASE : 0x10311E6A - BASE] == bytes.fromhex('f3d8'), "v3 Fix #7 (0x10311E68) missing!"
    assert unpack_from('<3I', patched, 0x11528840 - BASE + 2 * 12) == (1382400, 691200, 345600), "v3 Prev2 Q1 DMA missing!"
    assert [unpack_from('<2H', patched, 0x1152A044 - BASE + i * 4) for i in range(5)] == [
        (640, 424), (640, 360), (640, 268), (640, 480), (480, 480)
    ], "0x1152A044 Preview 1 table mismatch!"
    assert [unpack_from('<2H', patched, 0x1152A058 - BASE + i * 4) for i in range(5)] == [
        (1620, 1080), (1920, 1080), (1920, 800), (1440, 1080), (1080, 1080)
    ], "0x1152A058 Preview 2 table mismatch!"
    assert unpack_from('<2H', patched, 0x114C78B8 - BASE + 4) == (3786, 3694), "v3 Lens R1 mismatch!"
    assert unpack_from('<2H', patched, 0x114C78CA - BASE + 4) == (3786, 3694), "v3 Lens R2 mismatch!"
    assert unpack_from('<2H', patched, 0x114C78DC - BASE + 4) == (2454, 1575), "v3 Lens H1 mismatch!"
    assert unpack_from('<2H', patched, 0x114C78EE - BASE + 4) == (2454, 1575), "v3 Lens H2 mismatch!"

    # Protected regions 0-byte diff check (note: 0x1023AD10..0x1023AD1E is intentionally updated in v4 for Movie-only N-Log!)
    for pname, a, b in [
        ("Bootloader 0x0000..0xFFFF",       0x00000000, 0x00010000),
        ("Pre-N-Log 0x1023AD00..0x1023AD10",0x1023AD00 - BASE, 0x1023AD10 - BASE),
        ("Post-N-Log 0x1023AD3C..0x1023AD60",0x1023AD3C - BASE, 0x1023AD60 - BASE),
        ("4K Bitrate 0x1065F000..0x10665000", 0x1065F000 - BASE, 0x10665000 - BASE),
        ("29:59 0x10268000..0x10269000",    0x10268000 - BASE, 0x10269000 - BASE),
    ]:
        assert patched[a:b] == orig[a:b], f"Protected region modified: {pname}!"
    print(f"[OK] ALL 17-mode x 7-table bounds, 7 v2 + 9 v3 + v4 Movie-only N-Log, hardware invariants & protected regions PASSED! Cave used: {cave.cur - CAVE_VA} bytes (0x{CAVE_VA:08x}..0x{cave.cur:08x})")

    # =========================================================================
    # J. Recalculate trailing CRC-16/XMODEM & write verified EG162080.BIN
    # =========================================================================
    crc = crc16_xmodem(bytes(patched[:-2]))
    patched[-2:] = pack('>H', crc)
    assert crc16_xmodem(bytes(patched)) == 0, "Final CRC16/XMODEM residue != 0!"
    assert len(patched) == len(orig)

    return bytes(patched)
