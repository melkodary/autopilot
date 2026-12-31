// What the server says, and reading it again.
import {$, el} from './dom.js'
import {drawQueue, drawTop} from './list.js'
import {dragging, moves} from './move.js'
import {drawNights, setNights} from './nights.js'

export let program = null, queue = null, usage = null, old = false  // old: the queue is the one from last time
let version = null

export async function look() {
  try {
    const r = await fetch('/program'), before = JSON.stringify(program)
    if (!r.ok) return
    program = await r.json()
    if (dragging) return
    // A task started or ended since the queue was read.
    const behind = queue && program.on && (program.kind === 'running') !== !!queue.running && !$('add').open
    if (behind && !loading) load()
    if (before === JSON.stringify(program)) return
    const focused = document.activeElement?.id
    drawTop()
    if (focused && document.activeElement?.id !== focused) $(focused)?.focus({preventScroll: true})
  } catch {}  // load() says so when the page is gone
}

// Working out the queue takes seconds, most of them for GitHub. Until then the page shows it as it was last time.
function lastTime() {
  try {
    const kept = JSON.parse(localStorage.queue || 'null')
    if (kept?.version !== version) return  // another version of the page may have kept it in another form
    queue = kept.queue
    if (program?.kind !== 'running') queue.running = null
    old = true
  } catch {}
}
function keep() {
  try { localStorage.queue = JSON.stringify({version, queue}) } catch {}  // no room: the next visit starts blank
}
const blank = () => el('section', {className: 'group blank'}, el('p', {className: 'soft', style: 'padding-bottom:10px'}, 'Reading the queue and checking GitHub\u2026'),
  el('ul', {ariaHidden: 'true'}, [55, 40, 65, 48].map(wide => el('li', {}, el('i', {style: 'width:64px'}), el('i', {style: `width:${wide}%`})))))

let loading = false
async function readUsage() {
  try {
    const u = await fetch('/usage')
    usage = u.ok ? await u.json() : {limits: []}
  } catch { usage ??= {limits: []} }
  if (!dragging) drawTop()
}
export async function load() {
  const before = moves
  loading = true
  try {
    // Each part shows as soon as it is there.
    const reading = fetch('/queue')
    reading.catch(() => {})  // said below
    readUsage()
    const [n] = await Promise.all([fetch('/nights'), look()])
    version ??= n.headers.get('X-Version')
    if (version !== n.headers.get('X-Version') && !$('add').open) return location.reload()  // the page itself was updated
    setNights(await n.json())
    if (!dragging) drawNights()
    if (!queue) {
      lastTime()
      if (queue) drawQueue()
      else $('list').replaceChildren(blank())
    }
    const r = await reading
    if (!r.ok) throw new Error(await r.text())
    const fresh = await r.json()
    while (dragging) await new Promise(done => setTimeout(done, 100))  // the drop needs the queue it began with
    if (before !== moves) return  // worked out before the last move, which loads again
    queue = fresh
    old = false
    $('trouble').hidden = true
    keep()
    await look()
    drawQueue()
  } catch (err) {
    if (!queue) $('list').replaceChildren()
    $('trouble').hidden = false
    $('trouble').textContent = `Can\u2019t load the queue${queue ? ', so this is how it was before' : ''}. ${err.message}. Check that \u201cautopilot.py page\u201d is still running, then reload.`
    if (old) { old = false; drawTop() }
  } finally {
    loading = false
  }
}
