// Changing the order of the tasks that are next.
import {here} from './address.js'
import {load, queue} from './data.js'
import {draw} from './deck.js'
import {$, el, icon, post, say} from './dom.js'
import {MOST} from './home.js'
import {LIMIT, all} from './queue.js'
import {find} from './side.js'
/** @import {Task} from './server.js' */

export let moves = 0, sending = Promise.resolve(), dragging = false

export const sentFirst = () => queue.tonight.filter(t => t.changes).length  // changes that were sent go before the tasks that can be moved
const place = id => queue.tonight.findIndex(t => t.id === id)

export function move(id, to) {  // to: its place among the other tasks that are ready
  const q = queue, at = place(id), t = q.tonight[at]
  to = Math.max(to, sentFirst())
  if (!t || at === to) return
  // Shown at once: working out the queue again takes seconds.
  q.tonight.splice(at, 1)
  q.tonight.splice(to, 0, t)
  if (to >= LIMIT.next) all.next = true  // never moved out of sight
  draw()
  const mine = ++moves
  const tasks = q.tonight.filter(x => !x.changes).map(x => x.id)
  say(`${t.name} is now number ${place(id) + 1}.`)
  sending = sending.then(async () => {
    const problem = await post('/order', {tasks})
    if (problem) say(problem)
    if (mine === moves) load()
  })
}

// A list whose rows can be moved: the id of its element, its tasks, the first place one can get, and what moves it.
const NEXT = {at: 'tonight', tasks: () => queue.tonight, least: sentFirst, move}
// The tasks of a group, in the order they are done.
const tasksOf = group => ({at: 'members', tasks: () => find(group)?.t.group || [], least: () => 0, move: (id, to) => arrange(group, id, to)})

function arrange(group, id, to) {
  const list = find(group)?.t.group || [], at = list.findIndex(m => m.id === id)
  if (at < 0 || at === to) return
  const [m] = list.splice(at, 1)
  list.splice(to, 0, m)
  draw()
  const mine = ++moves, tasks = list.map(x => x.id)
  say(`${m.name} is now number ${to + 1} of ${list.length}.`)
  sending = sending.then(async () => {
    let got = tasks
    const problem = await post('/arrange', {task: group, tasks}, said => { got = JSON.parse(said) })
    if (problem) say(problem)
    else if (mine === moves && got.join() !== tasks.join()) say(`What one of them runs after goes first, so the order is: ${got.map(x => list.find(m => m.id === x)?.name || x).join(', ')}.`)
    if (mine === moves) load()
  })
}

function drag(line, id, event) {
  if (event.button || dragging) return
  const grip = event.currentTarget, row = grip.closest('li'), list = $(line.at), others = [...list.children].filter(li => li !== row)
  const at = line.tasks().findIndex(t => t.id === id), from = event.clientY + scrollY
  let y = event.clientY, to = at
  dragging = true
  grip.setPointerCapture(event.pointerId)
  row.classList.add('dragged')
  const clear = () => others.forEach(li => li.classList.remove('drop-before', 'drop-after'))
  function follow() {
    if (!dragging) return
    if (y < 60) scrollBy(0, -10)
    else if (y > innerHeight - 60 && row.getBoundingClientRect().bottom < document.documentElement.scrollHeight - scrollY) scrollBy(0, 10)
    row.style.transform = `translateY(${y + scrollY - from}px)`
    clear()
    to = Math.max(line.least(), others.filter(li => { const box = li.getBoundingClientRect(); return y > box.top + box.height / 2 }).length)
    if (to !== at) others[to] ? others[to].classList.add('drop-before') : others.at(-1).classList.add('drop-after')
    requestAnimationFrame(follow)
  }
  function end(drop) {
    if (!dragging) return
    dragging = false
    removeEventListener('keydown', escape, true)
    grip.onpointermove = grip.onpointerup = grip.onpointercancel = null
    clear()
    row.classList.remove('dragged')
    row.style.transform = ''
    if (drop && to !== at) line.move(id, to)
    else draw()  // whatever arrived meanwhile
  }
  const escape = e => { if (e.key === 'Escape') { e.preventDefault(); end(false) } }
  addEventListener('keydown', escape, true)
  grip.onpointermove = e => { y = e.clientY }
  grip.onpointerup = () => end(true)
  grip.onpointercancel = () => end(false)
  follow()
}

function moveByKey(line, id, event) {
  const by = {ArrowUp: -1, ArrowDown: 1}[event.key], all = line.tasks(), at = all.findIndex(t => t.id === id)
  if (!by || dragging) return
  event.preventDefault()
  if (here === '#' && at + by >= MOST && queue.tonight[at + by]) return say('The overview shows only the first ones. Open the queue to move it further down.')
  if (all[at + by]) line.move(id, at + by)
}

// The handle of a row, if its task can be moved: it is ready, and there is another one that can.
/** @param {Task} t */
export function grip(t) {
  if (!t.ready || t.changes || queue.tonight.filter(x => !x.changes).length < 2) return null
  return handle(NEXT, t)
}
export const gripIn = (group, m) => handle(tasksOf(group), m)
/** @param {Task} t */
function handle(line, t) {
  const label = `Move ${t.name}: drag it, or use the up and down arrow keys`
  return el('button', {className: 'icon grip', id: `move-${t.id}`, title: label, ariaLabel: label, onpointerdown: e => drag(line, t.id, e), onkeydown: e => moveByKey(line, t.id, e)}, icon('move'))
}
