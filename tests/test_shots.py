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

# What the tests of the next step share.
HELP = """const need = (ok, what) => { if (!ok) throw new Error(what) }
const until = async (ok, what) => { for (let i = 0; !ok(); i++) { need(i < 200, `never: ${what}`); await new Promise(done => setTimeout(done, 100)) } }
const text = at => document.querySelector(at)?.textContent || ''
const to = async (hash, id) => { if (location.hash !== hash) { location.hash = hash; await new Promise(done => addEventListener('hashchange', done, {once: true})) } await until(() => $(id), `${id} at ${hash}`) }
const type = (id, words) => { $(id).value = words; $(id).dispatchEvent(new Event('input', {bubbles: true})) }
let asked = ''
window.confirm = q => { asked = q; return true }
"""
# From a card to the offer and into the queue, with the owner's words, and back by removing it.
ONWARD = HELP + """
need(!text('#main .report').includes('Decisions it made'), 'the report has the decisions too')
type('more-one-menu', 'Keep it on phones')
$('more-one-menu').focus()
$('d-one-menu-1').click()
await until(() => $('other'), 'the first card')
$('other').click()
await until(() => text('#other').includes('To change'), 'the mark')
await to('#decisions/one-menu/2', 'keep')
$('keep').click()
await until(() => $('go-on'), 'the screen after the last card')
need(text('#main').includes('which also puts them in the spec') && $('own-task').getAttribute('href') === '#add/one-menu', `it says ${text('#main')}`)
$('go-on').click()
await until(() => $('queue-next-one-menu'), 'the panel')
need(document.activeElement.id === 'next-one-menu', `the focus is on ${document.activeElement.id}`)
need(text('#queue-next-one-menu') === 'Build this with 1 change' && $('more-one-menu').value === 'Keep it on phones', 'the panel lost something')
$('more-one-menu').focus()
document.dispatchEvent(new Event('visibilitychange'))
await new Promise(done => setTimeout(done, 1500))
need(document.activeElement.id === 'more-one-menu' && $('more-one-menu').value === 'Keep it on phones', 'a refresh took the words or the focus')
const words = 'Build this spec. I approved it by merging it.\\n\\nI want some of what it decided changed. My words win over the file. Where the file still says otherwise, change it too:\\n\\n'
  + '1. It says: At most 20 searches are saved.\\n   I want: Save as many as they like.\\n   I asked: Does it get slow?\\n   The session said: No, it loads them when it opens.\\n\\nAlso: Keep it on phones'
await to('#add', 'f-task')
type('f-task', 'Another one')
await to('#next/one-menu', 'f-task')
need($('f-task').value === words && $('f-name').value === 'Menu build' && $('f-type-build').checked && $('f-sources').value === 'docs/specs/menu.md', `the form has ${$('f-task').value}`)
await to('#add', 'f-task')
need($('f-task').value === 'Another one', 'the other new task is lost')
await to('#queue/one-menu', 'queue-next-one-menu')
$('queue-next-one-menu').click()
$('queue-next-one-menu').click()
await until(() => location.hash === '#queue/one-menu-build' && $('remove-one-menu-build'), 'the new task')
need(text('#main .text') === words, `its text is ${text('#main .text')}`)
await to('#queue/one-menu', 'next-one-menu')
need(text('#main').includes('Queued as Menu build, with 1 change.') && !$('queue-next-one-menu'), 'it is still offered')
await to('#queue/one-menu-build', 'remove-one-menu-build')
$('remove-one-menu-build').click()
await until(() => location.hash === '#queue', 'the queue')
await until(() => $('row-one-menu') && text('#row-one-menu').includes('1 kept, 1 to change'), `the offer is back in the queue: ${text('#row-one-menu')}`)
await to('#queue/one-menu', 'leave-one-menu')
await until(() => $('leave-one-menu').ariaDisabled !== 'true', 'the queue is read again')
$('leave-one-menu').click()
await until(() => $('queue-next-one-menu') && !$('leave-one-menu'), 'it was left and can still be queued')
await to('#queue', 'group-done')
need(!text('#main').includes('Build itMenu'), 'it is still in the group')"""
# The focus after each press on a key, as without a mouse.
KEYS = HELP + """
const order = [...document.querySelectorAll('#main a[href], #main button, #main input, #main textarea, #main summary')].map(e => e.id).filter(Boolean)
const first = order.indexOf('d-one-searches-spec-1')
need(first >= 0 && ['d-one-searches-spec-2', 'd-one-searches-spec-3', 'phase-one-searches-spec-1', 'phase-one-searches-spec-2', 'phase-one-searches-spec-3', 'more-one-searches-spec', 'queue-next-one-searches-spec', 'leave-one-searches-spec']
  .every((id, i) => order[first + 1 + i] === id), `Tab goes ${order}`)
need([...document.querySelectorAll('#main [tabindex]')].every(e => e.tabIndex <= 0), 'something jumps the line')
$('phase-one-searches-spec-2').focus()
$('phase-one-searches-spec-2').click()
need(document.activeElement.id === 'phase-one-searches-spec-2', 'a tick loses the focus')
$('leave-one-searches-spec').focus()
$('leave-one-searches-spec').click()
await until(() => !$('leave-one-searches-spec'), 'it was left')
need(document.activeElement !== document.body, 'the focus is lost')
const ahead = location.hash
document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))
await until(() => location.hash === '#queue', `Escape from ${ahead}`)"""
# The ticks of the phases, and the form for the one that is left.
PHASES = HELP + """
const button = () => text('#queue-next-one-searches-spec')
await until(() => button() === 'Build this, 3 tasks', 'the offer')
need(!$('form-one-searches-spec'), 'several tasks can\\'t be in one form')
for (const n of [1, 3]) $(`phase-one-searches-spec-${n}`).click()
need(button() === 'Build this' && document.activeElement, `the button says ${button()}`)
$('form-one-searches-spec').click()
await until(() => $('f-task'), 'the form')
need($('f-name').value === 'Searches phase 2' && $('f-task').value === 'Build this spec. Phase 2 only: rename and delete. I approved the spec by merging it.', `the form has ${$('f-name').value}: ${$('f-task').value}`)
await to('#queue/one-searches-spec', 'phase-one-searches-spec-2')
need([1, 2, 3].map(n => $(`phase-one-searches-spec-${n}`).checked).join() === 'false,true,false', 'the ticks are lost')
$('phase-one-searches-spec-2').click()
need(button() === 'Tick a phase first' && $('queue-next-one-searches-spec').ariaDisabled === 'true', `the button says ${button()}`)
$('phase-one-searches-spec-1').click()
$('phase-one-searches-spec-3').click()
$('queue-next-one-searches-spec').click()
await until(() => location.hash === '#queue/one-searches-phase-1' && $('remove-one-searches-phase-1'), 'the first of them')
await to('#queue/one-searches-spec', 'next-one-searches-spec')
await until(() => text('#main').includes('Queued as Searches phase 1 and Searches phase 3.'), 'both are named')"""
# A change to the spec in a group, and one to its build: each list takes only its own.
GROUPED = HELP + """
for (const n of [1, 2]) {
  await to(`#decisions/one-group-tags/${n}`, 'other')
  $('other').click()
  await until(() => text('#other').includes('To change'), 'the mark')
}
await to('#decisions/one-group-tags', 'go-on')
need(text('#go-on') === 'Go on to what comes next' && $('change-1').closest('section') !== $('change-2').closest('section'), 'there are no two lists')
$('queue-changes').click()
await until(() => $('f-task'), 'the form of the rest')
need($('f-task').value.includes('Save the order too.') && !$('f-task').value.includes('as many as'), `the rest has ${$('f-task').value}`)
await to('#decisions/one-group-tags', 'own-task')
$('own-task').click()
await until(() => $('f-task')?.value.includes('as many as'), 'the form of the first list')
need(!$('f-task').value.includes('the order too'), 'it has the rest too')
document.querySelector('.fields + .when + .row .act, #f-send').click()
await until(() => location.hash.startsWith('#queue/one-'), 'the task of its own')
await to('#queue/one-group-tags', 'queue-next-one-tags')
await until(() => text('#main').includes('1 change is in'), 'it says what it waits for')
need(text('#main').includes('The build waits until that is merged.') && text('#queue-next-one-tags') === 'Build this', 'the change goes into both')
need($('queue-next-one-links') && text('#main .report').includes('Decisions it made'), 'the other panel or the decisions are gone')"""
# Merging a spec with a change that isn't sent.
MERGES = HELP + """
await to('#decisions/one-maps-spec/1', 'other')
$('other').click()
await until(() => text('#other').includes('To change'), 'the mark')
await to('#queue/one-maps-spec', 'merge-one-maps-spec')
need(text('#main').includes('After that you can queue its build here.'), 'it does not say what comes after')
$('merge-one-maps-spec').click()
need(asked.startsWith('1 change isn\\u2019t sent. Merge without it? It can still go into its build.'), `it asked ${asked}`)
await until(() => $('queue-next-one-maps-spec'), 'the offer')
need(text('#queue-next-one-maps-spec') === 'Build this with 1 change' && location.hash === '#queue/one-maps-spec', 'the change is lost')"""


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

    def onward(self, screen, js):
        code, said, count = self.shoot("--merged", screen, "--look", "dark", "--js", js)
        self.assertEqual((code, count), (0, 1), said)

    def test_a_spec_goes_on_to_its_build_with_the_changes(self):
        self.onward("#queue/one-menu", ONWARD)

    def test_the_offer_works_without_a_mouse(self):
        self.onward("#queue/one-searches-spec", KEYS)

    def test_phases_are_ticked_and_queued(self):
        self.onward("#queue/one-searches-spec", PHASES)

    def test_a_group_has_a_list_for_what_comes_next_and_one_for_the_rest(self):
        self.onward("#queue/one-group-tags", GROUPED)

    def test_a_merge_says_where_changes_can_still_go(self):
        self.onward("#queue/one-maps-spec", MERGES)

    def test_it_says_what_is_wrong(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "x.html"
            file.write_text("<!doctype html><meta name=viewport content=width=device-width><div id=wide style='width:900px'>x</div><p id=p></p>")
            code, said, count = self.shoot("--file", str(file), "--look", "phone", "--js", "confirm('Sure?') && $('p').remove(); $('p').click()")
        self.assertEqual((code, count), (1, 1), said)
        self.assertIn("TypeError", said)  # the question was answered with yes, so it is gone
        self.assertIn("sticks out of the screen: div#wide", said)
