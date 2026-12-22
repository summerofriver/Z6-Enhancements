"""Z6 C3.80 full V5: apply the cinema joystick fix (photo area slot 3, joystick AF)."""
from binascii import crc_hqx
from struct import pack

BASE = 0x10020000
ROOT = 0x114BAAD8 - BASE
VALIDATOR = 0x10164D04
BOUNDS = ROOT + 4 + 3 * 8
# builds/z6-area-4x3-239-v6/build_z6_area_4x3_239.py, C4c.
GRIDS = {
    0: (692,  870, 5358, 3156,  143,  143, 12, 12, 119, 119, 39, 0, 19, 0),
    1: (272, 1006, 5778, 3018,  285,  308, 12, 12, 261, 284, 21, 0,  7, 0),
    2: (272, 1006, 5778, 3018,  285,  308, 12, 12, 261, 284, 21, 0,  7, 0),
    3: (399,  993, 5652, 3033,  769,  887, 12, 12, 249, 288, 19, 0,  5, 0),
    4: (583, 1103, 5467, 2922, 1643, 1100, 12, 12, 540, 359,  7, 0,  3, 0),
    6: (582, 1103, 5466, 2921,  532,  354, 12, 12, 544, 366,  9, 0,  5, 0),
}


def _records():
    yield BOUNDS, pack('<4h', 561, 976, 5489, 3048)
    for mode, grid in GRIDS.items():
        yield ROOT + 0x4C + (mode * 9 + 3) * 28, pack('<14h', *grid)


def _check_v5(data):
    if len(data) != 33502842 or crc_hqx(data, 0):
        raise ValueError('MAIN length or CRC')
    if data[ROOT:ROOT+4] != pack('<2H', 6048, 4024):
        raise ValueError('unexpected AF grid root')
    pos = 0x1023AD10 - BASE
    if data[pos:pos+14] != bytes.fromhex('2de90e1040f2cd6cc1f2fa1c6047'):
        raise ValueError('missing V5 movie-only N-Log hook')


def apply_cinema(data: bytes) -> bytes:
    """Apply to the verified V5 baseline before composing the wheel."""
    _check_v5(data)
    out = bytearray(data)
    for pos, record in _records():
        if any(data[pos:pos+len(record)]):
            raise ValueError(f'occupied cinema record at {BASE+pos:#x}')
        out[pos:pos+len(record)] = record
    out[-2:] = pack('>H', crc_hqx(memoryview(out)[:-2], 0))
    return bytes(out)
