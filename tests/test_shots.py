"""The page in a real browser, through the script that takes the screenshots."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from base import ROOT
from shots import SCREENS, find_browser


# For each screen: the menu's entry that is marked, and the headings of the side's panels. A run and what was done are only there if there are any.
PARTS = """const SIDES = {'': ['menu-home', 'Quick controls|Room to run(|Recently done)?'], queue: ['menu-queue', 'Quick controls|Room to run'],
  'queue/': ['menu-queue', '(This run|)?(Subagents|)?Around it in the queue'], 'decisions/': ['menu-queue', 'Decisions'], nights: ['menu-nights', 'Nights|Room to run'],
  room: ['menu-room', ''], settings: ['menu-settings', 'Where the marks are now'], add: ['menu-queue', 'Where it lands in Next']}
const at = location.hash.slice(1)
const need = (ok, what) => { if (!ok) throw new Error(`${at || 'the overview'}: ${what}`) }
if (at.startsWith('mockup/')) {  // it gets all the room there is
  need(!$('menu').getClientRects().length && !$('side').getClientRects().length, 'the menu or the side takes room')
  need($('mockup').getBoundingClientRect().width === innerWidth, 'the mockup is not as wide as the window')
  return
}
const [marked, side] = SIDES[at] || SIDES[at.split('/')[0] + '/']
const places = [...document.querySelectorAll('#menu > a')].map(a => a.textContent.replace(/[\\d%].*/, '').trim())
need(places.join('|') === 'Overview|Queue|Nights|Room to run|Settings', `the menu has ${places}`)
const open = [...document.querySelectorAll('#menu [aria-current=page]')].map(a => a.id)
need(open.join() === marked, `the menu marks ${open}`)
const heads = [...document.querySelectorAll('#side .head h2')].map(h => h.textContent).join('|')
need(new RegExp(`^(${side.replaceAll('|', '\\\\|')})$`).test(heads), `the side has ${heads}`)
need(document.querySelector('#side .panel'), 'the side is empty')
need(!document.querySelector('.tile, #gear'), 'a tile or the gear is still there')
need($('add-task').nextElementSibling === $('theme'), 'the theme button is not right of "Add a task"')
need(getComputedStyle(document.body).fontFamily.startsWith('Inter'), 'the text is not in Inter')
if (!at) need(/^\\d+ min ago$/.test(document.querySelector('#main .alert .last').textContent), 'a task that needs you does not say since when')"""
# Given a running task, some that need you and some that are next, the whole overview shows in a 1280 by 900 window.
FITS = """const tall = document.documentElement.scrollHeight
if (tall > innerHeight) throw new Error(`the overview is ${tall} px tall`)
for (const part of ['menu', 'main', 'side']) if (!$(part).getBoundingClientRect().width) throw new Error(`no ${part}`)
if (!document.querySelector('#main .running .facts')) throw new Error('the running task has no facts')"""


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

    def test_every_screen_has_its_parts(self):
        """The menu marks where you are, the side holds what belongs to the screen, and the tiles are gone."""
        code, said, count = self.shoot("--look", "tablet", "--js", PARTS)
        self.assertEqual((code, count), (0, len(SCREENS)), said)

    def test_the_overview_fits_a_window(self):
        code, said, count = self.shoot("#", "--look", "dark", "--js", FITS)
        self.assertEqual((code, count), (0, 1), said)

    def test_it_says_what_is_wrong(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "x.html"
            file.write_text("<!doctype html><meta name=viewport content=width=device-width><div id=wide style='width:900px'>x</div><p id=p></p>")
            code, said, count = self.shoot("--file", str(file), "--look", "phone", "--js", "confirm('Sure?') && $('p').remove(); $('p').click()")
        self.assertEqual((code, count), (1, 1), said)
        self.assertIn("TypeError", said)  # the question was answered with yes, so it is gone
        self.assertIn("sticks out of the screen: div#wide", said)
