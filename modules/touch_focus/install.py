"""Install only into the fixed Z6 V5 photo page and shutter sites."""
from binascii import crc_hqx
from struct import pack, unpack_from

from core.cinema import BASE

TABLE = 0x11eae51c - BASE + (0xc1829b24 - 0xc1819748)
PHOTO = (0, 0, 0x1030f7bd, 0x1030f82b, 0x1030f923, 0x1030fd03, 0x1030ffc9, 0x1030fded, 0)
ENTRY = 0x11fb0000 - BASE
SHUTTER = 0x11fb3800 - BASE
SITES = (
    (0x100906ba - BASE, bytes.fromhex('41f20600cbf0fefbc0b2'), bytes.fromhex('00bf'), 0),
    (0x10060e48 - BASE, bytes.fromhex('41f207000ff1a7fa'), b'', 64),
)


def install(source, entry, display, shutter):
    if len(source) != 33502842 or crc_hqx(source, 0) or unpack_from('<9I', source, TABLE) != PHOTO:
        raise ValueError('Unexpected photo page')
    out = bytearray(source)
    for pos, capacity, payload in ((ENTRY, 1024, entry), (ENTRY+1024, 12288, display),
                                   (SHUTTER, 2048, shutter)):
        if not 0 < len(payload) <= capacity or any(source[pos:pos+capacity]):
            raise ValueError(f'Invalid payload or occupied region at {BASE+pos:#x}')
        out[pos:pos+len(payload)] = payload
    out[TABLE+12:TABLE+16] = pack('<I', BASE+ENTRY+1)
    for pos, original, pad, offset in SITES:
        if source[pos:pos+len(original)] != original:
            raise ValueError(f'Unexpected shutter site at {BASE+pos:#x}')
        out[pos:pos+len(original)] = pad + bytes.fromhex('dff800f0') + pack('<I', BASE+SHUTTER+offset+1)
    out[-2:] = pack('>H', crc_hqx(memoryview(out)[:-2], 0))
    return bytes(out)
