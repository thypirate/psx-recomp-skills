"""Made-up archive and module for cd_wad.py. No disc files needed."""
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WAD = Path(__file__).resolve().parents[1] / "skills/neversoft-engine/scripts/cd_wad.py"
BASE = 0x80000000 + (0x12 << 16)  # made up
END = 0xFFFFFFFF


def archive(root, members):
    hed, wad = b"", b""
    for name, data in members:
        raw = name.encode() + b"\0"
        hed += raw + b"\0" * (-len(raw) % 4) + struct.pack("<II", len(wad), len(data))
        wad += data
    (root / "CD.HED").write_bytes(hed + b"\xff")
    (root / "CD.WAD").write_bytes(wad)
    return root / "CD.HED", root / "CD.WAD"


def words(*w):
    return struct.pack(f"<{len(w)}I", *w)


# word 0: pointer to 8; word 1: lui v0,hi; word 2: addiu v0,v0,lo of 0x9000; word 3: jal 8
IMAGE = words(8, 15 << 26 | 2 << 16 | 1, 9 << 26 | 2 << 21 | 2 << 16 | 0x9000, 3 << 26 | 2)
REL = words(0, 4 | 1, 0x9000, 8 | 2, 12 | 3, END)


class CdWadTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def run_tool(self, members, *args):
        hed, wad = archive(self.root, members)
        return subprocess.run([sys.executable, "-I", WAD, hed, wad, *args], capture_output=True, text=True)

    def test_list_and_extract(self):
        members = [("a.bin", b"one"), ("long_name.trg", b"three")]
        r = self.run_tool(members)
        self.assertEqual(r.returncode, 0, r)
        self.assertIn("2 members", r.stdout)
        out = self.root / "out"
        self.assertEqual(self.run_tool(members, "--extract", out, "--ext", "trg").returncode, 0)
        self.assertEqual([p.name for p in out.iterdir()], ["long_name.trg"])
        self.assertEqual((out / "long_name.trg").read_bytes(), b"three")
        r = self.run_tool(members, "--extract", out)
        self.assertEqual(r.returncode, 1, r)
        self.assertFalse((out / "a.bin").exists())

    def test_relocate_all_kinds(self):
        out = self.root / "mod.img"
        r = self.run_tool([("mod.bin", IMAGE), ("mod.rel", REL)], "--module", "mod", "--base", hex(BASE), "--out", out)
        self.assertEqual(r.returncode, 0, r)
        w = struct.unpack("<4I", out.read_bytes())
        self.assertEqual(w[0], BASE + 8)
        self.assertEqual(w[1] & 0xFFFF, 0x8013)  # the low half (0x9000) is negative, so the high half is one more
        self.assertEqual(w[2] & 0xFFFF, 0x9000)
        self.assertEqual((w[3] & (1 << 26) - 1) << 2 | 0x80000000, BASE + 8)

    def test_bad_data_is_refused(self):
        cases = [("site past image", words(16, END)), ("no end word", words(0)), ("missing addend", words(4 | 1)),
                 ("data after end", words(END, 0)), ("high half on a jump", words(12 | 1, 0, END)),
                 ("jump kind on a lui", words(4 | 3, END))]
        for name, rel in cases:
            with self.subTest(name):
                r = self.run_tool([("mod.bin", IMAGE), ("mod.rel", rel)], "--module", "mod")
                self.assertEqual(r.returncode, 1, r)
                self.assertNotIn("Traceback", r.stderr)
        for bad in ("../up.bin", "a/b.bin", ".hidden"):
            with self.subTest(bad):
                r = self.run_tool([(bad, b"x")], "--extract", self.root / "out")
                self.assertEqual(r.returncode, 1, r)


if __name__ == "__main__":
    unittest.main()
