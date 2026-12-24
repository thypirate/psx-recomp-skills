"""Synthetic archives and packed streams. No disc files needed."""
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / "skills"
FOG = SKILLS / "eidetic-engine/scripts/sf_archives.py"
UNPACK = SKILLS / "team-soho-engine/scripts/pc_unpack.py"


def pack(path, *names):
    buf = bytearray(2048 * (1 + len(names)))
    struct.pack_into("<I", buf, 4, 1 + len(names))
    for i, name in enumerate(names):
        struct.pack_into("<20sII", buf, 16 + 28 * i, name, i + 1, 1)
        buf[(i + 1) * 2048] = i + 1
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(buf)
    return path


def invoke(script, *args):
    return subprocess.run([sys.executable, "-I", script, *args], capture_output=True, text=True)


class EngineToolsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "out"

    def test_extract_unique_then_preserve_existing(self):
        src = pack(self.root / "one.fog", b"A", b"B")
        args = (FOG, "fog", src, "--extract", self.out)
        self.assertEqual(invoke(*args).returncode, 0)
        self.assertEqual((self.out / "one/B").read_bytes()[0], 2)
        (self.out / "one/A").write_bytes(b"keep")
        self.assertEqual(invoke(*args).returncode, 1)
        self.assertEqual((self.out / "one/A").read_bytes(), b"keep")

    def test_preflight_names_and_pack_stems_before_writing(self):
        first = pack(self.root / "first.fog", b"one")
        for stem, names in [("two", [b"A", b"a"]), ("two", [b"B", b"B"]), ("FIRST", [b"two"])]:
            with self.subTest(stem=stem, names=names):
                second = pack(self.root / "other" / (stem + ".fog"), *names)
                result = invoke(FOG, "fog", first, second, "--extract", self.out)
                self.assertEqual(result.returncode, 1, result)
                self.assertFalse(self.out.exists())

    def test_lz_overlapping_match(self):
        src = self.root / "input"
        # One literal, a three-byte copy from distance one and a terminator.
        src.write_bytes(struct.pack("<I", 4) + b"\x60A\0\0\xff\xff")
        self.assertEqual(invoke(UNPACK, src, self.out).returncode, 0)
        self.assertEqual(self.out.read_bytes(), b"AAAA")

    def test_bad_streams_fail_cleanly(self):
        src = self.root / "input"
        for data, args in [(b"PS-X EXE", ["--exe"]), (struct.pack("<I", 1) + b"\0A", ["--sector", "5"]),
                           (struct.pack("<I", 2) + b"\x60A\0\0\xff\xff", []),
                           (struct.pack("<I", 1) + b"\x20AB\xff\xff", [])]:
            with self.subTest(args=args, size=len(data)):
                src.write_bytes(data)
                result = invoke(UNPACK, src, self.out, *args)
                self.assertEqual(result.returncode, 2, result)
                self.assertNotIn("Traceback", result.stderr)
                self.assertFalse(self.out.exists())
