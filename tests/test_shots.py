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

# Starts one task and then another next to the one that runs, and looks at what the page says of them.
SEVERAL = """const need = (ok, what) => { if (!ok) throw new Error(what) }
const until = async (ok, what) => { for (let i = 0; !ok(); i++) { need(i < 200, `never: ${what}`); await new Promise(done => setTimeout(done, 100)) } }
const text = at => document.querySelector(at).textContent
let asked = ''
window.confirm = q => { asked = q; return true }
need(text('#main').includes('You can run this one next to it.'), 'it does not say that it can run next to another')
$('run-one-keys').click()
need(asked.includes('next to \u201cSearch\u201d') && asked.includes('2 tasks at once'), `it asked ${asked}`)
need($('run-one-keys').textContent === 'Starting\u2026' && text('#side .line[aria-current] .kind') === 'Starting', 'it does not say that it starts')
await until(() => $('pause-one-keys'), 'the second one runs')
need(text('#main').includes('Runs next to') && $('beside-two-search'), 'it does not say what it runs next to')
need(/^Working on Search, for .*, and Keys, for/.test(text('#now')), `the top says ${text('#now')}`)
location.hash = '#'
await until(() => $('group-running'), 'the panel for both')
const pauses = () => [...document.querySelectorAll('#main .running button')].map(b => b.ariaLabel).join()
need(pauses() === 'Pause: Search,Pause: Keys', `the buttons are ${pauses()}`)
need(document.querySelectorAll('#main .running .facts').length === 2, 'not each one has its facts')
need(text('#menu-queue .green').startsWith('2'), 'the menu does not count them')
const group = [...document.querySelectorAll('#main ol a')].at(-1)
location.hash = group.getAttribute('href')
await until(() => document.querySelector('#main .lead .act'), 'the third one is open')
document.querySelector('#main .lead .act').click()
need(asked.includes('next to 2 other tasks') && asked.includes('3 tasks at once'), `it asked ${asked}`)
await until(() => $('now-tasks'), 'the third one runs')
need(text('#now').startsWith('Working on 3 tasks'), `the top says ${text('#now')}`)
$('now-tasks').click()
await until(() => document.activeElement.id === 'group-running', 'the way to all three')
need(document.querySelectorAll('#main .running').length === 3, 'not all three are in the queue')
$('pause-one-keys').focus()
$('pause-one-keys').click()
await until(() => $('pause-one-keys').textContent === 'Don\u2019t pause' || !$('pause-one-keys'), 'it pauses')
need(document.activeElement.id === 'pause-one-keys', `the focus went to ${document.activeElement.id}`)"""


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

    def test_several_tasks_run_next_to_each_other(self):
        code, said, count = self.shoot("#queue/one-keys", "--look", "dark", "--js", SEVERAL)
        self.assertEqual((code, count), (0, 1), said)

    def test_it_says_what_is_wrong(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "x.html"
            file.write_text("<!doctype html><meta name=viewport content=width=device-width><div id=wide style='width:900px'>x</div><p id=p></p>")
            code, said, count = self.shoot("--file", str(file), "--look", "phone", "--js", "confirm('Sure?') && $('p').remove(); $('p').click()")
        self.assertEqual((code, count), (1, 1), said)
        self.assertIn("TypeError", said)  # the question was answered with yes, so it is gone
        self.assertIn("sticks out of the screen: div#wide", said)
