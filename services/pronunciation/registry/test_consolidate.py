import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import soundfile as sf

import catalog
from verify_masters import verify


class MasterTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "clip.flac"
        sf.write(self.path, np.sin(np.arange(24000) * 0.05), 24000)
        data = self.path.read_bytes()
        self.h = catalog.digest(data)
        self.size = len(data)

    def test_decode(self):
        self.assertEqual(
            verify((self.path, self.h, self.size, 1)), (self.h, self.size, 24000)
        )

    def test_invalid(self):
        for h, n, s in [
            ("0" * 64, self.size, 1),
            (self.h, self.size + 1, 1),
            (self.h, self.size, 2),
        ]:
            with self.assertRaises(ValueError):
                verify((self.path, h, n, s))
