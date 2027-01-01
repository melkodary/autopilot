"""The page in a real browser, through the script that takes the screenshots."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from base import ROOT
from shots import SCREENS, find_browser


@unittest.skipUnless(find_browser(), "needs a browser")
class Shots(unittest.TestCase):
    def shoot(self, *args):
        """Its exit code, what it said, and how many screenshots there are."""
        with tempfile.TemporaryDirectory() as folder:
            p = subprocess.run([sys.executable, ROOT / "tests/shots.py", "--to", folder, *args], capture_output=True, text=True)
            return p.returncode, p.stdout + p.stderr, len(list(Path(folder).glob("*.png")))

    def test_nothing_goes_wrong_on_any_screen(self):
        code, said, count = self.shoot("--look", "phone")
        self.assertEqual((code, count), (0, len(SCREENS)), said)

    def test_it_says_what_is_wrong(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "x.html"
            file.write_text("<!doctype html><meta name=viewport content=width=device-width><div id=wide style='width:900px'>x</div><p id=p></p>")
            code, said, count = self.shoot("--file", str(file), "--look", "phone", "--js", "confirm('Sure?') && $('p').remove(); $('p').click()")
        self.assertEqual((code, count), (1, 1), said)
        self.assertIn("TypeError", said)  # the question was answered with yes, so it is gone
        self.assertIn("sticks out of the screen: div#wide", said)
