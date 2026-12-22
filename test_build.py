"""Run with python -m unittest. Local image tests use opt-in environment variables."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from build import build
from core.cinema import _records


class BuildTests(unittest.TestCase):
    def test_reject_wrong_input(self):
        for data in (b'', bytes(33502842)):
            with self.assertRaises(ValueError):
                build(data)

    def test_cinema_slots(self):
        slots = sorted(_records())
        self.assertEqual(sorted(len(r) for _, r in slots), [8] + [28]*6)
        for (start, data), (end, _) in zip(slots, slots[1:]):
            self.assertLessEqual(start + len(data), end)

    def test_no_overwrite(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'existing.bin'
            path.write_bytes(b'keep')
            p = subprocess.run([sys.executable, str(Path(__file__).with_name('build.py')),
                                '--input', path, '--output', path], capture_output=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn(b'overwrite', p.stderr)
            self.assertEqual(path.read_bytes(), b'keep')

    @unittest.skipUnless(os.getenv('Z6_V5'), 'set Z6_V5 to a local V5 MAIN')
    def test_core_isolation(self):
        src = Path(os.environ['Z6_V5']).read_bytes()
        core = build(src)
        restored = bytearray(core)
        for pos, data in _records():
            self.assertEqual(core[pos:pos+len(data)], data)
            restored[pos:pos+len(data)] = src[pos:pos+len(data)]
        self.assertEqual(restored[:-2], src[:-2], 'Unexpected change outside cinema grids')

    @unittest.skipUnless(all(os.getenv(k) for k in ('Z6_V5', 'Z6_RC11', 'LLVM_BIN')),
                         'set Z6_V5, Z6_RC11 and LLVM_BIN')
    def test_lens_equals_reference(self):
        src = Path(os.environ['Z6_V5']).read_bytes()
        image = build(src, 'ttartisan-85', Path(os.environ['LLVM_BIN']))
        self.assertTrue(image == Path(os.environ['Z6_RC11']).read_bytes())
