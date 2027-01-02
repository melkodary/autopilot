"""The page in a real browser, through the script that takes the screenshots."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from base import ROOT
from shots import SCREENS, find_browser


# For each screen: the menu's entry that is marked, and the headings of the side's panels. A run and what was done are only there if there are any.
PARTS = """const SIDES = {'': ['menu-home', 'Quick controls|Room to run|Brake(|Recently done)?'], queue: ['menu-queue', 'Search|Subagents at work|Its last five steps|Tell it|Quick controls|Room to run|Brake'],
  'edit/': ['menu-queue', 'Next'], 'queue/': ['menu-queue', '(This group|)?(Tries|)?(This run|)?(Subagents|)?(Session|)?Around it in the queue'], 'decisions/': ['menu-queue', 'Decisions'], ideas: ['menu-ideas', '(Already on their way|)?Where these come from'], nights: ['menu-nights', 'Nights|Room to run|Brake'], sessions: ['menu-sessions', 'Room to run'],
  'session/': ['menu-queue', 'Who worked in it|Open a copy in Claude Code|This task’s other sessions'],
  'used/': ['menu-queue', '(Worth a look|)?(Against similar tasks|)?On this Mac, then'],
  room: ['menu-room', 'When the brake stops a session'], brake: ['menu-room', 'When the brake stops a session'], stats: ['menu-stats', ''], features: ['menu-features', ''], settings: ['menu-settings', 'Where the marks are now'], add: ['menu-queue', 'Where it lands in Next'], ready: ['menu-ready', 'Quick controls|Room to run'], 'ready/': ['menu-ready', 'Ready-made tasks']}
const at = location.pathname.slice(1)
const need = (ok, what) => { if (!ok) throw new Error(`${at || 'the overview'}: ${what}`) }
if (at.startsWith('mockup/')) {  // it gets all the room there is
  need(!$('menu').getClientRects().length && !$('side').getClientRects().length, 'the menu or the side takes room')
  need($('mockup').getBoundingClientRect().width === innerWidth, 'the mockup is not as wide as the window')
  return
}
const [marked, side] = SIDES[at] || SIDES[at.split('/')[0] + '/']
const places = [...document.querySelectorAll('#menu > a')].map(a => a.textContent.replace(/[\\d%].*/, '').trim())
need(places.join('|') === 'Overview|Queue|Ready-made|Ideas|Nights|Statistics|Sessions|Room to run|Features|Limits and defaults', `the menu has ${places}`)
const open = [...document.querySelectorAll('#menu [aria-current=page]')].map(a => a.id)
need(open.join() === marked, `the menu marks ${open}`)
const heads = [...document.querySelectorAll('#side .head h2')].map(h => h.textContent).join('|')
need(new RegExp(`^(${side.replaceAll('|', '\\\\|')})$`).test(heads), `the side has ${heads}`)
need(at === 'stats' || at === 'features' ? !$('side').getClientRects().length : document.querySelector('#side .panel'), 'the side is empty')
need(!document.querySelector('.tile, #gear'), 'a tile or the gear is still there')
need($('add-task').nextElementSibling === $('bell').parentElement && $('bell').parentElement.nextElementSibling === $('theme'), 'the bell and the theme button are not right of "Add a task"')
need(getComputedStyle(document.body).fontFamily.startsWith('Inter'), 'the text is not in Inter')
if (!at) need(/^\\d+ min ago$/.test(document.querySelector('#main .alert .last').textContent), 'a task that needs you does not say since when')"""
# Given a running task, some that need you and some that are next, the whole overview shows in a 1280 by 900 window.
FITS = """const tall = document.documentElement.scrollHeight
if (tall > innerHeight) throw new Error(`the overview is ${tall} px tall`)
for (const part of ['menu', 'main', 'side']) if (!$(part).getBoundingClientRect().width) throw new Error(`no ${part}`)
if (!document.querySelector('#main .running .facts')) throw new Error('the running task has no facts')"""

# What the longer ones below use. `fresh` reads everything again, as the page does every minute.
TOOLS = """const need = (ok, what) => { if (!ok) throw new Error(what) }
const until = async (ok, what) => { for (let i = 0; !ok(); i++) { need(i < 600, `never: ${what}`); await new Promise(done => setTimeout(done, 100)) } }
const text = at => document.querySelector(at)?.textContent || ''
const soon = () => new Promise(done => setTimeout(done, 50))  // what a press changed is there
const reads = {all: 0, open: 0}, plain = window.fetch
window.fetch = async (...what) => { reads.all++; reads.open++; try { return await plain(...what) } finally { reads.open-- } }
const fresh = async () => { const was = reads.all; document.dispatchEvent(new Event('visibilitychange', {bubbles: true})); await until(() => reads.all > was && !reads.open, 'it reads again'); await soon() }
// React sees a value only if it is set as by the browser itself.
const fill = (e, value) => { Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e), 'value').set.call(e, value); e.dispatchEvent(new Event(e.tagName === 'SELECT' ? 'change' : 'input', {bubbles: true})) }
const visit = address => { history.pushState(null, '', address); dispatchEvent(new PopStateEvent('popstate')) }
const kept = async key => (await (await fetch('/api/settings')).json()).find(s => s.key === key).value
const go = async (address, there) => { visit(address); await until(there, `${address} is open`) }
"""

# A row of the overview and of the queue unfolds in place, one at a time, and its buttons work there.
UNFOLDS = TOOLS + """const open = () => [...document.querySelectorAll('[aria-expanded=true]')].map(b => b.id).join()
$('row-one-export').click()
await soon()
need(location.pathname === '/', 'a press on a row goes somewhere')
need(text('#front-one-export').includes('May the export hold e-mail addresses?') && text('#front-one-export').includes('Leave them out.'), 'the question or what it recommends is not there')
$('row-one-export').focus()
await fresh()
need(open() === 'row-one-export' && $('front-one-export') && document.activeElement.id === 'row-one-export', 'it did not stay, or lost the focus')
$('row-one-dark').click()
await soon()
need(open() === 'row-one-dark' && !$('front-one-export'), `unfolded are ${open()}`)
need(text('#front-one-dark').includes('Every screen has a dark mode'), 'it does not say what was built')
await until(() => $('merge-one-dark'), 'the Merge button')
$('go-one-dark').click()
await until(() => text('h1') === 'Dark', 'Open goes to the task')
need($('merge-one-dark') || text('#main').includes('Checking'), 'the task has no Merge')
history.back()
await until(() => $('row-one-dark'), 'back on the overview')
need(open() === 'row-one-dark', 'it folded on the way')
await go('/queue/two-flaky', () => text('h1') === 'Flaky')
document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))
await until(() => $('group-needs'), 'Escape goes to the queue')
need(document.activeElement.id === 'row-two-flaky', `the focus went to ${document.activeElement.id}`)
$('row-two-search').click()
await soon()
need(text('#front-two-search').includes('Search in the titles too.') && $('pause-two-search'), 'the running one does not unfold')
$('row-two-search').click()
await soon()
need(!open(), 'it does not fold')
$('row-one-keys').click()
await soon()
$('remove-one-keys').click()
await until(() => !$('row-one-keys'), 'Remove works on the row')"""

# A task that failed goes on in its session, one whose session is gone starts over, and a question is answered where it is asked.
GOES_ON = TOOLS + """const sent = [], real = window.fetch
window.fetch = (url, options) => { if (options?.method === 'POST') sent.push([new URL(url, location).pathname, options.body]); return real(url, options) }
const off = id => $(id).getAttribute('aria-disabled') === 'true'
const last = path => JSON.parse(sent.findLast(([to]) => to === '/api' + path)?.[1] ?? '{}')
const type = (field, words) => { Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set.call(field, words); field.dispatchEvent(new Event('input', {bubbles: true})) }
$('row-one-stuck').click()
await until(() => $('go-on-one-stuck'), 'the way to go on')
need($('retry-one-stuck'), 'Try again is gone')
$('go-on-one-stuck').click()
await until(() => document.activeElement?.id === 'go-on', 'the panel has the focus')
need($('told').value.includes('Reviewer, was cut off') && $('told').value.includes('2 commits'), `it is told: ${$('told').value}`)
need(text('#main').includes('at API prices') && $('try-1'), 'the price of reading it again or its tries are missing')
type($('told'), '')
await soon()
need(off('now-one-stuck'), 'nothing to say can be sent')
$('way-over').click()
await soon()
need($('told').value === '' && !off('now-one-stuck'), 'starting over needs words')
type($('told'), 'Only the names.')
$('way-same').click()
await soon()
type($('told'), 'Finish it.')
await soon()
$('queue-one-stuck').click()
await until(() => text('#main').includes('In the session of its last run'), 'it says where it goes on')
need(last('/retry').words === 'Finish it.' && last('/retry').session, `sent ${JSON.stringify(last('/retry'))}`)
await go('/queue/two-flaky', () => $('way-same'))
need(off('way-same') && text('#main').includes('have its session any more'), 'it does not say why it starts over')
type($('told'), 'Look at the clock.')
await soon()
$('queue-two-flaky').click()
await until(() => !$('way-over'), 'it is queued')
need(last('/retry').words === 'Look at the clock.' && last('/retry').session === null, `sent ${JSON.stringify(last('/retry'))}`)
await go('/queue', () => $('row-one-export'))
$('row-one-export').click()
await until(() => $('advice-one-export'), 'its advice as a button')
need(!$('retry-one-export')?.classList.contains('act'), 'Try again comes first')
$('reply-one-export').click()
await until(() => document.activeElement?.tagName === 'TEXTAREA', 'the field has the focus')
need(off('send-one-export'), 'an empty answer can be sent')
type($('reply-one-export'), 'Only for admins.')
await soon()
await go('/queue/one-export', () => $('told'))
need($('reply-one-export').value === 'Only for admins.' && $('told').value.includes('Only for admins.'), 'going on now leaves the typed answer out')
$('send-one-export').click()
await until(() => !$('advice-one-export'), 'it was answered')
need(last('/retry').words.includes('May the export hold e-mail addresses?') && last('/retry').words.includes('Only for admins.'), `sent ${last('/retry').words}`)
need(!sent.some(([to]) => to === '/api/run'), 'something started at once')"""

# The rows of Next are dragged and moved by key, also while one is unfolded, on the queue and on the overview.
DRAGS = TOOLS + """const order = () => [...document.querySelectorAll('#tonight > li')].map(li => li.dataset.to).join()
const frame = () => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))
const first = () => document.querySelector('#tonight > li'), middle = e => { const box = e.getBoundingClientRect(); return box.top + box.height / 2 }
async function dragFirstDown() {
  const was = order(), grip = first().querySelector('.grip'), last = document.querySelector('#tonight > li:last-child')
  grip.setPointerCapture = () => {}  // there is no real pointer here
  const point = (type, clientY) => grip.dispatchEvent(new PointerEvent(type, {clientY, button: 0, pointerId: 1, bubbles: true}))
  point('pointerdown', middle(grip))
  await soon()
  point('pointermove', last.getBoundingClientRect().bottom - 2)
  await frame()
  need(first().classList.contains('dragged') && last.classList.contains('drop-after'), 'it does not show where it lands')
  point('pointerup', 0)
  await soon()
  need(order() === was.split(',').reverse().join(), `the order is ${order()}`)
  await fresh()
  need(order() === was.split(',').reverse().join(), 'the new order was not kept')
}
const unfold = () => first().querySelector('.line').click()
unfold()
await soon()
need(first().querySelector('.front') && first().querySelector('.grip').getBoundingClientRect().left < first().querySelector('.line').getBoundingClientRect().left, 'the unfolded row has no handle at its left')
await dragFirstDown()
need(document.querySelector('#tonight > li:last-child .front'), 'it folded while it was dragged')
await dragFirstDown()  // now past the one that is unfolded
const was = order(), grip = first().querySelector('.grip')
grip.focus()
grip.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowDown', bubbles: true, cancelable: true}))
await soon()
need(order() !== was && document.activeElement.id === grip.id, 'the arrow key does not move it')"""

# What was asked for before a change never shows after it, and a change that is refused is taken back.
SLOW = TOOLS + """const order = () => [...document.querySelectorAll('#tonight > li')].map(li => li.dataset.to).join()
const down = () => { const grip = document.querySelector('#tonight > li .grip'); grip.focus(); grip.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowDown', bubbles: true, cancelable: true})) }
const real = window.fetch, was = order(), moved = was.split(',').reverse().join(), seen = new Set()
let held = 0, refuse = false
window.fetch = async (path, ...more) => {
  if (path === '/api/order' && refuse) return new Response('Not in this order.', {status: 409})
  const got = await real(path, ...more)
  if (path !== '/api/queue' || held > 1) return got
  const text = await got.text()  // what the server has now, and it arrives 3 seconds later
  held++
  await new Promise(done => setTimeout(done, 3000))
  return new Response(text, {headers: got.headers})
}
document.dispatchEvent(new Event('visibilitychange', {bubbles: true}))
await until(() => held, 'the slow answer is on its way')
down()
await soon()
need(order() === moved, 'it does not move at once')
const watching = setInterval(() => seen.add(order()), 10)
await new Promise(done => setTimeout(done, 4000))
await fresh()
clearInterval(watching)
need([...seen].join(' ') === moved, `the old order showed again: ${[...seen]}`)
refuse = true
down()
await until(() => text('#main [role=alert], #said').includes('Not in this order.') && order() === moved, 'the refusal takes it back')"""

# With more in line than the page shows at once, the keys never move a row out of sight.
FAR = TOOLS + """const real = window.fetch, sent = []
window.fetch = async (path, ...more) => {
  if (path === '/api/order') { sent.push(path); return new Response('') }
  const got = await real(path, ...more)
  if (path !== '/api/queue') return got
  const q = await got.json(), one = q.tonight.find(t => !t.changes && !t.group)
  q.tonight = Array.from({length: 15}, (_, i) => ({...one, id: `far-${i}`, name: `Far ${i}`}))
  return new Response(JSON.stringify(q), {headers: got.headers})
}
await fresh()
const rows = () => document.querySelectorAll('#tonight > li').length, home = location.pathname === '/', shown = home ? 3 : 10
await until(() => rows() === shown, 'only the first ones show')
const last = $(`move-far-${shown - 1}`)
last.focus()
last.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowDown', bubbles: true, cancelable: true}))
await soon()
need($(last.id) && document.activeElement.id === last.id, 'the row is out of sight, or lost the focus')
need(home ? !sent.length && text('#said').startsWith('The overview shows only the first ones.') : rows() === 15 && text('#said span') === 'Far 9 is now number 11.', `${rows()} rows, and it says ${text('#said')}`)"""

# An answer that the page can't draw takes only the screen away, until there is one that it can. An address that is none is not found.
BROKEN = TOOLS + """const real = window.fetch, error = console.error
let broken = true
console.error = () => {}  // React says what went wrong, which is meant here
window.fetch = async (path, ...more) => {
  const got = await real(path, ...more)
  if (path !== '/api/queue' || !broken) return got
  return new Response(JSON.stringify({...await got.json(), needs: [null]}), {headers: got.headers})
}
await fresh()
await until(() => text('h1') === 'This can\u2019t be shown', 'it says so')
need($('auto') && $('close'), 'the top or the way back is gone')
broken = false
await fresh()
await until(() => text('h1') === 'Queue' && $('group-needs'), 'the queue is back')
await go('/queue/%', () => text('#main').includes('There is nothing at this address.'))
need($('menu-queue'), 'the menu is gone')
console.error = error"""

# The queue may be from just before a task began. Then it is read again with the next look at the program, though that says the same.
BEHIND = TOOLS + """const real = window.fetch
let old = true, queues = 0
window.fetch = async (path, ...more) => {
  const got = await real(path, ...more)
  if (path !== '/api/queue') return got
  const q = await got.json()
  queues++
  return new Response(JSON.stringify(old ? {...q, runs: []} : q), {headers: got.headers})
}
await fresh()
await until(() => !$('group-running'), 'the queue without the running task')
old = false
const was = queues
for (let i = 0; i < 150 && !$('group-running'); i++) await new Promise(done => setTimeout(done, 100))
need($('group-running') && queues > was, 'the running task is not there after 15 seconds')"""

# A step that is unfolded in a session points down, and a line without a time leaves no room for one.
STEP = TOOLS + """await until(() => document.querySelector('#log details'), 'a step')
const one = document.querySelector('#log details')
need([...document.querySelectorAll('#log .took')].every(e => e.textContent), 'there is room for a time that is not there')
one.querySelector('summary').click()
await until(() => one.open && getComputedStyle(one.querySelector('.turn')).rotate === '90deg', 'its arrow turns')"""

# The server is on this Mac, so it is reached without the internet too: a press is sent at once, and never twice.
OFFLINE = TOOLS + """const real = window.fetch, sent = [], at = $('quick-features.wait_until_away')
Object.defineProperty(navigator, 'onLine', {get: () => false})
dispatchEvent(new Event('offline'))
window.fetch = (path, how) => { if (how?.method === 'POST') sent.push(path); return real(path, how) }
at.click()
await until(() => text('#said') === 'Saved.', 'it is saved')
need(sent.length === 1 && await kept('features.wait_until_away') === false, `it sent ${sent}`)
await fresh()
// A lost connection is tried again when reading, and a press isn't.
let lost = 3, asked = 0
window.fetch = (path, how) => how?.method === 'POST' ? (sent.push(path), Promise.reject(new TypeError('Failed to fetch')))
  : path === '/api/usage' ? (asked++, lost-- > 0 ? Promise.reject(new TypeError('Failed to fetch')) : real(path, how)) : real(path, how)
document.dispatchEvent(new Event('visibilitychange', {bubbles: true}))
await until(() => asked === 4, 'it asks until it has an answer')
need(!document.querySelector('.notice.bad'), 'it complained too early')
at.click()
await until(() => text('#said').startsWith('Not saved.') || text('#said').includes('not running') || text('#said').includes('answer'), 'the press that got lost')
await new Promise(done => setTimeout(done, 1000))
need(sent.length === 2 && at.checked === false, `it sent ${sent}`)"""

# A quick control saves at once. One that is changed on the settings screen waits for that.
QUICK = TOOLS + """const at = key => $(`quick-${key}`), away = 'features.wait_until_away', model = 'orchestrator.model'
need(at(away).checked, 'it is not on')
at(away).focus()
at(away).click()
await until(() => text('#said') === 'Saved.', 'it says Saved')
need(await kept(away) === false && !at(away).checked && document.activeElement.id === at(away).id, 'it was not saved')
fill(at(model), 'nothing')  // which the server refuses
await until(() => text('#said').startsWith('Not saved.'), 'the refusal')
need(at(model).value === await kept(model), 'it was not put back')
await go('/queue', () => $('group-needs'))
at(away).focus()
at(away).dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))
await until(() => location.pathname === '/', 'Escape on a switch closes the screen')
await go('/settings', () => $(`t-${model}`))
need(!document.querySelector('#main [type=checkbox]'), 'the settings screen has a switch')
const effort = 'orchestrator.effort', was = $(`t-${effort}`).value
fill($(`t-${effort}`), 'low')
await go('/', () => at(away))
const held = at(effort)
need(held.disabled && held.value === 'low' && held.closest('label').textContent.includes('Changed in the settings, not saved yet'), 'it does not say that it waits')
at(away).click()
await until(() => text('#said') === 'Saved.', 'it says Saved again')
need(await kept(away) === true && await kept(effort) === was, 'more than the one was sent')
await go('/settings', () => $(`t-${effort}`))
need($(`t-${effort}`).value === 'low' && text('.foot').includes('1 change,'), 'the settings screen lost it')
$('discard').click()"""

# The features: a switch saves at once and goes back if it can't, and those of this browser change what the page shows.
FEATURES = TOOLS + """const at = key => $(`f-${key}`), away = 'features.wait_until_away', press = async (key, on) => {
  at(key).click()
  for (let i = 0; i < 600 && await kept(key) !== on; i++) await new Promise(done => setTimeout(done, 100))  // "Saved." may still be there from the last one
  need(await kept(key) === on && at(key).checked === on, `${key} was not saved`)
}
await until(() => at(away), 'the switches')
need(localStorage['feature.explained'] === undefined && !at('explained').checked && document.querySelector('#main .info'), 'the explanations show')
need(document.querySelectorAll('#main [role=switch]').length === 11 && text('#main').includes('next task') && text('#main').includes('this browser'), `it says ${text('#main')}`)
await press(away, false)
const real = window.fetch
window.fetch = async (path, how) => how?.method === 'POST' ? new Response('PermissionError: the folder can’t be written', {status: 500}) : real(path, how)
at(away).click()
await until(() => text('#said') === 'Not saved. PermissionError: the folder can’t be written', 'it says why')
await until(() => !at(away).checked, 'it goes back')
window.fetch = real
at('explained').click()
await soon()
need(localStorage['feature.explained'] === 'on' && !document.querySelector('.info') && text('#main .explained').length > 0, 'the notes are not on the page')
need([...document.querySelectorAll('#main .explained')].every(e => e.getClientRects().length), 'a note does not show')
at('explained').click()
await soon()
need(document.querySelector('#main .info') && !document.querySelector('.explained'), 'the notes stay')
for (const key of ['features.notes', 'features.cost_so_far']) await press(key, false)
at('beside').click()
await go('/', () => $('quick-features.wait_until_away'))
need(!$('quick-features.wait_until_away').checked, 'the quick control is on')
await go('/queue', () => $('row-two-search'))
await until(() => /\\d+ left/.test($('row-two-search').textContent), 'the row knows its run')
need(!$('now-panel') && !$('live-two-search') && !$('row-two-search').textContent.includes('$'), `the queue says ${$('row-two-search').textContent}`)
await go('/queue/two-search', () => $('now-panel'))
await until(() => text('#now-panel').includes('May work'), 'the run is read')
need(!text('#now-panel').includes('Tell it') && !text('#now-panel').includes('Used so far') && !text('#now-panel').includes('before notes'), `the panel says ${text('#now-panel')}`)
need(document.querySelector('#now-panel .amber')?.textContent.includes('Nothing new'), 'no agent is quiet')
await go('/features', () => at('quiet'))
at('quiet').click()
await go('/queue/two-search', () => $('now-panel'))
await until(() => text('#now-panel').includes('May work'), 'the run is read again')
need(!document.querySelector('#now-panel .amber'), 'it still says that an agent is quiet')"""

# The marks of a limit are fields on its card.
MARKS = TOOLS + """const key = 'limits.pause_at_5_hour_percent', field = (k = key) => $(`mark-${k}`)
const type = (words, k) => { field(k).focus(); fill(field(k), words) }
const enter = k => field(k).dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true}))
need(field().value === '85', `it is at ${field().value}`)
type('60')
await fresh()
need(field().value === '60' && document.activeElement === field() && await kept(key) === 85, 'what is typed is lost, or sent before it is left')
field().blur()
await until(() => document.querySelector('#main [role=alert]'), 'the refusal')
need(text('#main .panel [role=alert]').includes('pause at 60%') && document.querySelector('#main .panel').contains(document.querySelector('[role=alert]')), 'the refusal is not under its card')
need(field().value === '85' && await kept(key) === 85, 'the field is not 85 again')
type('')
enter()
await until(() => document.querySelector('[role=alert]')?.textContent.includes('whole number'), 'an empty one is refused')
type('60')
enter()
await until(() => document.querySelector('[role=alert]')?.textContent.includes('pause at 60%'), 'the refusal once more')
type('75', 'limits.stop_at_weekly_percent')
enter('limits.stop_at_weekly_percent')
await until(() => text('#said') === 'Saved.', 'the weekly mark is saved')
need(text('#main [role=alert]').includes('pause at 60%'), 'the refusal went with the mark of another limit')
type('55', 'limits.stop_at_5_hour_percent')
enter('limits.stop_at_5_hour_percent')
await until(() => !document.querySelector('#main [role=alert]'), 'a refusal goes when the other mark is saved')
await go('/', () => $('quick-features.wait_until_away'))
await go('/room', () => field())
type('40')
await go('/', () => $('quick-features.wait_until_away'))
await until(() => text('#said').includes('pause at 40%'), 'a refusal is said after leaving the screen')
await go('/room', () => field())
type('90')
enter()
await until(() => text('#said') === 'Saved.', 'it says Saved')
need(field().value === '90' && await kept(key) === 90 && !document.querySelector('#main [role=alert]'), 'it was not saved')
need(document.querySelector('#main .meter .pause').style.left.includes('90%'), 'the meter does not follow')
const start = 'limits.stop_at_5_hour_percent'
type('65', start)
field().focus()
await until(() => field(start).value === '65' && document.activeElement === field(), 'leaving it for the next field')
await fresh()
need(await kept(start) === 65, 'it was not sent when it was left')"""

# The report is a tab for each part that has something in it.
TABS = TOOLS + """const tabs = () => [...document.querySelectorAll('[role=tab]')].map(t => t.textContent).join('|'), open = () => text('[aria-selected=true]')
need(tabs() === 'Left for you1|Decisions2|What changed2|Checks1 failed, 1 not run|Noticed1|Run details', `the tabs are ${tabs()}`)
need(text('#tab-checks .red') === '1 failed' && text('#tab-checks .amber') === '1 not run', 'Checks does not say it in red and amber')
need(open() === 'Left for you1' && text('#tab-panel') === 'Look at it on your phone.', 'the first one is not open')
$('tab-checks').focus()
$('tab-checks').click()
await soon()
need(open().startsWith('Checks') && document.querySelector('#tab-panel li').textContent.includes('Contrast of the charts'), 'the failed check is not first')
await fresh()
need(open().startsWith('Checks') && document.activeElement.id === 'tab-checks', 'the chosen one did not stay')
$('tab-clock').click()
await soon()
need(text('#tab-panel').includes('Branch') && text('#tab-panel').includes('Why this split'), 'the run details are not all there')
await go('/queue/two-flaky', () => text('h1') === 'Flaky')
need(tabs() === 'Run details', `a part with nothing in it has a tab: ${tabs()}`)"""

# A running task is two tabs: what it does now, and everything about it, each thing said once.
RUNNING = TOOLS + """const tabs = () => [...document.querySelectorAll('[role=tab]')].map(t => t.textContent).join('|')
const names = () => [...document.querySelectorAll('#tab-panel > dl > dt')].map(t => t.textContent)
const row = () => document.querySelector('.now-panel .step')
await until(row, 'the steps')
need(tabs() === 'Now|Details' && text('[aria-selected=true]') === 'Now', `the tabs are ${tabs()}`)
need($('pause-two-search') && !$('pause-two-search').closest('.report') && $('now-whole').closest('#tab-panel'), 'Pause is not above the tabs, or the panel is not in one')
need(getComputedStyle(row()).display === 'flex', 'the report styles its steps')
$('tab-details').focus()
$('tab-details').click()
await soon()
need(!document.querySelector('.now-panel') && document.activeElement.id === 'tab-details', 'Details did not open')
need(['Started', 'Repo', 'Led by', 'Branch', 'Sources'].every(n => names().includes(n)), `it says ${names()}`)
need(new Set(names()).size === names().length && !names().includes('Ran') && !names().includes('State'), `something is said twice: ${names()}`)
await fresh()
need(text('[aria-selected=true]') === 'Details', 'the chosen tab did not stay')
const branch = [...document.querySelectorAll('#tab-panel dd')].find(d => d.textContent.startsWith('worktree-')), real = Date.now, said = text('#tab-panel dd')
getSelection().selectAllChildren(branch)
Date.now = () => real() + 61000
await fresh()
Date.now = real
need(text('#tab-panel dd') !== said && getSelection().toString() === branch.textContent, 'the time that goes by takes the selection')
const asked = () => performance.getEntriesByType('resource').filter(r => r.name.includes('/live?')).length, before = asked()
await new Promise(done => setTimeout(done, 5500))
need(asked() === before, 'it asks what the task does while that is not on the screen')
$('tab-now').click()
await until(() => asked() > before && row(), 'it follows again')"""

# The panel beside the queue: a note is sent, taken back and sent again, another running task is chosen, and one is stopped.
LIVE = TOOLS + """const type = words => { const field = $('note'); Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set.call(field, words); field.dispatchEvent(new Event('input', {bubbles: true})) }
const panel = () => text('#side .now-panel'), row = id => $(`row-${id}`).textContent
window.confirm = () => true
await until(() => panel().includes('Tell it'), 'the panel')
need(panel().includes('Nothing new for 9 min') && panel().includes('about $1.80'), `the panel says ${panel()}`)
need(row('two-search').includes('2 agents at work') && /last step \\d+ s ago/.test(row('two-search')) && /14 min · about \\$1.80 · 3 h 46 left/.test(row('two-search')), `the row says ${row('two-search')}`)
need(!$('live-two-search') && $('send-note').ariaDisabled === 'true', 'one task can be chosen, or nothing can be sent')
type('Look at the cache')
await soon()
$('note').focus()
$('note').dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', metaKey: true, bubbles: true, cancelable: true}))
await until(() => $('untell'), 'the note waits')
need(!$('note') && panel().includes('Look at the cache') && panel().includes('not read yet') && document.activeElement.id === 'untell', 'the note does not take the place of the field')
$('untell').click()
await until(() => $('note'), 'the field is back')
need($('note').value === 'Look at the cache' && document.activeElement.id === 'note', 'the words are not back in the field')
await go('/queue/one-keys', () => $('run-one-keys'))
$('run-one-keys').click()
await until(() => $('pause-one-keys'), 'the second one runs')
await go('/queue', () => $('live-one-keys'))
need($('live-two-search').ariaPressed === 'true' && $('note').value === 'Look at the cache', 'the first one is not shown, or what was typed is gone')
$('live-one-keys').click()
await until(() => text('#side h2') === 'Keys' && $('stop-one-keys'), 'the chosen one')
need($('live-one-keys').ariaPressed === 'true' && $('live-two-search').ariaPressed === 'false', 'its button does not say so')
$('stop-one-keys').focus()
$('stop-one-keys').click()
await until(() => !$('live-one-keys') && $('group-paused'), 'it is paused')
await until(() => text('#side h2') === 'Search', 'the panel shows the other one')
need(row('one-keys').includes('Paused by you'), `its row says ${row('one-keys')}`)"""

# A group is made by ticking, and changed on its own screen: its order, its tasks, who leads it. Then it is taken apart.
GROUPS = TOOLS + """const names = () => [...document.querySelectorAll('#members b')].map(b => b.textContent).join()
const key = (e, key) => e.dispatchEvent(new KeyboardEvent('keydown', {key, bubbles: true, cancelable: true}))
const box = id => $(`tick-${id}`), bar = () => text('#grouping')
$('group-tasks').click()
await soon()
need(document.activeElement.id === 'tick-one-keys' && !document.querySelector('#main .grip') && bar().startsWith('Tick the tasks'), 'the boxes do not take the place of the handles')
key(document.activeElement, 'Escape')
await soon()
need(!$('grouping') && location.pathname === '/queue' && document.activeElement.id === 'group-tasks', 'Escape does not stop it')
$('group-tasks').click()
await soon()
box('two-group-blog').focus()
box('two-group-blog').click()
await soon()
need(box('one-keys').disabled && box('one-keys').closest('li').textContent.includes('this is in one'), 'one of another repo can be ticked, or does not say why')
await fresh()
need(box('two-group-blog').checked && document.activeElement === box('two-group-blog') && bar().includes('one more') && $('make-group').ariaDisabled === 'true', 'the tick did not stay')
box('two-offline').click()
await until(() => bar().includes('Led by'), 'who leads')
need(bar().includes('3 tasks in two') && bar().includes('waits for Dark to be merged') && $('make-group').textContent === 'Add to the group', `the bar says ${bar()}`)
$('make-group').click()
await until(() => names() === 'Blog,Empty,Offline', 'the group opens with all three')
await until(() => text('#side .mind').includes('waits for Dark'), 'its screen warns too')
$('move-two-blog').focus()
key($('move-two-blog'), 'ArrowDown')
await soon()
need(names() === 'Empty,Blog,Offline' && document.activeElement.id === 'move-two-blog', 'the arrow key does not move it')
await until(() => text('h1') === 'Empty, and 2 more', 'the new order is kept')
const grip = $('move-two-offline'), first = document.querySelector('#members > li').getBoundingClientRect()
grip.setPointerCapture = () => {}
for (const [type, clientY] of [['pointerdown', grip.getBoundingClientRect().top + 5], ['pointermove', first.top + 2]]) grip.dispatchEvent(new PointerEvent(type, {clientY, button: 0, pointerId: 1, bubbles: true}))
await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))
grip.dispatchEvent(new PointerEvent('pointerup', {pointerId: 1, bubbles: true}))
await until(() => text('h1') === 'Offline, and 2 more', 'dragging is kept')
$('out-two-offline').click()
await until(() => names() === 'Empty,Blog', 'Take out')
await go('/edit/two-group-blog', () => $('f-send'))
fill($('f-task'), 'Look at them as one.')
fill($('f-model'), 'sonnet')
$('f-send').click()
await until(() => location.pathname === '/queue/two-group-blog' && text('#side').includes('Sonnet, high effort'), 'its own model is saved')
need(text('#main').includes('Look at them as one.'), 'its text is not saved')
await go('/edit/two-group-blog', () => $('f-send'))
need($('f-model').value === 'sonnet', 'the form does not know its model')
fill($('f-model'), '')
$('f-send').click()
await until(() => location.pathname === '/queue/two-group-blog' && text('#side').includes('Opus, high effort'), 'the strongest leads again')
await go('/queue/two-blog', () => $('its-group'))
need(text('h1') === 'Blog' && $('edit-two-blog') && $('remove-two-blog') && !$('run-two-blog') && text('#main').includes('Number 2 of 2'), 'a task in a group has no screen of its own')
$('out-two-blog').click()
await until(() => $('run-two-blog'), 'it is on its own again')
await go('/queue', () => $('row-two-empty') && $('row-two-blog'))
need(!$('row-two-group-blog'), 'one task is still a group')
$('group-tasks').click()
await soon()
box('two-blog').click()
await soon()
box('two-empty').click()
await until(() => bar().includes('the strongest of them'), 'who leads the new one')
need($('make-group').textContent === 'Group 2 tasks' && bar().includes('in the place of '), `the bar says ${bar()}`)
$('make-group').click()
await until(() => document.querySelectorAll('#members > li').length === 2, 'a new group')
$('join').click()
await until(() => $('grouping') && document.activeElement.type === 'checkbox', 'Add another task goes to ticking')
need(document.querySelectorAll('.box:checked').length === 1 && bar().includes('one more'), 'the group is not ticked')"""

# Starts one task and then another next to the one that runs, and looks at what the page says of them.
SEVERAL = TOOLS + """let asked = ''
window.confirm = q => { asked = q; return true }
need(text('#main').includes('You can run this one next to it.'), 'it does not say that it can run next to another')
$('run-one-keys').click()
await soon()
need(asked.includes('next to \u201cSearch\u201d') && asked.includes('2 tasks at once'), `it asked ${asked}`)
need($('run-one-keys').textContent === 'Starting\u2026' && text('#side .line[aria-current] .kind') === 'Starting', 'it does not say that it starts')
await until(() => $('pause-one-keys'), 'the second one runs')
$('tab-details').click()
await soon()
need(text('#main').includes('Runs next to') && $('beside-two-search'), 'it does not say what it runs next to')
need(/^Working on Search, for .*, and Keys, for/.test(text('#now')), `the top says ${text('#now')}`)
visit('/')
await until(() => $('group-running'), 'the panel for both')
const pauses = () => [...document.querySelectorAll('#main .running [id^=pause-]')].map(b => b.ariaLabel).join()
need(pauses() === 'Pause: Search,Pause: Keys', `the buttons are ${pauses()}`)
need(document.querySelectorAll('#main .running .facts').length === 2, 'not each one has its facts')
need(text('#menu-queue .green').startsWith('2'), 'the menu does not count them')
visit([...document.querySelectorAll('#main ol [data-to]')].at(-1).dataset.to)
await until(() => document.querySelector('#main .lead .act'), 'the third one is open')
document.querySelector('#main .lead .act').click()
await soon()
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
HELP = TOOLS + """const to = async (address, id) => { if (location.pathname !== address) { visit(address); await soon() } await until(() => $(id), `${id} at ${address}`) }
const type = (id, words) => fill($(id), words)
let asked = ''
window.confirm = q => { asked = q; return true }
"""
# From a card to the offer and into the queue, with the owner's words, and back by removing it.
ONWARD = HELP + """
need(!$('tab-decisions'), 'the report has the decisions too')
type('more-one-menu', 'Keep it on phones')
$('more-one-menu').focus()
$('d-one-menu-1').click()
await until(() => $('other'), 'the first card')
$('other').click()
await until(() => text('#other').includes('To change'), 'the mark')
await to('/decisions/one-menu/2', 'keep')
$('keep').click()
await until(() => $('go-on'), 'the screen after the last card')
need(text('#main').includes('which also puts them in the spec') && $('own-task').getAttribute('href') === '/add/one-menu', `it says ${text('#main')}`)
$('go-on').click()
await until(() => $('queue-next-one-menu'), 'the panel')
need(document.activeElement.id === 'next-one-menu', `the focus is on ${document.activeElement.id}`)
need(text('#queue-next-one-menu') === 'Build this with 1 change' && $('more-one-menu').value === 'Keep it on phones', 'the panel lost something')
$('more-one-menu').focus()
document.dispatchEvent(new Event('visibilitychange', {bubbles: true}))
await new Promise(done => setTimeout(done, 1500))
need(document.activeElement.id === 'more-one-menu' && $('more-one-menu').value === 'Keep it on phones', 'a refresh took the words or the focus')
const words = 'Build this spec. I approved it by merging it.\\n\\nI want some of what it decided changed. My words win over the file. Where the file still says otherwise, change it too:\\n\\n'
  + '1. It says: At most 20 searches are saved.\\n   I want: Save as many as they like.\\n   I asked: Does it get slow?\\n   The session said: No, it loads them when it opens.\\n\\nAlso: Keep it on phones'
await to('/add', 'f-task')
type('f-task', 'Another one')
await to('/next/one-menu', 'f-task')
need($('f-task').value === words && $('f-name').value === 'Menu build' && $('f-type-build').checked && $('f-sources').value === 'docs/specs/menu.md', `the form has ${$('f-task').value}`)
await to('/add', 'f-task')
need($('f-task').value === 'Another one', 'the other new task is lost')
await to('/queue/one-menu', 'queue-next-one-menu')
$('queue-next-one-menu').click()
await soon()
$('queue-next-one-menu').click()
await until(() => location.pathname === '/queue/one-menu-build' && $('remove-one-menu-build'), 'the new task')
need(text('#main .text') === words, `its text is ${text('#main .text')}`)
await to('/decisions/one-menu/1', 'title')
await until(() => text('#main').includes('In a new task') && document.querySelector('#main a[href="/queue/one-menu-build"]'), 'the card links the new task')
await to('/queue/one-menu', 'next-one-menu')
need(text('#main').includes('Queued as Menu build, with 1 change.') && !$('queue-next-one-menu'), 'it is still offered')
await to('/queue/one-menu-build', 'remove-one-menu-build')
$('remove-one-menu-build').click()
await until(() => location.pathname === '/queue', 'the queue')
await until(() => $('row-one-menu') && text('#row-one-menu').includes('1 kept, 1 to change'), `the offer is back in the queue: ${text('#row-one-menu')}`)
await to('/queue/one-menu', 'leave-one-menu')
await until(() => $('leave-one-menu').ariaDisabled !== 'true', 'the queue is read again')
$('leave-one-menu').click()
await until(() => $('queue-next-one-menu') && !$('leave-one-menu'), 'it was left and can still be queued')
await to('/queue', 'group-done')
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
await soon()
need(document.activeElement.id === 'phase-one-searches-spec-2', 'a tick loses the focus')
$('leave-one-searches-spec').focus()
$('leave-one-searches-spec').click()
await until(() => !$('leave-one-searches-spec'), 'it was left')
need(document.activeElement !== document.body, 'the focus is lost')
const ahead = location.pathname
document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))
await until(() => location.pathname === '/queue', `Escape from ${ahead}`)"""
# What was refused, and what is typed while it is on its way. Then every phase has the change, and an open decision is in none.
ON_ITS_WAY = HELP + """
const real = window.fetch, sent = []
let answer
window.fetch = (at, what) => { if (at !== '/api/next') return real(at, what); sent.push(JSON.parse(what.body)); return new Promise(done => { answer = said => done(new Response(said, {status: 409})) }) }
await to('/decisions/one-searches-spec', 'go-on')
$('go-on').click()
await to('/decisions/one-searches-spec/1', 'other')
$('other').click()
await until(() => text('#other').includes('To change'), 'the mark')
await to('/queue/one-searches-spec', 'more-one-searches-spec')
$('phase-one-searches-spec-2').click()
await soon()
type('more-one-searches-spec', 'first')
$('queue-next-one-searches-spec').click()
await until(() => answer, 'the request')
type('more-one-searches-spec', 'first and second')
answer('It is older here.')
await until(() => text('.next [role=alert]') === 'It is older here.', 'the reason')
need($('more-one-searches-spec').value === 'first and second' && !$('phase-one-searches-spec-2').checked, 'the refusal took the words or the ticks')
need(sent[0].tasks.map(t => t.phase).join() === '1,3' && sent[0].tasks.every(t => t.text.includes('I want: Save as many as they like.') && !t.text.includes('its filters')), `it sent ${JSON.stringify(sent)}`)
window.fetch = async (at, what) => { if (at === '/api/next') type('more-one-searches-spec', 'third'); return real(at, what) }
$('queue-next-one-searches-spec').click()
await until(() => $('remove-one-searches-phase-1'), 'the new task')
need(text('#main .text').includes('Also: first and second'), 'the words are not in it')
await to('/queue/one-searches-phase-3', 'remove-one-searches-phase-3')
$('remove-one-searches-phase-3').click()
await until(() => location.pathname === '/queue', 'the queue')
await to('/queue/one-searches-phase-1', 'remove-one-searches-phase-1')
$('remove-one-searches-phase-1').click()
await until(() => location.pathname === '/queue', 'the queue')
await to('/queue/one-searches-spec', 'more-one-searches-spec')
need($('more-one-searches-spec').value === 'third', `the field has ${$('more-one-searches-spec').value}`)
await to('/queue/one-group-tags', 'leave-one-tags')
$('leave-one-tags').click()
await until(() => document.body.textContent.includes('The rest of the group is still offered.'), 'the rest is offered')
await until(() => $('leave-one-links').ariaDisabled !== 'true' && !$('leave-one-tags'), 'one was left')
$('leave-one-links').click()
await until(() => document.body.textContent.includes('Recently done\u201d now.'), 'both were left')"""
# The ticks of the phases, and the form for the one that is left.
PHASES = HELP + """
const button = () => text('#queue-next-one-searches-spec')
await until(() => button() === 'Build this, 3 tasks', 'the offer')
need(!$('form-one-searches-spec'), 'several tasks can\\'t be in one form')
for (const n of [1, 3]) $(`phase-one-searches-spec-${n}`).click()
await soon()
need(button() === 'Build this' && document.activeElement, `the button says ${button()}`)
$('form-one-searches-spec').click()
await until(() => $('f-task'), 'the form')
need($('f-name').value === 'Searches phase 2' && $('f-task').value === 'Build this spec. Phase 2 only: rename and delete. I approved the spec by merging it.', `the form has ${$('f-name').value}: ${$('f-task').value}`)
await to('/queue/one-searches-spec', 'phase-one-searches-spec-2')
need([1, 2, 3].map(n => $(`phase-one-searches-spec-${n}`).checked).join() === 'false,true,false', 'the ticks are lost')
$('phase-one-searches-spec-2').click()
await soon()
need(button() === 'Tick a phase first' && $('queue-next-one-searches-spec').ariaDisabled === 'true', `the button says ${button()}`)
$('phase-one-searches-spec-1').click()
await soon()
$('phase-one-searches-spec-3').click()
await soon()
$('queue-next-one-searches-spec').click()
await until(() => location.pathname === '/queue/one-searches-phase-1' && $('remove-one-searches-phase-1'), 'the first of them')
await to('/queue/one-searches-spec', 'next-one-searches-spec')
await until(() => text('#main').includes('Queued as Searches phase 1 and Searches phase 3.'), 'both are named')"""
# A change to the spec in a group, and one to its build: each list takes only its own.
GROUPED = HELP + """
for (const n of [1, 2]) {
  await to(`/decisions/one-group-tags/${n}`, 'other')
  $('other').click()
await soon()
  await until(() => text('#other').includes('To change'), 'the mark')
}
await to('/decisions/one-group-tags', 'go-on')
need(text('#go-on') === 'Go on to what comes next' && $('change-1').closest('section') !== $('change-2').closest('section'), 'there are no two lists')
$('queue-changes').click()
await until(() => $('f-task'), 'the form of the rest')
need($('f-task').value.includes('Save the order too.') && !$('f-task').value.includes('as many as'), `the rest has ${$('f-task').value}`)
await to('/decisions/one-group-tags', 'own-task')
$('own-task').click()
await until(() => $('f-task')?.value.includes('as many as'), 'the form of the first list')
need(!$('f-task').value.includes('the order too'), 'it has the rest too')
document.querySelector('.fields + .when + .row .act, #f-send').click()
await until(() => location.pathname.startsWith('/queue/one-'), 'the task of its own')
await to('/queue/one-group-tags', 'queue-next-one-tags')
await until(() => text('#main').includes('1 change is in'), 'it says what it waits for')
need(text('#main').includes('The build waits until that is merged.') && text('#queue-next-one-tags') === 'Build this', 'the change goes into both')
need($('queue-next-one-links') && $('tab-decisions'), 'the other panel or the decisions are gone')"""
# The row of the queue, which has the same button, and the words and ticks of the screen.
IN_A_ROW = HELP + """
await to('/queue/one-searches-spec', 'more-one-searches-spec')
type('more-one-searches-spec', 'Keep it small')
await to('/queue', 'row-one-searches-spec')
$('row-one-searches-spec').click()
await until(() => $('front-one-searches-spec'), 'it unfolds')
$('phase-one-searches-spec-2').click()
await soon()
need($('front-one-searches-spec').textContent.includes('Also: Keep it small') && text('#queue-next-one-searches-spec') === 'Build this, 2 tasks' && $('go-one-searches-spec'), 'the row does not say what it does')
await to('/decisions/one-menu/1', 'other')
$('other').click()
await until(() => text('#other').includes('To change'), 'the mark')
await to('/queue', 'row-one-menu')
$('row-one-menu').click()
await soon()
need(text('#changes-one-menu') === '1 change' && text('#queue-next-one-menu') === 'Build this with 1 change', 'the change is not in the row')
$('leave-one-menu').click()
await until(() => $('row-one-menu').closest('section').querySelector('#group-done'), 'it is under Recently done')
$('row-one-group-tags').click()
await soon()
need($('queue-next-one-tags') && $('queue-next-one-links'), 'the group has not both')
$('row-one-searches-spec').click()
await soon()
need(!$('phase-one-searches-spec-2').checked, 'the tick is lost')
$('queue-next-one-searches-spec').click()
await until(() => location.pathname === '/queue/one-searches-phase-1', 'the new task')"""
# Merging a spec with a change that isn't sent.
MERGES = HELP + """
await to('/decisions/one-maps-spec/1', 'other')
$('other').click()
await until(() => text('#other').includes('To change'), 'the mark')
await to('/queue/one-maps-spec', 'merge-one-maps-spec')
need(text('#main').includes('After that you can queue its build here.'), 'it does not say what comes after')
$('merge-one-maps-spec').click()
await soon()
need(asked.startsWith('1 change isn\\u2019t sent. Merge without it? It can still go into its build.'), `it asked ${asked}`)
await until(() => $('queue-next-one-maps-spec'), 'the offer')
need(text('#queue-next-one-maps-spec') === 'Build this with 1 change' && location.pathname === '/queue/one-maps-spec', 'the change is lost')"""

# PRs that are built on each other: together in the queue, as long as no filter hides one.
STACK = HELP + """
const together = () => [...document.querySelectorAll('.together .line b')].map(b => b.textContent).join(), head = () => text('.stack-head')
await until(() => $('merge-one-remind-one-remind'), 'the button')
need(together() === 'Carts,Share,Remind' && head().startsWith('3 stacked PRs') && head().endsWith('Merge all 3'), `it has ${together()} under ${head()}`)
need(text('#row-one-share').includes('Built on Carts') && !$('row-one-footer').closest('.together'), 'what they are built on')
$('row-one-share').click()
await until(() => $('merge-one-share-one-share'), 'the button in the row')
need(text('#merge-one-share-one-share') === 'Merge these 2' && $('merge-one-remind-one-remind'), 'the row has another button')
$('row-one-share').click()
await soon()
type('words', 'remind')
need(!document.querySelector('.together') && !document.querySelector('[id^=merge-]') && $('row-one-remind'), 'there is a stack where one is hidden')
type('words', '')
await until(() => $('merge-one-remind-one-remind'), 'the button again')
await go('/', () => document.querySelector('.together') && !$('words'))
need(head() === '3 stacked PRsThey are merged in this order.' && !document.querySelector('.stack-head button'), `the overview has ${head()}`)
await go('/queue/one-footer', () => $('merge-one-footer'))
need(!text('#main').includes('Stack '), 'one on its own has a stack')"""
# Some of them merged from a task, and the last one after them.
STACK_MERGED = HELP + """
const states = () => [...document.querySelectorAll('.rail .how')].map(s => s.textContent).join()
await to('/decisions/one-carts/1', 'other')
$('other').click()
await until(() => text('#other').includes('To change'), 'the mark')
await to('/queue/one-share', 'merge-one-share-one-share')
need(text('#main').includes('Stack 2 of 3') && states() === 'Ready,Ready,Ready', `the stack has ${states()}`)
need(text('#merge-one-share-one-remind') === 'Merge all 3', 'all of them')
window.confirm = q => { asked = q; return false }
$('merge-one-share-one-remind').click()
await soon()
need(asked.startsWith('Merge these 3 PRs into main, in this order?') && /1\\. Carts \\(#61\\).*\\n2\\. Share \\(#62\\).*\\n3\\. Remind \\(#63\\)/.test(asked) && asked.includes('Carts: 1 change isn\\u2019t sent') && asked.includes('its own commit on main'), `it asked ${asked}`)
window.confirm = q => { asked = q; return true }
const posts = [], real = window.fetch
window.fetch = (at, how) => { if (String(at).startsWith('/api/merge')) posts.push(JSON.parse(how.body)); return real(at, how) }
const second = $('merge-one-share-one-remind')
$('merge-one-share-one-share').click()
second.click()  // as if it was pressed right after
await until(() => text('#main').includes('Both are merged') || text('#main').includes('2 are merged'), 'they are merged')
need(posts.length === 1 && Object.keys(posts[0].heads).join() === 'one-carts,one-share', `it sent ${JSON.stringify(posts)}`)
await until(() => states() === 'Merged,Merged,Ready' || states() === 'Merged,Merged,Goes elsewhere' || states() === 'Merged,Merged,Updating', `the stack after it, not ${states()}`)
await go('/queue', () => $('row-one-remind'))
need(!document.querySelector('.together') && $('row-one-carts').closest('section').querySelector('#group-done'), 'where they are now')"""

# The ideas: a row unfolds to its buttons, and one that is built, put off or left goes where it says.
IDEAS = TOOLS + """const id = name => `one/docs/specs/${name}.md`, lists = id('2026-12-01-lists-design'), tags = id('tags'), filters = id('filters')
const group = i => $(`row-${i}`)?.closest('section').querySelector('h2').textContent, listed = () => $('menu-ideas').textContent.replace(/\\D/g, '')
await until(() => $(`row-${lists}`), 'the ideas')
need(listed() === '5' && group(lists) === 'Ready to build' && group(tags) === 'To approve', `the menu counts ${listed()}`)
need(document.querySelector(`[id="row-${lists}"] .amber`).textContent === '12 days' && !document.querySelector(`[id="row-${filters}"] .amber`), 'the ages')
$('ideas-of-two').click()
await soon()
need(!$(`row-${lists}`) && group('two/docs/research/engines.md') === 'Ready to spec', 'the filter')
$('ideas-of-').click()
await soon()
$(`row-${lists}`).click()
await soon()
need($(`read-${lists}`).href === 'https://github.com/o/one/blob/main/docs/specs/2026-12-01-lists-design.md', 'Read it')
$(`build-${lists}`).click()
await until(() => $(`way-${lists}`) && !$(`row-${lists}`), 'it is on its way')
await until(() => /^Reading listIts build is queuedNext \\d$/.test($(`way-${lists}`).textContent), 'its place in the queue')
need($(`way-${lists}`).getAttribute('href') === '/queue/one-lists-build', 'it does not open its task')
need(location.pathname === '/ideas' && listed() === '4', 'it went away, or is still counted')
$(`row-${tags}`).click()
await soon()
$(`later-${tags}`).click()
await until(() => $('part-clock-off'), 'Not now')
need(!$(`row-${tags}`) && listed() === '3' && /back on \\d+ \\w+/.test(text('#part-clock-off')), text('#part-clock-off'))
$('part-clock-off').click()
await fresh()
$(`back-${tags}`).click()
await until(() => $(`row-${tags}`) && !$('part-clock-off'), 'it is back')
$(`left-${tags}`).click()
await until(() => text('#part-passed-over').endsWith('2'), 'it is left')
need(!$(`row-${tags}`), 'it is still listed')
$(`row-${filters}`).click()
await (await fetch('/api/build-idea', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({repo: 'one', file: 'docs/specs/filters.md'})})).text()  // in another tab
$(`build-${filters}`).click()
await until(() => $(`way-${filters}`), 'what the other tab did')
await go('/', () => $('late-ideas'))
need(text('#late-ideas').startsWith('1 idea has waited more than a week'), text('#late-ideas'))
$('late-ideas').click()
await until(() => text('h1') === 'Ideas', 'the line goes to the ideas')"""
# One that is the next step of a finished task has its phases and its changes, and is listed once.
IDEA_OF_A_TASK = TOOLS + """const searches = 'one/docs/specs/searches.md', menu = 'one/docs/specs/menu.md', tasks = async () => (await (await fetch('/api/queue')).json()).edit
await until(() => $(`row-${searches}`) && $(`row-${menu}`), 'the ideas')
$(`row-${searches}`).click()
await until(() => $('queue-next-one-searches-spec'), 'the button of its task')
need(text('#queue-next-one-searches-spec') === 'Build this, 3 tasks' && !$(`build-${searches}`) && $(`from-${searches}`).getAttribute('href') === '/queue/one-searches-spec', 'it has not what its task has')
$('phase-one-searches-spec-2').click()
await soon()
$('queue-next-one-searches-spec').click()
await until(() => $(`way-${searches}`), 'it is on its way')
need(text(`[id="way-${searches}"]`).includes('2 tasks') && location.pathname === '/ideas', text(`[id="way-${searches}"]`))
need((await tasks())['one-searches-phase-1'].task === 'Build this spec. Phase 1 only: save a search and open it. I approved the spec by merging it.', 'the text is not that of its screen')
$(`row-${menu}`).click()
await soon()
$('leave-one-menu').click()
await until(() => $('part-passed-over'), 'it is left')
$('part-passed-over').click()
await soon()
$(`back-${menu}`).click()
await until(() => $(`row-${menu}`) && $('queue-next-one-menu') && $('queue-next-one-menu').ariaDisabled !== 'true', 'it is back')
$('queue-next-one-menu').click()
await until(() => $(`way-${menu}`), 'it is queued')
need(/^Build this spec\\. I approved it by merging it\\.\\n\\nThe owner approved this draft on \\d+ \\w+ \\d{4}/.test((await tasks())['one-menu-build'].task), (await tasks())['one-menu-build'].task)"""

# The open sessions, and what it says when the list is old, can't be read or isn't there. What the server says is changed here.
SESSIONS = TOOLS + """const rows = () => [...document.querySelectorAll('.open-session')].map(r => [...r.children].map(c => c.textContent).join('|')), places = text('#menu-sessions')
const real = window.fetch, said = await (await real('/api/sessions')).json(), at = new Date(2026, 0, 5, 14, 5).getTime()
let now = {}, nights = null
window.fetch = async (path, ...rest) => path === '/api/nights' && nights ? new Response(JSON.stringify(nights)) : path === '/api/sessions' ? new Response(JSON.stringify({...said, watching: true, ...now})) : real(path, ...rest)
const says = async change => { now = change; await fresh(); return text('#main .notice') }
await until(() => rows().length === 7 && $(`task-of-${said.sessions.find(s => s.task === 'one-dark').id}`), 'the rows')
need(places.endsWith('7'), `the menu says ${places}`)
need(rows().join('\\n') === ['Waits for you|Look at the dark mode <img src=x onerror=alert(1)>|oneopen 1 h|Yours|Adopt', 'Waits for you|Fix the rounding of prices|oneopen 2 h|Yours|Adopt', 'Working|Search|twoopen 25 min|Autopilot task',
  'Idle|Dark|oneopen 20 min|Autopilot task', 'Idle|Export the orders as CSV|oneopen 5 h|Yours|Adopt', 'Open|blog-3f|twoopen 2 d|Yours|Adopt', 'Idle|4c3a75c8-d9cd-43fe-a95a-57d2037a2510|twoopen 2 d|Yours|Adopt'].join('\\n'), rows().join('\\n'))
need(!document.querySelector('#main img') && text('.foot-note').startsWith('4 others are open outside your repos. Only open'), text('.foot-note'))
need([...document.querySelectorAll('.open-session a')].map(a => a.getAttribute('href')).join() === '/queue/two-search,/queue/one-dark', 'the tasks are not linked')
// The focus and the place stay when it is read again.
document.body.style.minHeight = '3000px'
const link = document.querySelector('.open-session a'), id = link.id
link.focus()
scrollTo(0, 100)
await says({others: 1, unread: 1, sessions: said.sessions.slice(1)})
need(document.activeElement.id === id && scrollY === 100, 'the focus or the place is gone')
need(text('.foot-note').startsWith('1 other is open outside your repos. 1 session couldn\u2019t be read. Only') && text('#menu-sessions').endsWith('6'), text('.foot-note'))
// One that is gone from the queue leads to its run in the nights, and without that it is no link.
await says({sessions: [{...said.sessions[0], task: 'two-gone'}, {...said.sessions[1], task: 'two-past'}]})
nights = [...await (await real('/api/nights')).json(), {id: '2026-01-05', label: 'x', headline: '', summary: '', tasks: [{task: 'two-past'}, {task: 'one-other'}, {task: 'two-past'}]}]
await fresh()
need([...document.querySelectorAll('.whose')].map(w => w.firstChild.getAttribute('href')).join() === ',/nights/2026-01-05/3', 'the one in the nights')
nights = null
await fresh()
// A failure shows only once the list is old.
need(await says({failed: 'error: unknown option'}) === '' && await says({watching: false}) === '', 'a notice while the list is new')
const was = 'This is how it was on Mon 5 Jan at 14:05.', off = 'Autopilot isn\u2019t running, so this list isn\u2019t kept up to date.', broken = 'Claude Code\u2019s list of sessions can\u2019t be read now: \u201cerror: unknown option\u201d.', never = 'The sessions haven\u2019t been read yet.'
for (const [change, notice] of [[{at}, was], [{at, failed: 'error: unknown option'}, `${broken} ${was}`], [{at, failed: 'error: unknown option', watching: false}, `${off} ${was}`],
  [{at: null, sessions: []}, never], [{at: null, sessions: [], failed: 'error: unknown option'}, `${never} ${broken}`], [{at: null, sessions: [], watching: false}, `${never} ${off}`]]) {
  need(await says(change) === notice, text('#main .notice'))
  need(!document.querySelector('.open-session .kind') && !text('.open-session .last') && text('#menu-sessions') === 'Sessions', 'the states, the times or the number are still there')
  need(rows().length === (change.at ? 7 : 0) && !document.querySelector('[id^=adopt-]'), 'the rows, or a button to adopt one')
}
await says({at: Date.now() - 18e5})
need(/^This is how it was (on .* )?at \\d\\d:\\d\\d\\.$/.test(text('#main .notice')), text('#main .notice'))
need(await says({sessions: [], others: 0}) === '' && text('#main .panel .body') === 'No session is open in your repos.' && text('.foot-note').startsWith('Only open') && text('#menu-sessions').endsWith('0'), 'none open')
await says({adopts: false})
need(rows().length === 7 && !document.querySelector('[id^=adopt-]'), 'a button while an older program runs')
await says({sessions: [{...said.sessions[0], in_task: true}]})
need(!document.querySelector('[id^=adopt-]') && rows()[0].includes('in the folder of an autopilot task, so it can\u2019t be adopted.'), rows()[0])"""

# Adopted sessions: adopting one, its row, merging one of its PRs and putting it away.
ADOPTED = TOOLS + """const real = window.fetch, facts = task => [...document.querySelectorAll(`[id="row-${task}"] .facts-line span`)].map(f => f.textContent).join('|'), csv = 'one-export-the-orders-as-csv', prices = 'one-fix-the-rounding-of-prices'
await until(() => facts(csv), 'the rows')
need(facts(csv) === 'orders-csv|2 subagents|about $14.20|PR 41 open' && facts(prices) === 'round-tax|no subagents|about $31.40|3 PRs, 2 open', `${facts(csv)} ${facts(prices)}`)
// By keyboard: a button is a button, so the focus is what counts.
const mine = [...document.querySelectorAll('[id^=adopt-]')].find(b => b.ariaLabel === 'Adopt blog-3f')
mine.focus()
mine.click()
await until(() => $('row-two-blog-3f') && facts('two-blog-3f'), 'it is adopted')
await until(() => document.activeElement.id === 'row-two-blog-3f', 'the focus is on its row')
need($('row-two-blog-3f').ariaExpanded === 'true' && text('[id="row-two-blog-3f"]').endsWith('Adopted') && $('front-two-blog-3f').textContent.includes('No PR yet'), text('[id="front-two-blog-3f"]'))
need(!$('front-two-blog-3f').querySelector('[id^=merge-]'), 'there is something to merge')
// What is unfolded, the focus and the place stay.
$(`row-${prices}`).click()
await until(() => $(`merge-${prices}/o/one/pull/38`) && $(`merge-${prices}/o/one/pull/37`), 'two to merge')
need(!$(`merge-${prices}/o/one/pull/36`) && !$('front-two-blog-3f'), 'the merged one, or another row is still open')
document.body.style.minHeight = '3000px'
$(`merge-${prices}/o/one/pull/37`).focus()
scrollTo(0, 120)
await fresh()
need(document.activeElement.id === `merge-${prices}/o/one/pull/37` && scrollY === 120 && $(`front-${prices}`), 'the focus, the place or the row is gone')
let asked = ''
window.confirm = said => (asked = said, true)
$(`merge-${prices}/o/one/pull/37`).click()
await until(() => facts(prices).endsWith('3 PRs, 1 open'), 'one is merged')
need(asked.startsWith('Merge PR 37 of') && $(`merge-${prices}/o/one/pull/38`), asked)
await until(() => $(`front-${prices}`).textContent.includes('main is up to date'), 'it says so')
// While it works, the question says so. Without its repo in the config, the button is grey.
let lost = false
window.fetch = async (path, ...rest) => {
  const got = await real(path, ...rest)
  if (path === '/api/sessions') { const all = await got.json(); return new Response(JSON.stringify({...all, sessions: all.sessions.map(s => s.adopted === prices ? {...s, state: 'Working'} : s)})) }
  if (!lost || path !== '/api/queue') return got
  const q = await got.json()
  return new Response(JSON.stringify({...q, adopted: q.adopted.map(t => ({...t, can: t.can.map(c => c.what === 'merge' ? {...c, can: 'lost', why: 'The repo one is not there.'} : c)}))}))
}
await fresh()
await until(() => text(`[id="row-${prices}"] .kind`) === 'Working', 'it works')
window.confirm = said => (asked = said, false)
$(`merge-${prices}/o/one/pull/38`).click()
need(asked.startsWith('Its session is still working.'), asked)
lost = true
await fresh()
await until(() => text(`[id="front-${prices}"]`).includes('The repo one is not there.') && $(`merge-${prices}/o/one/pull/38`)?.ariaDisabled === 'true', 'the grey button')
window.fetch = real
await fresh()
visit(`/queue/${prices}`)
await until(() => text('#title') === 'Fix the rounding of prices' && $(`merge-${prices}/o/one/pull/38`), 'its own screen')
need(!document.querySelector('#main [id^=conflict], #main [id^=go-]'), 'something that it can not do')
const number = text('#menu-queue')
visit('/queue')
await until(() => $('group-adopted') && $(`row-${csv}`), 'the group')
need(text('#group-adopted') === 'Adopted' && $(`row-${csv}`).closest('.panel').querySelectorAll('li.open-session').length === 4 && text('#menu-queue') === number, 'the group')
if (!$(`front-${csv}`)) $(`row-${csv}`).click()
await until(() => $(`out-${csv}`), 'its buttons')
$(`out-${csv}`).click()
await until(() => !$(`row-${csv}`), 'it is put away')
visit(`/queue/${csv}`)
await until(() => text('#main').includes('isn\u2019t in the queue any more'), 'it is gone')
visit('/nights')
await until(() => text('.own-night').includes('MergedTidy the print styles'), 'it is in the night')
need(text('.own-night .facts-line') === 'no subagentsabout $6.30PR 29', text('.own-night'))"""


# The graph of the brake: what is pointed at, the focus and the open table stay when new numbers come.
GRAPH = TOOLS + """const press = key => $('plot').dispatchEvent(new KeyboardEvent('keydown', {key, bubbles: true, cancelable: true}))
const time = () => document.querySelector('.tip').hidden ? '' : text('.tip p')
await until(() => document.querySelector('#plot .run.on'), 'the graph is drawn')
need(text('#main .percent') === '$16' && text('#main').includes('Most of it came from its 9 subagents: $10 of the $16'), text('#main'))
need($('quieter').textContent === '2 quieter' && document.querySelectorAll('#plot .run').length === 8, 'the quieter ones have no line')
document.querySelector('#main details').open = true
$('plot').focus()
for (let i = 0; i < 3; i++) { press('ArrowLeft'); await soon() }
const was = time(), numbers = text('#brake-rows')
need(was && document.querySelector('#plot .hair'), 'nothing is pointed at')
await fresh()
await new Promise(done => setTimeout(done, 300))
need(numbers && time() === was && document.activeElement.id === 'plot' && document.querySelector('#main details').open, `it was at ${was} and is at ${time()}`)
press('ArrowRight')
await soon()
need(time() !== was && location.pathname === '/brake', 'the right arrow does not move it')
press('Escape')
await soon()
need(!time() && location.pathname === '/brake', 'Escape does not end the pointing first')
press('Escape')
await until(() => location.pathname === '/room', 'the second Escape goes up')
await until(() => $('brake-all'), 'the bars are there')
need(text('#main .brakes li') === 'SearchTask \u00b7 9 subagents$16 of $20' && document.querySelectorAll('.brakes li').length === 6, text('#main .brakes'))
need(!document.querySelector('#main img'), 'a name is read as HTML')"""

# A stopped one that is let go on, and then a server that doesn't know of the brake.
LET_GO = TOOLS + """await until(() => text('#side').includes('Stopped at $21'), 'it is at the side')
document.querySelector('[id^=let-go-]').click()
await until(() => text('#side').includes('Nothing is close to $20 in 10 min'), 'the panel follows')
const real = window.fetch
window.fetch = (path, ...more) => String(path).startsWith('/api/brake') ? Promise.resolve(new Response('no', {status: 500})) : real(path, ...more)
await fresh()
need(!$('brake-open') && $('room-open') && $('row-one-export'), 'the panel stays, or more than that is gone')
visit('/brake')
await until(() => text('#main').includes('This can\u2019t be read now. It is tried again by itself.'), 'the screen says so')"""


# One failed reading of the brake changes nothing that was chosen.
CHOSEN = TOOLS + """await until(() => $('quieter'), 'the names')
const real = window.fetch, second = () => document.querySelectorAll('[id^=of-]')[1], chosen = () => [second()?.ariaPressed, document.querySelector('#main details')?.open, text('#quieter')].join()
second().click()
$('quieter').click()
$('brake-table').click()
await until(() => chosen() === 'true,true,Show fewer', 'all three are chosen')
window.fetch = (path, ...more) => String(path).startsWith('/api/brake') ? Promise.resolve(new Response('no', {status: 500})) : real(path, ...more)
await fresh()
await until(() => text('#main').includes('It is tried again by itself.'), 'it can not be read')
window.fetch = real
await fresh()
await until(second, 'it is read again')
need(chosen() === 'true,true,Show fewer', `it has ${chosen()}`)"""

# What the owner said of the decisions may be read after all the rest, or change by itself.
MARKED = TOOLS + """const real = window.fetch, said = () => text('#tab-panel .row'), session = (await (await real('/api/queue')).json()).needs.find(n => n.task === 'one-dark').cards
$('tab-decisions').click()
await until(() => said().startsWith('1 to change, 1 open'), 'how far it is')
window.fetch = async (path, ...more) => {
  const got = await real(path, ...more)
  if (path !== '/api/decisions') return got
  await got.text()  // else it counts as still loading
  await new Promise(done => setTimeout(done, 1500))  // after all the others
  return new Response(JSON.stringify({[session]: {1: {mark: 'kept'}}}), {headers: got.headers})
}
await fresh()
await new Promise(done => setTimeout(done, 2000))
need(said().startsWith('1 kept, 1 open'), `it still says ${said()}`)"""

# The dots of Statistics, by keyboard alone, and the way there and back from the Brake screen.
DOTS = TOOLS + """await until(() => document.querySelector('#past circle'), 'the dots are there')
const plot = $('past'), tip = () => document.querySelector('.graph .tip:not([hidden])')?.textContent || ''
const press = key => plot.dispatchEvent(new KeyboardEvent('keydown', {key, bubbles: true, cancelable: true}))
plot.focus()
press('ArrowRight')
await soon()
const first = tip()
need(/\\$\\d/.test(first), `the right arrow picks no dot: ${first}`)
press('ArrowRight')
await soon()
need(tip() && tip() !== first, 'it does not go on to the next')
await fresh()
need(document.activeElement === $('past') && tip(), 'the focus or what is pointed at is lost when the page reads again')
press('Escape')
await soon()
need(!tip() && location.pathname === '/stats', 'Escape does not end the pointing first')
need(text('#main .lines').includes('You let it go on') && text('#main .lines').includes('Waits for you'), text('#main .lines'))
$('stats-live').click()
await until(() => $('stats-open'), 'the Brake screen, with the way back')"""

# The ready-made tasks: no press without a repo, the line after one, "Undo", a refusal, and a server from before them.
READY_MADE = TOOLS + """const on = id => until(() => document.activeElement === $(id), `the focus is on ${id}, not on ${document.activeElement?.id}`)
const under = id => $(`ready-${id}`).querySelector('.small')?.textContent || ''
const count = async () => (await (await plain('/api/queue')).json()).tonight.length
const before = await count()
need($('made-repo').value === '' && !$('made-undo'), 'a repo is chosen at first')
$('ready-stale-branches').focus()
$('ready-stale-branches').click()
await on('made-repo')
need(text('#said') === 'Choose a repo first.' && await count() === before, 'a press without a repo queued something')
fill($('made-repo'), 'one')
await soon()
need(localStorage['ready-made-repo'] === 'one' && $('made-repo').options.length === 2, 'the choice is not kept')
need(/^Last ran \\d+ \\w+$/.test(under('doc-survey')) && under('stale-branches') === 'A list. Deletes nothing', `they say ${under('doc-survey')}, ${under('stale-branches')}`)
need(under('dependency-check') === 'Waiting' && $('ready-dependency-check').pathname.startsWith('/queue/one-dependency-check-'), 'the one that is queued has no link')
fill($('made-repo'), 'two')
await soon()
need(under('dependency-check') === 'One PR with the safe updates' && $('ready-dependency-check').tagName === 'BUTTON', 'another repo says the same')
fill($('made-repo'), 'one')
await soon()
// Each is reached with the tab key.
need([...document.querySelectorAll('[id^=made-], [id^=ready-]')].filter(e => e.matches('a,button,select')).every(e => e.tabIndex === 0), 'one is not reached by keyboard')
$('ready-doc-survey').focus()
$('ready-doc-survey').click()
$('ready-doc-survey').click()
await on('made-undo')
await until(() => /^Queued “Doc survey” for one. It is number \\d in line.$/.test(text('#made-said')), 'the line has its place')
await until(() => /^Next, number/.test(under('doc-survey')), 'its button opens it')
need(await count() === before + 1, 'two presses queued two')
await fresh()
need(document.activeElement === $('made-undo') && $('made-repo').value === 'one', 'reading it again moved the focus or the repo')
$('made-undo').click()
await on('ready-doc-survey')
await until(() => /^Last ran/.test(under('doc-survey')), 'it is as before')
need(!$('made-said') && await count() === before, 'it is still queued')
// What the server refuses stands there, and the next press or another repo takes it away.
window.fetch = async (...what) => what[1]?.method === 'POST' ? new Response('No.', {status: 409}) : plain(...what)
$('ready-stale-branches').click()
await until(() => text('#main [role=alert]') === '“Stale branches” wasn’t queued. No.', 'the refusal shows')
need(!$('made-undo'), 'a refused one can be undone')
fill($('made-repo'), 'two')
await soon()
need(!document.querySelector('#main [role=alert]'), 'the refusal stays')
window.fetch = plain
$('ready-stale-branches').focus()
$('ready-stale-branches').click()
await on('made-undo')
visit('/settings')
await until(() => !$('made-repo'), 'another screen')
visit('/')
await until(() => $('made-repo'), 'the overview')
need(!$('made-said') && $('made-repo').value === 'two', 'the line stays, or the repo is another one')
window.fetch = async (...what) => {
  const answer = await plain(...what)
  if (!String(what[0]).startsWith('/api/queue')) return answer
  const {ready_made, ...q} = await answer.json()
  return new Response(JSON.stringify(q), {headers: answer.headers})
}
document.dispatchEvent(new Event('visibilitychange', {bubbles: true}))
await until(() => !$('made-repo'), 'an older server has no panel')
need($('tonight') && !document.querySelector('#main .refusal'), 'the rest is gone too')"""

# For a repo where one started right after the press.
MADE_RUNS = TOOLS + """fill($('made-repo'), 'one')
await soon()
$('ready-stale-branches').focus()
$('ready-stale-branches').click()
await until(() => $('made-undo'), 'it is queued')
const id = decodeURIComponent($('made-open').pathname.split('/')[2])
await (await plain('/api/run', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({task: id})})).text()
$('made-undo').click()
await until(() => text('#made-said') === '“Stale branches” runs in one now, so it can’t be taken back. You can pause it there.' && document.activeElement === $('made-open'), 'the line says that it runs')
await until(() => text('#ready-stale-branches .small') === 'Running' && !$('made-undo'), 'the button says that it runs')"""


# The screen of the ready-made tasks: its rows, an edit, and one that is adjusted for this one time.
MADE_TOOLS = TOOLS + """const on = id => until(() => document.activeElement === $(id), `the focus is on ${id}, not on ${document.activeElement?.id}`)
const made = async () => (await (await plain('/api/queue')).json()).ready_made
const names = () => [...document.querySelectorAll('#main li b')].map(b => b.textContent).join()
const press = async id => { $(id).focus(); $(id).click(); await soon() }
"""
MADE = MADE_TOOLS + """need(names() === 'Dependency check,Doc survey,Stale branches', `the list has ${names()}`)
await press('ready-doc-survey')
await on('made-repo')
fill($('made-repo'), 'one')
await soon()
need($('ready-dependency-check').matches('a') && $('ready-dependency-check').textContent === 'Waiting' && /Last ran .* in one/.test(text('#main')), 'it does not say where each is')
need([...document.querySelectorAll('#main a, #main button, #main select')].every(e => e.tabIndex === 0 && (e.textContent.trim() || e.ariaLabel)), 'one is not reached by keyboard, or has no name')
await press('ready-stale-branches')
await on('made-undo')
need(/^Queued “Stale branches” for one./.test(text('#made-said')), 'the line after a press')
await press('made-undo')
await on('ready-stale-branches')
// An edit stays until it is saved, and a refresh moves neither it nor the focus.
await press('change-doc-survey')
await until(() => text('h1') === 'Edit “Doc survey”', 'the edit')
need(text('#side [aria-current]').startsWith('Doc survey') && $('f-model').value === '' && $('f-model').selectedOptions[0].textContent === 'Your default' && $('f-effort').value === 'medium', 'its values')
fill($('f-name'), 'Survey of the docs')
fill($('f-task'), 'Only the README.')
$('f-task').focus()
await fresh()
need($('f-task').value === 'Only the README.' && document.activeElement === $('f-task'), 'a refresh took what was typed, or the focus')
visit('/ready/stale-branches')
await until(() => $('drop-other'), 'it asks which edit to keep')
visit('/ready/doc-survey')
await until(() => $('f-name')?.value === 'Survey of the docs', 'the edit is still there')
// The file is another one meanwhile.
const was = (await made()).all.find(m => m.id === 'doc-survey')
const elsewhere = await plain('/api/ready-made', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({do: 'save', ...was, gives: 'Else'})})
need((await elsewhere.text()).includes('Else'), 'it is changed elsewhere')
await press('f-send')
await until(() => text('#f-problem').startsWith('This file was changed elsewhere'), 'it is refused')
need($('f-task').value === 'Only the README.' && (await made()).all.find(m => m.id === 'doc-survey').task === was.task, 'it was saved, or what was typed is gone')
await until(() => $('f-mine'), 'a way on')
await press('f-mine')
need($('f-gives').value === 'Else' && $('f-name').value === 'Survey of the docs', 'the rest is not from the new one')
await press('f-send')
await on('change-doc-survey')
need(names() === 'Dependency check,Stale branches,Survey of the docs', `after the edit the list has ${names()}`)
await until(() => /Last ran/.test($('change-doc-survey').closest('li').textContent), 'when it last ran')
// For this one time.
await press('adjust-doc-survey')
await until(() => text('h1') === 'Add a task' && $('f-task').value === 'Only the README.', 'it is filled in')
need(/^Survey of the docs \\d+ \\w+$/.test($('f-name').value) && $('f-repo').value === 'one' && $('menu-queue').ariaCurrent === 'page', 'its name, its repo or the menu')
fill($('f-task'), 'Only the guide.')
await soon()
visit('/adjust/stale-branches')
await until(() => $('drop-other'), 'it asks which filled-in one to keep')
visit('/ready')
await until(() => $('made-repo'), 'the list')
fill($('made-repo'), 'two')
await soon()
await press('adjust-doc-survey')
await until(() => $('f-task')?.value === 'Only the guide.', 'what was typed')
need($('f-repo').value === 'two' && !$('f-anew'), 'it is for another repo than the chosen one')
await press('f-send')
await until(() => text('h1').startsWith('Survey of the docs') && $('made-repo') === null, 'its task')
const task = [...(await (await plain('/api/queue')).json()).tonight].find(t => t.task === 'Only the guide.')
need(task && !task.made_from && task.repo === 'two', 'the task says where it came from, or is not as typed')
need((await made()).all.find(m => m.id === 'doc-survey').task === 'Only the README.', 'the ready-made one changed')"""

# All of them removed, and back again. Then one that can't be used, and a server from before this screen.
MADE_GONE = MADE_TOOLS + """fill($('made-repo'), 'two')
window.confirm = () => false
await press('drop-doc-survey')
need($('drop-doc-survey'), 'it is removed without an answer')
window.confirm = () => true
for (const id of ['dependency-check', 'doc-survey', 'stale-branches']) {
  await press(`drop-${id}`)
  await until(() => !$(`drop-${id}`), `${id} is removed`)
  need(document.activeElement === $('title'), `the focus went to ${document.activeElement?.id}`)
}
await until(() => text('#put-back') === 'Put back 3 examples you removed', 'the way back')
visit('/')
await until(() => $('change-made') && text('#main').includes('You removed them all.'), 'the overview says so')
need($('made-repo').value === 'two', 'the overview has another repo')
await press('change-made')
await until(() => $('put-back'), 'the list')
need(text('#main').includes('You removed them all. Put the examples back'), 'the list says so')
const answered = change => async (...what) => {
  const answer = await plain(...what)
  return String(what[0]).startsWith('/api/queue') ? new Response(JSON.stringify(change(await answer.json())), {headers: answer.headers}) : answer
}
window.fetch = answered(q => ({...q, ready_made: {...q.ready_made, broken: [{id: 'notes', problem: 'a build needs a spec'}]}}))
await press('put-back')
await until(() => names() === 'Dependency check,Doc survey,Stale branches,notes' && !$('put-back'), 'they are back')
await until(() => text('#main').includes('Can’t be used: a build needs a spec') && $('file-notes'), 'the broken one')
await press('file-notes')
await until(() => text('#main [role=alert]').includes('There is no ready-made task called notes'), 'why it is not opened')
window.fetch = answered(({ready_made: {removed, ...rest}, ...q}) => ({...q, ready_made: rest}))
await until(() => !$('drop-stale-branches').ariaDisabled, 'it can be removed again')
$('drop-stale-branches').click()  // which reads the queue again
await until(() => !$('menu-ready'), 'an older server has no entry')
need(text('h1') === 'This can’t be shown', 'the list of an older server')"""

# "Keep this as a ready-made task", and what is half written meanwhile.
KEEPS = TOOLS + """const press = async id => { $(id).focus(); $(id).click(); await soon() }
await press('f-type-build')
fill($('f-task'), 'Build the \\ thing.\\nThen "that".')
fill($('f-sources'), 'docs/specs/keys.md')
await soon()
await press('f-when')
fill($('f-effort'), 'low')
await soon()
await press('f-keep')
await until(() => text('h1') === 'New ready-made task', 'the form of a new one')
need($('f-task').value === 'Build the \\ thing.\\nThen "that".' && $('f-sources').value === 'docs/specs/keys.md', 'its text')
need($('f-type-custom').checked && !$('f-type-build') && $('f-model').value === '' && $('f-effort').value === 'low', 'its type, model or effort')
need($('menu-ready').ariaCurrent === 'page' && text('#side').includes('New'), 'the menu or the side')
fill($('f-name'), 'New')
await soon()
visit('/add')
await until(() => $('f-keep'), 'the task')
need($('f-type-build').checked && $('f-task').value.startsWith('Build the') && $('f-effort').value === 'low', 'what was typed there is gone')
let asked = 0
window.confirm = () => { asked++; return false }
await press('f-keep')
need(asked === 1 && location.pathname === '/add', 'it does not ask')
visit('/ready/new')
await until(() => $('f-name')?.value === 'New', 'the half-written one is as it was')
await press('f-send')
await until(() => $('change-new-2'), 'it is in the list')
need(document.activeElement === $('new-made'), `the focus went to ${document.activeElement?.id}`)
await press('change-new-2')
await until(() => $('f-task')?.value === 'Build the \\ thing.\\nThen "that".', 'its text is as it was typed')
await press('f-discard')
await until(() => $('new-made'), 'the list')
await press('new-made')
await until(() => text('h1') === 'New ready-made task', 'another new one')
need($('f-task').value === '' && $('f-name').value === '', 'the last one is still in the form')"""


# The bell counts what is new, and its list stays as it is while it is open. What the server says of it is made up after the first look.
BELL = TOOLS + """const list = () => $('bell-list'), heads = () => [...list().querySelectorAll('h2')].map(h => h.textContent).join(), count = () => text('#bell span')
const rows = () => [...list().querySelectorAll('li')].map(r => r.querySelector('b').textContent)
const key = (key, at = document.activeElement) => at.dispatchEvent(new KeyboardEvent('keydown', {key, bubbles: true, cancelable: true}))
const shut = async how => { await until(() => !list(), `${how} closes it`) }
const was = location.pathname, session = '1d3a75c8-d9cd-43fe-a95a-57d2037a2510'
need(count() === '5' && $('bell').getAttribute('aria-label') === 'What happened: 5 new', `the bell says ${count()}`)
$('bell').click()
await until(() => list() && !count(), 'the count goes')
need(heads() === 'New,Earlier' && /^Docs cleanup,Checkout ideas,Flaky,Export,Doc survey [^,]*,Dark$/.test(rows().join()), `${heads()}: ${rows()}`)
need(list().querySelectorAll('ul')[0].children.length === 5, 'not all that is new is under New')
key('ArrowRight')
await soon()
need(list() && location.pathname === was, 'an arrow went to the next task')
key('Escape')
await shut('Escape')
need(location.pathname === was && document.activeElement === $('bell'), 'Escape went up a level, or the focus is not on the bell')
await until(() => !reads.open, 'the server knows')
await fresh()
$('bell').click()
await until(list, 'it opens again')
need(heads() === 'Earlier' && text('#bell-list p').startsWith('Nothing new'), `it still has ${heads()}`)
// Another one ends while it is open, and then it can't be read.
const before = window.fetch
let down = false
const said = await (await before('/api/bell')).json()
const more = {...said, upto: said.upto + 1, rows: [{...said.rows.find(r => r.name === 'Export'), id: 'x-0', name: 'Late', new: true}, ...said.rows]}
window.fetch = async (path, ...rest) => path === '/api/bell' ? down ? new Response('down', {status: 500}) : new Response(JSON.stringify(more)) : path === '/api/looked' ? new Response('Done') : before(path, ...rest)
const shown = rows().join()
await fresh()
await until(() => count() === '1', 'it counts the late one')
need(rows().join() === shown, 'a row moved while it was open')
$('title').dispatchEvent(new PointerEvent('pointerdown', {bubbles: true}))
await shut('a press outside')
down = true
await fresh()
need(count() === '1', 'the count did not stay')
$('bell').click()
await until(() => text('#bell-list').includes('can’t be read now'), 'it says that it cannot be read')
need(count() === '1', 'it counts as seen')
down = false
await fresh()
await until(() => heads() === 'New,Earlier' && rows()[0] === 'Late', 'it shows once it can be read')
$('theme').focus()
await shut('the focus elsewhere')
window.fetch = before
await fresh()
$('bell').click()
await until(list, 'it opens')
// The stopped session's row goes to its notice, and is only text once that is gone.
const row = () => [...list().querySelectorAll('li')].find(r => r.textContent.includes('Checkout ideas')).firstChild
need(row().tagName === 'BUTTON' && row().textContent.includes('Your session. It used $21 of tokens'), row().textContent)
row().click()
await shut('a row')
need(document.activeElement === $(`stopped-${session}`), 'the focus is not on the notice')
$(`let-go-${session}`).click()
await until(() => !$(`stopped-${session}`), 'it can go on')
$('bell').click()
await until(list, 'it opens')
need(row().tagName === 'DIV', 'the row can still be pressed')
// A task that the queue has opens there, and one that it hasn't on its night.
const link = name => [...list().querySelectorAll('a')].find(a => a.querySelector('b').textContent === name)
need(link('Dark').getAttribute('href') === '/queue/one-dark', link('Dark').href)
window.fetch = async (path, ...rest) => path === '/api/bell' ? new Response(JSON.stringify({...said, rows: [{...said.rows.find(r => r.name === 'Export'), task: 'gone', name: 'Gone'}]})) : before(path, ...rest)
link('Export').click()
await until(() => location.pathname === '/queue/one-export' && !list(), 'the row opens its task')
await until(() => document.activeElement === $('title'), 'the screen has the focus')
await fresh()
$('bell').click()
await until(list, 'it opens')
need(/^\\/nights\\/[\\d-]+\\/3$/.test(link('Gone').getAttribute('href')), link('Gone').getAttribute('href'))
link('Gone').click()
await until(() => text('#title') === 'Export' && location.pathname.startsWith('/nights/'), 'its run on that night')"""


# What is typed while a ready-made task is being saved, and a repo that is chosen in "Adjust first".
MADE_LATE = MADE_TOOLS + """let answer
const counted = window.fetch
const held = () => { window.fetch = async (...what) => { const said = await plain(...what); if (what[1]?.method === 'POST') await new Promise(done => { answer = done }); return said } }
const save = async meanwhile => { answer = null; held(); await press('f-send'); await until(() => answer, 'it is sent'); meanwhile(); await soon(); answer(); window.fetch = counted }
await press('new-made')
await until(() => text('h1') === 'New ready-made task', 'a new one')
fill($('f-name'), 'Alpha'); fill($('f-gives'), 'A list'); fill($('f-task'), 'Do alpha.')
await soon()
await save(() => { fill($('f-gives'), ''); fill($('f-task'), 'Do more.') })
await until(() => text('h1') === 'Edit “Alpha”', 'it goes on as an edit')
need($('f-gives').value === '' && $('f-task').value === 'Do more.', 'what was typed or cleared since is gone')
await go('/ready', () => $('new-made'))
await press('new-made')
await until(() => text('h1') === 'New ready-made task', 'another new one')
need($('f-name').value === '' && $('f-task').value === '', 'the saved one is in the form of a new one')
await go('/ready/alpha', () => $('f-task')?.value === 'Do more.')
await save(() => fill($('f-task'), 'Do alpha.'))
await until(() => text('#f-send') === 'Save' && !$('f-problem'), 'it is saved')
await fresh()
need($('f-task').value === 'Do alpha.', 'the text that was put back is replaced')
await press('f-send')
await until(() => $('change-alpha'), 'the list')
need((await made()).all.find(m => m.id === 'alpha').task === 'Do alpha.', 'the text is not as it was typed')
const choose = async repo => { await go('/ready', () => $('made-repo')); fill($('made-repo'), repo); await soon(); await press('adjust-alpha'); await until(() => $('f-repo'), 'the form') }
await choose('one')
fill($('f-task'), 'For two.'); fill($('f-repo'), 'two')
await soon()
await choose('two')
await choose('one')
need($('f-repo').value === 'two' && $('f-task').value === 'For two.', 'the repo that was chosen in the form is another one')"""

# What the tests of the activity use.
ACTIVITY = TOOLS + """const list = () => [...document.querySelectorAll('#activity-list li')]
const said = () => list().map(li => li.textContent)
const line = path => list().filter(li => li.dataset.path === path)
const undo = li => li.querySelector('button.key')
const open = async () => { if (!$('activity-list')) $('activity').click(); await soon() }
const sent = [], real = window.fetch
window.fetch = (url, options) => { if (options?.method === 'POST') sent.push([new URL(url, location).pathname, JSON.parse(options.body)]); return real(url, options) }
const counts = () => $('activity').textContent.replace('Activity', '')
const api = async path => (await fetch(`/api${path}`)).json()
const key = (e, key) => e.dispatchEvent(new KeyboardEvent('keydown', {key, bubbles: true, cancelable: true}))
const unfold = async id => { if ($(`row-${id}`).ariaExpanded !== 'true') $(`row-${id}`).click(); await soon() }
window.confirm = () => true
"""

# A removed task is put back, and a refusal is red and offers nothing.
REMOVED = ACTIVITY + """await open()
need(text('#activity-list').includes('Nothing yet. What you do on this page shows here.'), 'an empty list says nothing')
await unfold('one-keys')
$('remove-one-keys').click()
await until(() => undo(line('/remove')[0] ?? document.createElement('li')), 'the line of the removal')
need(text('#said').includes('Removed from the queue.') && $('said').querySelector('button').textContent === 'Undo' && !counts(), `said ${text('#said')}, and ${counts()}`)
$('said').querySelector('button').click()
await until(() => $('row-one-keys') && said().length === 2, 'it is back')
need(said()[0].includes('Keys is back in the queue') && !undo(line('/remove')[0]) && !undo(line('/undone')[0]), `the list says ${said().join(' / ')}`)
need(sent.findLast(([to]) => to === '/api/restore')[1].file.endsWith('.toml'), 'no file was named')
const before = window.fetch
window.fetch = (url, options) => url.includes('/api/remove') ? Promise.resolve(new Response('Not this one.', {status: 409})) : before(url, options)
await unfold('one-keys')
$('remove-one-keys').click()
await until(() => said().length === 3, 'the refusal has a line')
need(said()[0].includes('Not this one.') && !undo(list()[0]) && !counts() && list()[0].querySelector('.red'), `the line says ${said()[0]}`)"""

# Only the newest change of the order can be undone, and that sends the order from before.
ORDERED = ACTIVITY + """const ids = () => [...document.querySelectorAll('#tonight > li')].map(li => decodeURIComponent(li.dataset.to.split('/').pop()))
const first = ids(), move = async () => { const id = ids()[0], was = ids().join(); key($(`move-${id}`), 'ArrowDown'); await until(() => ids().join() !== was, 'it moved') }
await open()
await move()
await until(() => line('/order').length === 1 && undo(line('/order')[0]), 'the first line')
const between = ids()
await move()
await until(() => line('/order').length === 2 && undo(line('/order')[0]), 'the second line')
need(!undo(line('/order')[1]), 'the older change still has Undo')
undo(line('/order')[0]).click()
await until(() => line('/undone').length === 1, 'it is undone')
const order = sent.findLast(([to]) => to === '/api/order')[1].tasks
need(order.join() === between.filter(id => order.includes(id)).join(), `sent ${order}, and before it was ${between}`)
await until(() => ids().join() === between.join(), 'the order from before')"""

# Neither a task that joined a group, nor a group that was broken up, has Undo.
GROUPED_LINES = ACTIVITY + """$('group-tasks').click()
await soon()
$('tick-two-group-blog').click()
$('tick-two-offline').click()
await until(() => $('make-group')?.ariaDisabled !== 'true', 'it can be added')
$('make-group').click()
await until(() => location.pathname !== '/queue', 'the group opens')
await open()
need(line('/group').length === 1 && !undo(line('/group')[0]), `a task that joined a group can be undone: ${said()}`)
await go('/queue', () => $('group-tasks'))
await unfold('two-group-blog')
$('apart-two-group-blog').click()
await until(() => line('/ungroup').length === 1, 'it is broken up')
need(!undo(line('/ungroup')[0]) && !undo(line('/group')[0]), 'a group that was broken up can be undone')"""

# A new group is broken up by Undo.
NEW_GROUP = ACTIVITY + """await unfold('two-group-blog')
$('apart-two-group-blog').click()
await until(() => !$('row-two-group-blog') && $('row-two-blog') && $('group-tasks'), 'its tasks are back in line')
$('group-tasks').click()
await soon()
const alone = [...document.querySelectorAll('#main .box:enabled')].map(e => e.id.slice(5)).filter(id => id.startsWith('two-')).slice(0, 2)
for (const id of alone) { $(`tick-${id}`).click(); await soon() }
await until(() => $('make-group')?.ariaDisabled !== 'true', `${alone} can be a group`)
$('make-group').click()
await until(() => location.pathname !== '/queue', 'the group opens')
await open()
await until(() => line('/group').length === 1 && undo(line('/group')[0]), 'its line')
undo(line('/group')[0]).click()
await until(() => line('/undone').length === 1 && said()[0].includes('broken up'), `it is broken up: ${said()}`)"""

# A note that paused first is taken back with its pause.
NOTED = ACTIVITY + """await until(() => $('note'), 'the field')
await open()
$('tell-paused').click()
fill($('note'), 'Look at the cache')
await soon()
$('send-note').click()
await until(() => line('/tell').length === 1 && undo(line('/tell')[0]), 'the line of the note')
const session = (await api('/queue')).runs[0].session
await until(() => said()[0].includes('not read yet') && counts() === '1 in progress', `it waits: ${said()[0]} ${counts()}`)
need((await api('/queue')).runs[0].asked && (await api(`/live?session=${session}`)).notes.some(n => n.read === null), 'the note or the pause is not there')
undo(line('/tell')[0]).click()
await until(() => line('/undone').length === 1, 'it is undone')
need(!(await api('/queue')).runs[0].asked && !(await api(`/live?session=${session}`)).notes.some(n => n.read === null), 'the note or the pause is still there')
await until(() => $('note')?.value === 'Look at the cache', 'the words are back')
need(!counts(), `it still says ${counts()}`)"""

# Taking back a note leaves a pause that was pressed before or after it, and a pause that was taken back is in progress no more.
PAUSE_STAYS = ACTIVITY + """await until(() => $('note'), 'the field')
await open()
const button = () => document.querySelector('[id$="pause-two-search"]')
const asked = async () => (await api('/queue')).runs[0].asked
// The server may answer with a queue from just before the press, for some seconds.
const follows = async on => { for (let i = 0; button().textContent.startsWith('Don') !== on; i++) { need(i < 40, `the button stays ${button().textContent}`); await new Promise(done => setTimeout(done, 1000)); await fresh() } }
const press = async on => { const was = sent.length; button().click(); await until(() => sent.length > was, 'the press is sent'); await follows(on) }
const note = async words => {
  const had = line('/tell').length
  $('tell-paused').click()
  fill($('note'), words)
  await soon()
  $('send-note').click()
  await until(() => line('/tell').length > had && undo(line('/tell')[0]), 'the line of the note')
}
const back = async () => { const had = line('/undone').length; undo(line('/tell')[0]).click(); await until(() => line('/undone').length > had, 'it is taken back') }
await press(true)
await note('Paused before')
await back()
need(await asked(), 'the pause that was pressed before the note is gone')
undo(line('/pause')[0]).click()
await until(() => line('/undone').length === 2, 'the pause is taken back')
await until(() => line('/pause')[0].textContent.includes('taken back') && !counts(), `it says ${said()} ${counts()}`)
need(!await asked(), 'it is still asked to pause')
await note('Paused after')
await follows(true)
await press(false)
await press(true)
await back()
need(await asked(), 'the pause that was pressed after the note is gone')"""

# What a later press overtook has no Undo.
OVERTAKEN = ACTIVITY + """const before = window.fetch
window.fetch = async (url, options) => {
  if (!String(url).endsWith('/api/queue')) return before(url, options)
  const q = await (await before(url, options)).json()
  q.runs[0].from = Date.now() - 2000
  return new Response(JSON.stringify(q))
}
await fresh()
const l = (name, path, task, ago, more = {}) => ({id: name, at: Date.now() - ago, path, task, name, text: 'x', undo: {path, body: {}, done: 'back'}, ...more})
const no = {undo: undefined}
localStorage.activity = JSON.stringify([l('merges', '/merge-by-itself', 'a', 9000), l('ran', '/run', 'a', 8000, no),
  l('held', '/pause', 'b', 9000, {on: true}), l('stopped', '/stop', 'b', 8000, no),
  l('merges-too', '/merge-by-itself', 'c', 9000), l('solved', '/solve', 'c', 8000, no),
  l('before-the-run', '/pause', 'two-search', 60000, {on: true}), l('lone', '/pause', 'd', 9000, {on: true}),
  l('first', '/tell', 'e', 9000, {session: 's1'}), l('second', '/tell', 'e', 8000, {session: 's2'})])
dispatchEvent(new StorageEvent('storage', {key: 'activity'}))
await open()
const offered = list().filter(undo).map(li => li.querySelector('a, b').textContent).join()
need(offered === 'second,lone', `Undo is offered for ${offered}`)"""

# A note that was read has no Undo, and neither has a line whose Undo was refused, so Z goes on to the one before it.
SPENT = ACTIVITY + """await until(() => $('note'), 'the field')
const before = window.fetch
let read = false
window.fetch = async (url, options) => {
  if (String(url).includes('/api/untell')) return new Response('It has read that already.', {status: 409})
  const got = await before(url, options)
  if (!read || !String(url).includes('/api/live?')) return got
  const live = await got.json()
  return new Response(JSON.stringify({...live, notes: live.notes.map(n => n.words === 'One' ? {...n, read: Date.now()} : n)}))
}
await open()
const note = async words => {
  const had = line('/tell').length
  fill($('note'), words)
  await soon()
  $('send-note').click()
  await until(() => line('/tell').length > had && undo(line('/tell')[0]), 'the line of the note')
}
await note('One')
read = true
await until(() => line('/tell')[0].textContent.includes('read ') && !undo(line('/tell')[0]), `a note that was read says ${said()[0]}`)
await until(() => $('note'), 'the field is back')
await note('Two')
undo(line('/tell')[0]).click()
await until(() => line('/undone').length === 1, 'it is refused')
need(!undo(line('/tell')[0]), `a refused Undo is still offered, and the list says ${said()[0]}`)"""

# Esc closes the list before it ends the ticking.
ESCAPED_TICKING = ACTIVITY + """$('group-tasks').click()
await until(() => document.querySelector('#main .box:enabled'), 'the boxes')
await open()
document.querySelector('#main .box:enabled').focus()
key(document.activeElement, 'Escape')
await soon()
need(!$('activity-list') && document.querySelector('#main .box:enabled'), 'Esc ended the ticking and left the list')"""

# Esc closes the list and nothing else.
ESCAPED = ACTIVITY + """await open()
key(document.activeElement, 'Escape')
await soon()
need(!$('activity-list') && location.pathname === '/queue/one-dark' && document.activeElement.id === 'activity', `at ${location.pathname}`)"""

# A task that was asked to run is in progress until it needs you or is done.
RUNS_ON = ACTIVITY + """await go('/queue/one-keys', () => $('run-one-keys'))
$('run-one-keys').click()
await until(() => counts() === '1 in progress', `it says ${counts()}`)
await open()
await until(() => said()[0].includes('at work'), `it says ${said()[0]}`)
const before = window.fetch
let ended = 'needs'
window.fetch = async (url, options) => {
  if (!String(url).endsWith('/api/queue')) return before(url, options)
  const q = await (await before(url, options)).json(), now = Date.now()
  q.runs = q.runs.filter(r => r.id !== 'one-keys')
  q.running = q.runs[0] ?? null
  q.tonight = q.tonight.filter(t => t.id !== 'one-keys')
  const t = {id: 'one-keys', task: 'one-keys', name: 'Keys', repo: 'one', at: now, built: '', text: '', title: 'Keys', how: 'done', kind: 'Review'}
  if (ended === 'needs') q.needs.push({...q.needs[0], ...t})
  else q.recent.unshift({...q.recent[0], ...t})
  return new Response(JSON.stringify(q))
}
await fresh()
await until(() => said()[0].includes('needs you') && !counts(), `it says ${said()[0]} ${counts()}`)
ended = 'done'
await fresh()
await until(() => said()[0].includes('done') && !counts(), `it says ${said()[0]}`)"""

# What is older than a day goes, as does all but the newest 50, and an old line has no Undo. Run on two screens: the first writes, the second reads.
KEPT = ACTIVITY + """const old = (n, minutes) => ({id: `x${n}`, at: Date.now() - minutes * 60000, path: '/remove', task: `t${n}`, name: `T${n}`, text: 'Removed from the queue.', undo: {path: '/restore', body: {file: 'x.toml'}, done: 'back'}})
if (!localStorage.seeded) {
  localStorage.seeded = '1'
  localStorage.activity = JSON.stringify([old('day', 25 * 60), ...Array.from({length: 49}, (_, i) => old(i, 60)), old('eleven', 11), old('nine', 9)])
  return
}
await open()
need(said().length === 50 && !text('#activity-list').includes('Tday') && !text('#activity-list').includes('T0Removed') && text('#activity-list').includes('T1'), `${said().length} lines are left`)
need(undo(list()[0]) && said()[0].includes('Tnine') && said()[1].includes('Televen') && !undo(list()[1]), 'Undo is offered for other than 10 minutes')"""

# After a reload the list is as it was.
RELOADED = ACTIVITY + """if (!localStorage.seeded) {
  await unfold('one-keys')
  $('remove-one-keys').click()
  await until(() => localStorage.activity?.includes('/remove'), 'the line is kept')
  localStorage.seeded = '1'
  return
}
await open()
need(said().length === 1 && said()[0].includes('Keys') && said()[0].includes('Removed from the queue.') && undo(list()[0]), `the list says ${said()}`)"""

# What the tests of "Find or do anything" and the keys use. Synthetic keys type nothing, so a field is filled instead.
PALETTE = ACTIVITY + """const press = (k, more = {}) => document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key: k, bubbles: true, cancelable: true, ...more}))
const palette = async () => { press('k', {metaKey: true}); await soon() }
const options = () => [...document.querySelectorAll('#palette-list [role=option]')].map(li => li.querySelector('span').textContent)
const type = async words => { fill($('palette-field'), words); await soon() }
const closed = () => !document.querySelector('dialog[open]')
const posted = path => sent.filter(([to]) => to === '/api' + path).length
"""

# ⌘K opens the field and Esc puts the focus back. A running task is paused by what is typed, and "Stop now" asks first.
FINDS = PALETTE + """for (const [screen, there] of [['/features', () => $('f-keys')], ['/', () => text('h1') !== 'Features' && $('row-one-dark')], ['/queue', () => text('h1') === 'Queue']]) {
  await go(screen, there)
  const row = screen === '/queue' ? $('row-one-keys') : screen === '/' ? $('row-one-dark') : $('f-keys')
  row.focus()
  const was = document.activeElement
  await palette()
  need(document.activeElement.id === 'palette-field', `${screen}: the focus is on ${document.activeElement.id}`)
  press('Escape')
  await soon()
  need(closed() && document.activeElement === was && location.pathname === screen, `${screen}: Esc left ${document.activeElement.id} at ${location.pathname}`)
}
$('row-one-keys').focus()
await palette()
need(options()[0] === 'Run Keys now' && $('palette-0').textContent.includes('↵') && $('palette-list').textContent.includes('Here'), `for the row of Keys it offers ${options()}`)
need(options().includes('Pause Search') && options().includes('Go to Export') && options().includes('Add a task'), `anywhere it offers ${options()}`)
await type('keys')
for (let i = options().indexOf('Keys'); i > 0; i--) { press('ArrowDown'); await soon() }
press('Tab')
await soon()
need($('palette-field').value === 'Keys ' && options().includes('Remove Keys') && options().includes('Open Keys') && !options().includes('Pause Search'), `after Tab it offers ${options()}`)
await type('pau sea')
need(options()[0] === 'Pause Search', `for "pau sea" it offers ${options()}`)
press('Enter')
await until(() => posted('/pause') === 1, 'the pause is sent')
need(closed() && sent.findLast(([to]) => to === '/api/pause')[1].task === 'two-search', 'another one was paused')
const asked = []
window.confirm = text => { asked.push(text); return false }
await palette()
await type('stop search')
need(options()[0] === 'Stop Search now', `it offers ${options()}`)
press('Enter')
await soon()
need(asked[0] === 'Stop Search now? A step in the middle and its agents are lost.' && !posted('/stop'), `asked ${asked}, sent ${sent}`)
await palette()
await type('tell search')
need(options().includes('Tell it: Search'), `with notes on it offers ${options()}`)
press('Escape')
await (await fetch('/api/settings', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({'features.notes': false})})).text()
need(await kept('features.notes') === false, 'notes are still on')
await fresh()
await palette()
await type('tell search')
need(!options().includes('Tell it: Search'), `with notes off it offers ${options()}`)
press('Escape')
await palette()
await type('remove keys')
need(options()[0] === 'Remove Keys', `it offers ${options()}`)
press('Enter')
await until(() => $('said').querySelector('button')?.textContent === 'Undo' && !$('row-one-keys'), 'it is removed, with Undo')
need(posted('/remove') === 1, 'it was not removed once')"""

# A word that only the line "Open …" has finds it, and the chosen line stays chosen when a newer queue moves it.
HELD = PALETTE + """await palette()
await type('open keys')
need(options().join() === 'Open Keys', `for "open keys" it offers ${options()}`)
await type('open')
need(options().includes('Open Keys'), `for "open" it offers ${options()}`)
await type('keys')
need(!options().includes('Open Keys'), `beside the line of the task there is ${options()}`)
press('Escape')
await soon()
const chosen = () => document.querySelector('#palette-list [aria-selected=true]').dataset.id
const before = window.fetch
let runs = ['b'], gone = ''
window.fetch = async (url, options) => {
  if (!String(url).endsWith('/api/queue')) return before(url, options)
  const q = await (await before(url, options)).json()
  q.runs.unshift(...runs.map(id => ({...q.runs[0], id, name: `Other ${id}`, session: id})))
  q.runs = q.runs.filter(r => `pause-${r.id}` !== gone)
  return new Response(JSON.stringify(q))
}
await fresh()
await palette()
await type('pause other')
await until(() => options().includes('Pause Other b'), 'the second running task')
runs = ['c', 'b']
await fresh()
await until(() => options().length === 2, 'the third one')
need(chosen() === 'pause-b', `the chosen line went from pause-b to ${chosen()}`)
press('ArrowUp')
await soon()
press('ArrowDown')
await soon()
need(chosen() === 'pause-b', `the arrows chose ${chosen()}`)
gone = 'pause-b'
await fresh()
await until(() => options().length === 1, 'it left')
need(chosen() === document.querySelector('#palette-list [role=option]').dataset.id, `now ${chosen()} is chosen`)"""

# "Merge" is there only for a PR that was read and can be merged, and asks as its button does.
MERGE_FOUND = PALETTE + """const merges = async () => { await palette(); await type('merge dark'); const found = options().includes('Merge Dark'); press('Escape'); await soon(); return found }
$('row-one-dark').focus()
need(!await merges(), 'Merge is offered for a PR that was never read')
const asked = [], before = window.fetch
window.confirm = text => { asked.push(text); return false }
await go('/queue/one-dark', () => $('merge-one-dark'))
need(await merges(), 'Merge is not offered for a PR that can be merged')
await palette()
await type('merge dark')
press('Enter')
await soon()
need(asked.length === 1 && asked[0].includes('into main?') && !posted('/merge'), `asked ${asked}`)
window.fetch = async (url, options) => String(url).includes('/api/pr?') ? new Response(JSON.stringify({can: false, tone: 'amber', text: 'CI failed.'})) : before(url, options)
await go('/queue', () => $('row-one-dark'))
await go('/queue/one-dark', () => text('#main').includes('CI failed.'))
need(!await merges(), 'Merge is offered for a PR that cannot be merged')"""

# The keys of the queue: J and K, G, and the list of keys with its Esc.
MOVES = PALETTE + """const rows = () => [...document.querySelectorAll('#main a.line, #main button.line')]
await until(() => rows().length > 3, 'rows')
rows()[1].focus()
press('j')
need(document.activeElement === rows()[2], `J went to ${document.activeElement.id}`)
press('k')
need(document.activeElement === rows()[1], 'K did not go back')
rows().at(-1).focus()
press('j')
need(document.activeElement === rows().at(-1), 'J left the last row')
$('group-tasks').click()
await until(() => document.querySelector('#main .box:enabled'), 'the boxes')
document.querySelector('#main .box:enabled').focus()
const first = document.activeElement
press('j')
need(document.activeElement !== first && document.activeElement.matches('.box'), `J went to ${document.activeElement.outerHTML}`)
press('Escape')
await soon()
press('g')
await until(() => location.pathname === '/queue/one-export' && text('h1') === 'Export', `G went to ${location.pathname}`)
press('?', {shiftKey: true})
await soon()
need($('keys-list') && text('#keys-list').includes('Opens the first task that needs you'), 'no list of keys')
press('Escape')
await soon()
need(closed() && location.pathname === '/queue/one-export', `Esc went to ${location.pathname}`)
await go('/add', () => $('f-task'))
$('f-task').focus()
for (const k of ['j', 'g', 'z', '1', '?']) need(press(k, {shiftKey: k === '?'}), `${k} was taken from the field`)
await soon()
need(closed() && location.pathname === '/add' && document.activeElement.id === 'f-task' && !sent.length, `at ${location.pathname}`)
await palette()
need(document.activeElement.id === 'palette-field', 'no palette from a field')
press('Escape')
await soon()
const before = window.fetch
window.fetch = async (url, options) => {
  if (!String(url).endsWith('/api/queue')) return before(url, options)
  const q = await (await before(url, options)).json()
  q.needs = []
  q.tonight = Array.from({length: 30}, (_, i) => ({...q.tonight[0], id: `a-${i}`, name: `A task ${i}`}))
  return new Response(JSON.stringify(q))
}
await go('/queue', () => $('row-two-search'))
await fresh()
await until(() => $('row-a-0'), 'the 30 tasks')
press('g')
await soon()
need(location.pathname === '/queue', `G went to ${location.pathname}`)
await palette()
need(!document.querySelector('[data-id=go-needs]'), 'there is a "Go to" for nothing')
await type('a')
need(options().length === 8, `${options().length} lines`)"""

# 1 and 2 on a decision, which Z leaves, and Z on a task that was removed. With the keys switched off they do nothing.
DECIDES = PALETTE + """await go('/decisions/one-dark/2', () => $('other'))
need($('other').ariaPressed === 'false', 'it is marked already')
press('2')
await until(() => $('other')?.ariaPressed === 'true', 'it is marked')
const decided = posted('/decide')
press('z')
await soon()
need($('other').ariaPressed === 'true' && posted('/decide') === decided && !posted('/restore'), 'Z took back a mark')
press('1')
await until(() => posted('/decide') === decided + 1, 'kept')
need(sent.findLast(([to]) => to === '/api/decide')[1].mark === 'kept', 'another mark')
await go('/queue', () => $('row-one-keys'))
await unfold('one-keys')
$('remove-one-keys').click()
await until(() => localStorage.activity?.includes('/remove') && !$('row-one-keys'), 'removed')
const lines = JSON.parse(localStorage.activity)
localStorage.activity = JSON.stringify(lines.map(l => ({...l, at: l.at - 120000})))
dispatchEvent(new StorageEvent('storage', {key: 'activity'}))
await soon()
document.activeElement.blur()
press('z')
await until(() => $('row-one-keys'), 'Z put it back')
await go('/features', () => $('f-keys'))
$('f-keys').click()
await go('/queue/one-dark', () => $('title'))
const count = sent.length
for (const k of ['j', 'g', 'z', '1', '?']) press(k, {shiftKey: k === '?'})
await soon()
need(location.pathname === '/queue/one-dark' && closed() && sent.length === count, `at ${location.pathname}`)
await palette()
need(document.activeElement.id === 'palette-field', 'no palette')"""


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

    def test_the_graph_of_the_brake_keeps_what_is_pointed_at(self):
        code, said, count = self.shoot("/brake", "--brake", "close", "--look", "dark", "--js", GRAPH)
        self.assertEqual((code, count), (0, 1), said)

    def test_a_failed_reading_of_the_brake_keeps_what_was_chosen(self):
        code, said, count = self.shoot("/brake", "--brake", "close", "--look", "dark", "--js", CHOSEN)
        self.assertEqual((code, count), (0, 1), said)

    def test_the_dots_of_the_statistics_are_reached_by_keyboard(self):
        code, said, count = self.shoot("/stats", "--brake", "stopped", "--look", "dark", "--js", DOTS)
        self.assertEqual((code, count), (0, 1), said)

    def test_the_brake_follows_and_the_rest_works_without_it(self):
        code, said, count = self.shoot("/", "--brake", "stopped", "--look", "dark", "--js", LET_GO)
        self.assertEqual((code, count), (0, 1), said)

    def test_the_bell_shows_what_happened_and_stays_as_it_is_while_open(self):
        code, said, count = self.shoot("/queue/one-dark", "--brake", "stopped", "--look", "dark", "--js", BELL)
        self.assertEqual((code, count), (0, 1), said)

    def test_ready_made_tasks_are_queued_and_taken_back(self):
        self.try_out("/", READY_MADE)

    def test_a_ready_made_task_that_started_is_not_taken_back(self):
        self.try_out("/", MADE_RUNS)

    def test_ready_made_tasks_are_changed_on_their_screen(self):
        self.try_out("/ready", MADE)

    def test_what_is_typed_while_a_ready_made_task_is_saved_stays(self):
        self.try_out("/ready", MADE_LATE)

    def test_ready_made_tasks_are_removed_and_put_back(self):
        self.try_out("/ready", MADE_GONE)

    def test_what_is_typed_is_kept_as_a_ready_made_task(self):
        self.try_out("/add", KEEPS)

    def test_the_overview_fits_a_window(self):
        code, said, count = self.shoot("/", "--look", "dark", "--js", FITS)
        self.assertEqual((code, count), (0, 1), said)

    def test_several_tasks_run_next_to_each_other(self):
        code, said, count = self.shoot("/queue/one-keys", "--look", "dark", "--js", SEVERAL)
        self.assertEqual((code, count), (0, 1), said)

    def onward(self, screen, js):
        code, said, count = self.shoot("--merged", screen, "--look", "dark", "--js", js)
        self.assertEqual((code, count), (0, 1), said)

    def test_a_spec_goes_on_to_its_build_with_the_changes(self):
        self.onward("/queue/one-menu", ONWARD)

    def test_the_offer_works_without_a_mouse(self):
        self.onward("/queue/one-searches-spec", KEYS)

    def test_what_is_typed_while_it_is_sent_stays(self):
        self.onward("/queue/one-searches-spec", ON_ITS_WAY)

    def test_phases_are_ticked_and_queued(self):
        self.onward("/queue/one-searches-spec", PHASES)

    def test_a_group_has_a_list_for_what_comes_next_and_one_for_the_rest(self):
        self.onward("/queue/one-group-tags", GROUPED)

    def test_the_row_of_an_offer_has_its_buttons(self):
        self.onward("/queue", IN_A_ROW)

    def test_a_merge_says_where_changes_can_still_go(self):
        self.onward("/queue/one-maps-spec", MERGES)

    def test_stacked_prs_are_together(self):
        code, said, count = self.shoot("--stacked", "/queue", "--look", "dark", "--js", STACK)
        self.assertEqual((code, count), (0, 1), said)

    def test_stacked_prs_are_merged_together(self):
        code, said, count = self.shoot("--stacked", "/queue/one-share", "--look", "dark", "--js", STACK_MERGED)
        self.assertEqual((code, count), (0, 1), said)

    def try_out(self, screen, js):
        code, said, count = self.shoot(screen, "--look", "dark", "--js", js)
        self.assertEqual((code, count), (0, 1), said)

    def test_a_row_unfolds_in_place(self):
        self.try_out("/", UNFOLDS)

    def test_a_task_goes_on_in_its_session(self):
        code, said, count = self.shoot("--stuck", "/queue", "--look", "dark", "--js", GOES_ON)
        self.assertEqual((code, count), (0, 1), said)

    def test_rows_are_dragged_on_the_queue(self):
        self.try_out("/queue", DRAGS)

    def test_rows_are_dragged_on_the_overview(self):
        self.try_out("/", DRAGS)

    def test_a_slow_answer_never_shows_the_old_order(self):
        self.try_out("/queue", SLOW)

    def test_the_keys_never_move_a_row_out_of_sight(self):
        for screen in ("/", "/queue"):
            with self.subTest(screen):
                self.try_out(screen, FAR)

    def test_a_broken_answer_takes_only_the_screen_away(self):
        self.try_out("/queue", BROKEN)

    def test_a_queue_that_is_behind_is_read_again(self):
        self.try_out("/queue", BEHIND)

    def test_an_unfolded_step_points_down(self):
        self.try_out("/session/two-search", STEP)

    def test_a_press_is_sent_without_the_internet(self):
        self.try_out("/queue", OFFLINE)

    def test_a_group_is_made_and_changed(self):
        self.try_out("/queue", GROUPS)

    def test_a_quick_control_saves_at_once(self):
        self.try_out("/", QUICK)

    def test_a_feature_is_switched_at_once(self):
        self.try_out("/features", FEATURES)

    def test_a_mark_is_changed_on_its_card(self):
        self.try_out("/room", MARKS)

    def test_the_report_is_tabs(self):
        self.try_out("/queue/one-dark", TABS)

    def test_the_way_to_the_decisions_follows_them(self):
        self.try_out("/queue/one-dark", MARKED)

    def test_a_running_task_is_two_tabs(self):
        self.try_out("/queue/two-search", RUNNING)

    def test_a_running_task_is_told_something_and_stopped(self):
        self.try_out("/queue", LIVE)

    def test_an_idea_is_built_put_off_and_left(self):
        self.try_out("/ideas", IDEAS)

    def test_an_idea_that_a_task_wrote_has_its_phases(self):
        self.onward("/ideas", IDEA_OF_A_TASK)

    def test_the_open_sessions(self):
        self.try_out("/sessions", SESSIONS)

    def test_sessions_that_were_adopted(self):
        code, said, count = self.shoot("--adopted", "/sessions", "--look", "dark", "--js", ADOPTED)
        self.assertEqual((code, count), (0, 1), said)

    def test_a_removed_task_is_put_back_and_a_refusal_is_red(self):
        self.try_out("/queue", REMOVED)

    def test_only_the_newest_change_of_the_order_is_undone(self):
        self.try_out("/queue", ORDERED)

    def test_a_group_that_was_joined_or_broken_up_has_no_undo(self):
        self.try_out("/queue", GROUPED_LINES)

    def test_a_new_group_is_undone(self):
        self.try_out("/queue", NEW_GROUP)

    def test_a_note_that_paused_first_is_undone(self):
        self.try_out("/queue/two-search", NOTED)

    def test_escape_closes_the_activity_and_stays_on_the_screen(self):
        self.try_out("/queue/one-dark", ESCAPED)

    def test_taking_back_a_note_leaves_the_pause_of_another_press(self):
        self.try_out("/queue/two-search", PAUSE_STAYS)

    def test_what_a_later_press_overtook_has_no_undo(self):
        self.try_out("/queue", OVERTAKEN)

    def test_a_read_note_and_a_refused_undo_are_offered_no_more(self):
        self.try_out("/queue/two-search", SPENT)

    def test_escape_closes_the_activity_before_it_ends_the_ticking(self):
        self.try_out("/queue", ESCAPED_TICKING)

    def test_what_was_asked_to_run_is_in_progress_until_it_ended(self):
        self.try_out("/queue", RUNS_ON)

    def test_the_activity_keeps_a_day_and_fifty_lines(self):
        code, said, count = self.shoot("/", "/queue", "--look", "dark", "--js", KEPT)
        self.assertEqual((code, count), (0, 2), said)

    def test_the_activity_stays_over_a_reload(self):
        code, said, count = self.shoot("/queue", "/", "--look", "dark", "--js", RELOADED)
        self.assertEqual((code, count), (0, 2), said)

    def test_what_is_typed_finds_and_does_it(self):
        self.try_out("/queue", FINDS)

    def test_the_chosen_line_stays_chosen_and_open_is_found(self):
        self.try_out("/queue", HELD)

    def test_merge_is_found_only_for_a_pr_that_can_be_merged(self):
        self.try_out("/queue", MERGE_FOUND)

    def test_the_keys_move_and_open(self):
        self.try_out("/queue", MOVES)

    def test_the_keys_decide_and_undo_and_can_be_switched_off(self):
        self.try_out("/queue", DECIDES)

    def test_it_says_what_is_wrong(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "x.html"
            file.write_text("<!doctype html><meta name=viewport content=width=device-width><div id=wide style='width:900px'>x</div><p id=p></p>")
            code, said, count = self.shoot("--file", str(file), "--look", "phone", "--js", "confirm('Sure?') && $('p').remove(); $('p').click()")
        self.assertEqual((code, count), (1, 1), said)
        self.assertIn("TypeError", said)  # the question was answered with yes, so it is gone
        self.assertIn("sticks out of the screen: div#wide", said)
