// What the server says, and reading it again.
import {$, el} from './dom.js'
import {drawQueue, drawTop} from './list.js'
import {dragging, moves} from './move.js'
import {drawNights, setNights} from './nights.js'

export let program = null, queue = null, usage = null
let version = null

export async function look() {
  try {
    const r = await fetch('/program'), before = JSON.stringify(program)
    if (!r.ok) return
    program = await r.json()
    if (!queue || dragging) return
    // A task started or ended since the queue was read.
    const behind = program.on && (program.kind === 'running') !== !!queue.running && !$('add').open
    if (behind && !loading) load()
    if (before === JSON.stringify(program)) return
    const focused = document.activeElement?.id
    drawTop()
    if (focused && document.activeElement?.id !== focused) $(focused)?.focus({preventScroll: true})
  } catch {}  // load() says so when the page is gone
}

let loading = false

export async function load() {
  const before = moves
  loading = true
  try {
    const n = await fetch('/nights')
    version ??= n.headers.get('X-Version')
    if (version !== n.headers.get('X-Version') && !$('add').open) return location.reload()  // the page itself was updated
    setNights(await n.json())
    if (!dragging) drawNights()
    if (!queue) $('list').replaceChildren(el('p', {className: 'soft'}, 'Reading the queue and checking GitHub\u2026'))
    const r = await fetch('/queue')
    if (!r.ok) throw new Error(await r.text())
    const fresh = await r.json()
    if (before !== moves) return  // worked out before the last move, which loads again
    queue = fresh
    await look()
    drawQueue()
    const u = await fetch('/usage')
    usage = u.ok ? await u.json() : {limits: []}
    drawQueue()
  } catch (err) {
    $('list').replaceChildren(el('h2', {}, 'Can\u2019t load the queue'), el('p', {}, `${err.message}. Check that \u201cautopilot.py page\u201d is still running, then reload.`))
    $('panel').hidden = true
  } finally {
    loading = false
  }
}
