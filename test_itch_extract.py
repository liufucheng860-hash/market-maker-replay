"""Binary message fixture for the optional Nasdaq extractor."""
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest


def u(value, width):
    return value.to_bytes(width, "big")


def msg(kind, ts, payload, locate=7):
    b = kind + u(locate, 2) + b"\0\0" + u(ts, 6) + payload
    return u(len(b), 2) + b


@unittest.skipUnless(shutil.which("g++"), "optional ITCH extractor needs g++")
class ItchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.bin = Path(cls.tmp.name) / "itch_extract"
        src = Path(__file__).with_name("itch_extract.cpp")
        subprocess.run(["g++", "-std=c++17", "-O2", str(src), "-o", cls.bin], check=True)

    def test_add_exec_replace_cancel_and_cover(self):
        r = msg(b"R", 0, b"AAPL    " + bytes(20))
        def add(id, side, price):
            return msg(b"A", 10, u(id,8)+side+u(100,4)+b"AAPL    "+u(price,4))
        a = add(1, b"B", 10000) + add(2, b"S", 10200)
        e = msg(b"E", 11, u(1,8)+u(25,4)+u(90,8))
        swap = msg(b"U", 12, u(1,8)+u(3,8)+u(40,4)+u(10100,4))
        cancel = msg(b"X", 13, u(3,8)+u(15,4))
        cutoff = msg(b"S", 20_000_000_000, b"M", locate=0)
        done = subprocess.run([self.bin,"20"], input=r+a+e+swap+cancel+cutoff,
                              capture_output=True, check=True)
        lines = [list(map(int, line.split(b","))) for line in done.stdout.splitlines()]
        self.assertEqual([line[1] for line in lines], [1,1,4,3,1,2])
        self.assertEqual([line[8:10] for line in lines[1:]],
                         [[10000,100],[10000,75],[-9999999999,0],[10100,40],[10100,25]])

    def test_short_file_fails_closed(self):
        r = msg(b"R", 0, b"AAPL    " + bytes(20))
        p = subprocess.run([self.bin,"20"], input=r, capture_output=True)
        self.assertNotEqual(p.returncode,0)
        self.assertIn(b"did not cover",p.stderr)
