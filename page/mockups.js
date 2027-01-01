// The mockups in a task's PR: the button that opens them, and the screen that shows one.
import {came, here, mockupAt, nightAt, taskAt} from './address.js'
import {nights, queue} from './data.js'
import {draw} from './deck.js'
import {el, icon, link, reading, title, wrong} from './dom.js'
import {find, nightsList} from './side.js'
/** @import {Task} from './server.js' */

const AGAIN = 50000  // the page draws itself every minute, and then reads them again
const lists = {}, asking = new Set()  // {what names the PR: {list: its mockups, or null if they can't be read, at: when, stale: whether another screen was opened since}}
const backs = {}  // {the same: the address of the screen it was opened from}

export function forgetMockups() { for (const kept of Object.values(lists)) kept.stale = true }

/** @param {Task} t */
const number = t => t.pr?.split('/').pop()
const query = (id, pr) => `task=${encodeURIComponent(id)}&pr=${encodeURIComponent(pr)}`

async function read(key) {
  if (asking.has(key)) return
  asking.add(key)
  let list = null
  try {
    const r = await fetch(`/mockups?${key}`)
    list = r.ok ? await r.json() : null
  } catch {}
  asking.delete(key)
  lists[key] = {list: list || lists[key]?.list || null, at: Date.now()}
  draw()
}

// What is known of them now. They are read when a screen opens, and what was known stays until then. With `follow`, they
// are read again while it is open. One that is being looked at must not change under the owner's eyes.
function known(key, follow) {
  const kept = lists[key]
  if (!kept || kept.stale || (follow || !kept.list) && Date.now() - kept.at > AGAIN) read(key)
  return kept
}

/** @param {Task} t */
export function mockupButton(t) {
  const id = t.id ?? t.task, n = t.pr ? known(query(id, number(t)), true)?.list?.length : 0
  return n ? link(`mockup-${id}`, mockupAt(id, number(t)), {className: 'key'}, icon('mockup'), n > 1 ? `View ${n} mockups` : 'View mockup') : null
}

// The screen it was opened from. Else the task's own, in the queue or where it ran, as the queue forgets what was done long ago.
function home(id, pr, key) {
  if (/^#(queue|nights)\/./.test(came)) backs[key] = came
  const ran = (nights || []).flatMap(night => night.tasks.map((t, i) => ({t, at: nightAt(night, i + 1), up: [night.label, nightAt(night)]})))
  const shown = find(queue?.inside?.[id] ?? id) || find(id)
  const run = ran.find(r => r.at === backs[key] && r.t.task === id) || !(shown && number(shown.t) === pr) && ran.findLast(r => r.t.task === id && number(r.t) === pr)
  return run ? [run.up, [run.t.name, run.at]] : [['Queue', '#queue'], [shown?.t.name || 'A task', taskAt(id)]]
}

// Whether the mockup has the keys: the page then hears none, not even Escape.
const keys = () => { document.documentElement.dataset.keys = document.activeElement?.id === 'mockup' ? 'mockup' : '' }
addEventListener('blur', keys)
addEventListener('focus', keys)
addEventListener('focusin', keys)

const file = path => path.replace(/^(.*\/)?mockups\//i, '').replace(/\.html$/i, '')

export function mockupScreen(id, pr, n) {
  const key = query(id, pr), kept = known(key), list = kept?.list, at = /^[1-9]\d*$/.test(n) ? n - 1 : -1, one = list?.[at], up = home(id, pr, key)
  const other = main => ({trail: [...up, ['Mockup', here]], side: [nightsList()], main})
  if (!one) {
    if (!kept || asking.has(key)) return other(reading('Looking for the mockup', 'Asking GitHub\u2026'))
    return other(wrong(list ? 'There is no such mockup in this task\u2019s PR.' : 'GitHub can\u2019t be read now, so the mockup can\u2019t be shown.', link('to-task', up.at(-1)[1], {className: 'key'}, 'Back to the task')))
  }
  return {full: true, trail: [...up, [list.length > 1 ? `Mockup ${at + 1} of ${list.length}` : 'Mockup', here]], lines: {all: list.map((_, i) => mockupAt(id, pr, i + 1)), at}, main: [
    el('div', {className: 'shown'}, title(file(one.path), 'sr'), list.length > 1 ? list.map((m, i) => link(`mockup-${i + 1}`, mockupAt(id, pr, i + 1), {className: 'key', 'aria-current': i === at ? 'page' : null}, file(m.path))) : null),
    // It is code that a worker wrote. Without `allow-same-origin`, it can't reach this page or what it can do.
    el('iframe', {id: 'mockup', title: `Mockup: ${file(one.path)}`, sandbox: 'allow-scripts', src: `/mockup?${key}&blob=${one.blob}`})]}
}
