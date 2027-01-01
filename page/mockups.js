// The mockups in a task's PR: the button that opens them, and the screen that shows one.
import {here, mockupAt, nightAt, taskAt} from './address.js'
import {nights, queue} from './data.js'
import {draw} from './deck.js'
import {el, icon, link, reading, title, wrong} from './dom.js'
import {find, tiles} from './side.js'

const AGAIN = 50000  // the page draws itself every minute, and then tries again what could not be read
const lists = {}, asking = new Set()  // {task: {list: its mockups, or null if they can't be read, at: when, stale: whether another screen was opened since}}

export function forgetMockups() { for (const kept of Object.values(lists)) kept.stale = true }

async function read(id) {
  if (asking.has(id)) return
  asking.add(id)
  let list = null
  try {
    const r = await fetch(`/mockups?task=${encodeURIComponent(id)}`)
    list = r.ok ? await r.json() : null
  } catch {}
  asking.delete(id)
  lists[id] = {list: list || lists[id]?.list || null, at: Date.now()}
  draw()
}

// What is known of them now. They are read when a screen opens, and what was known stays until then.
function known(id) {
  const kept = lists[id]
  if (!kept || kept.stale || !kept.list && Date.now() - kept.at > AGAIN) read(id)
  return kept
}

export function mockupButton(t) {
  const id = t.id ?? t.task, n = t.pr ? known(id)?.list?.length : 0
  return n ? link(`mockup-${id}`, mockupAt(id), {className: 'key'}, icon('mockup'), n > 1 ? `View ${n} mockups` : 'View mockup') : null
}

// The task's own screen: in the queue, or else where it ran, as the queue forgets what was done long ago.
function home(id) {
  const shown = find(queue?.inside?.[id] ?? id) || find(id)
  if (!shown) {
    for (const night of nights || []) {
      const at = night.tasks.findLastIndex(t => t.task === id)
      if (at >= 0) return [[night.label, nightAt(night)], [night.tasks[at].name, nightAt(night, at + 1)]]
    }
  }
  return [['Queue', '#queue'], [shown?.t.name || 'A task', taskAt(id)]]
}

const file = path => path.replace(/^(.*\/)?mockups\//i, '').replace(/\.html$/i, '')

export function mockupScreen(id, number = '1') {
  const kept = known(id), list = kept?.list, at = /^[1-9]\d*$/.test(number) ? number - 1 : -1, one = list?.[at], up = home(id)
  const other = main => ({trail: [...up, ['Mockup', here]], side: [tiles()], main})
  if (!one) {
    if (!kept || asking.has(id)) return other(reading('Looking for the mockup', 'Asking GitHub\u2026'))
    return other(wrong(list ? 'There is no such mockup in this task\u2019s PR.' : 'GitHub can\u2019t be read now, so the mockup can\u2019t be shown.', link('to-task', up.at(-1)[1], {className: 'key'}, 'Back to the task')))
  }
  return {full: true, trail: [...up, [list.length > 1 ? `Mockup ${at + 1} of ${list.length}` : 'Mockup', here]], lines: {all: list.map((_, i) => mockupAt(id, i + 1)), at}, main: [
    el('div', {className: 'shown'}, title(file(one.path), 'sr'), list.length > 1 ? list.map((m, i) => link(`mockup-${i + 1}`, mockupAt(id, i + 1), {className: 'key', 'aria-current': i === at ? 'page' : null}, file(m.path))) : null),
    // It is code that a worker wrote. Without `allow-same-origin`, it can't reach this page or what it can do.
    el('iframe', {id: 'mockup', title: `Mockup: ${file(one.path)}`, sandbox: 'allow-scripts', src: `/mockup?task=${encodeURIComponent(id)}&blob=${one.blob}`})]}
}
