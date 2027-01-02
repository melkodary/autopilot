// What the buttons of this page did, the newest last. It is kept in this browser for a day. Where a line is now isn't kept: it is read
// from the queue that the page has, each time the list is drawn.
import type {Live, Queue} from '../api/server'
import {Store} from './store'
import {moment} from './text'

const KEY = 'activity', DAY = 864e5, MOST = 50, UNDO_FOR = 6e5

/** How a line is taken back: what is posted, and what is said once it is. */
export interface Undo {
  path: string, body: Record<string, unknown>, done: string
  also?: {path: string, body: Record<string, unknown>}  // posted after it, such as the pause of a note that paused first
  members?: string[]  // of the group that was made: it isn't broken up once it has others
  words?: string  // of the note, which go back into the field
}
export interface Line {
  id: string, at: number, path: string, task: string, session?: string, name: string, text: string
  on?: boolean, undo?: Undo, refused?: string
  over?: string  // why a note isn't waiting any more
}

function read(): Line[] {
  try {
    const all: Line[] = JSON.parse(localStorage[KEY])
    return all.filter(l => l && typeof l.id === 'string' && typeof l.at === 'number' && typeof l.path === 'string' && typeof l.name === 'string').filter(l => l.at > Date.now() - DAY).slice(-MOST)
  } catch { return [] }
}
export const activity = new Store({lines: read()})
function keepLines(lines: Line[]) {
  activity.set({lines})
  try { localStorage[KEY] = JSON.stringify(lines) } catch { /* full or not allowed: the list is kept until the tab is closed */ }
}
keepLines(activity.get('lines'))  // without those that are too old
addEventListener('storage', e => { if (e.key === KEY) activity.set({lines: read()}) })  // pressed in another tab

let made = 0
/** `at` is when the button was pressed. */
export function log(line: Omit<Line, 'id'>) {
  const id = `${line.at}-${made++}-${Math.random().toString(36).slice(2, 7)}`
  keepLines([...activity.get('lines'), {...line, id}].slice(-MOST))
  return id
}
export const amend = (id: string, changes: Partial<Line>) => keepLines(activity.get('lines').map(l => l.id === id ? {...l, ...changes} : l))

const RUNS = ['/run', '/retry', '/send', '/solve']
const pauses = (l: Line) => l.path === '/stop' || l.path === '/pause' && !!l.on
/** The first one after it that was done and that `same` holds for. */
const later = (line: Line, lines: Line[], same: (l: Line) => boolean) => lines.slice(lines.indexOf(line) + 1).find(l => !l.refused && same(l))

const pausing = (l: Line, task: string) => l.task === task && (l.path === '/pause' || l.path === '/stop')
/** Whether a pause was pressed for this run and not taken back, which the queue may not have yet. */
export function pauseAsked(run: {id: string, from: number}, lines: Line[]) {
  const last = lines.findLast(l => !l.refused && pausing(l, run.id))
  return !!last && pauses(last) && !last.over && last.at >= run.from
}
/** Whether the pause of its task was pressed again after it. */
export const pausedSince = (line: Line, lines: Line[]) => !!later(line, lines, l => pausing(l, line.task))

/** Whether "Undo" is offered: for a while, and not once something newer would be undone with it. */
export function canUndo(line: Line, lines: Line[], q: Queue | null) {
  if (!line.undo || line.refused || Date.now() - line.at > UNDO_FOR) return false
  if (line.path === '/order') return !later(line, lines, l => l.path === '/order')
  if (line.path === '/tell') return !later(line, lines, l => l.path === '/tell' && l.task === line.task)
  if (line.path === '/pause' || line.path === '/merge-by-itself') {
    // Not once it was stopped or asked to run: that would take the mark of the stop away, or arm a merge of what wasn't seen yet.
    if (line.path === '/pause' && q?.runs.some(r => r.id === line.task && r.from > line.at)) return false
    return !later(line, lines, l => l.task === line.task && (l.path === line.path || l.path === '/stop' || RUNS.includes(l.path)))
  }
  // Breaking up a group that has begun would give up its session.
  if (line.path === '/group') return !q || ![...q.runs, ...q.paused].some(t => t.id === line.task) && !q.needs.some(n => n.task === line.task)
  return true
}

export interface Where { text: string, tone: 'soft' | 'green' | 'amber' | 'red' | 'purple', going: boolean, read?: boolean }

/** Where a line is now. `fresh` is whether nothing was changed since the queue was read. `lives` has what is known of the sessions that got notes. */
export function where(line: Line, lines: Line[], q: Queue | null, fresh: boolean, lives: Record<string, Live | undefined>): Where {
  const at = moment(line.at), is = (text: string, tone: Where['tone'] = 'soft', going = false): Where => ({text, tone, going})
  if (line.refused) return is(line.refused, 'red')
  // A task that ended before the press isn't the end of what was asked for. The ledger has whole seconds.
  const since = (end: number | null | undefined) => end == null ? fresh : end >= line.at - 1000
  const run = q?.runs.find(r => r.id === line.task)
  const ended = () => {
    const need = q!.needs.find(n => n.task === line.task)
    if (need && since(need.sent?.at && need.sent.at > (need.at ?? 0) ? need.sent.at : need.at)) return 'needs you'
    const sent = q!.sent[line.task]?.sent
    if (sent?.failed && sent.at && since(sent.at)) return 'needs you'
    const done = [...q!.onward, ...q!.recent].find(d => d.id === line.task)
    if (done && since(done.at)) return done.how === 'merged' ? 'merged' : 'done'
    return ''
  }
  if (RUNS.includes(line.path)) {
    const asked = `asked ${at}`
    if (later(line, lines, l => RUNS.includes(l.path) && l.task === line.task)) return is(asked)
    if (!q) return is(asked, 'amber', true)
    if (run) return is(`started ${moment(run.from)} · at work`, 'green', true)
    const how = ended()
    if (how) return is(`${asked} · ${how}`, how === 'needs you' ? 'amber' : 'soft')
    if (q.paused.some(t => t.id === line.task) && fresh) return is(`${asked} · paused`)
    if ([...q.tonight, ...q.waiting].some(t => t.id === line.task)) return is(asked, 'amber', true)
    if (q.became[line.task]) return is(`${asked} · ${q.became[line.task]}`)
    return fresh ? is(asked) : is(asked, 'amber', true)
  }
  if (pauses(line)) {
    if (line.over) return is(`${line.over} · ${at}`)
    if (later(line, lines, l => (l.path === '/stop' || l.path === '/pause' || RUNS.includes(l.path)) && l.task === line.task)) return is(at)
    const asked = is(`pauses at its next step · ${at}`, 'amber', true)
    if (!q || run && run.from <= line.at) return asked
    if (run || q.paused.some(t => t.id === line.task)) return is(`paused · ${at}`)
    const how = ended()
    if (how) return is(`${how} · ${at}`)
    return fresh ? is(`paused · ${at}`) : asked
  }
  if (line.path === '/tell') {
    const newer = later(line, lines, l => l.path === '/tell' && l.session === line.session), live = lives[line.session ?? '']
    const note = live?.notes?.find(n => n.at >= line.at - 1000 && (!newer || n.at < newer.at))
    if (note?.read) return {...is(`read ${moment(note.read)}`), read: true}
    if (line.over) return is(`${line.over} · ${at}`)
    if (newer) return is(`replaced by a newer note · ${at}`)
    const unread = is(`sent ${at} · not read yet`, 'amber', true)
    if (!q || q.runs.some(r => r.session === line.session)) return unread
    if (q.paused.some(t => t.id === line.task)) return is(`sent ${at} · it reads this when it goes on`)
    if (!live || !fresh) return unread
    return is(`it ended before reading this · ${at}`)
  }
  const merged = line.path === '/merge' || line.path === '/merge-stack'
  return is(merged ? `${at} · can’t be undone` : at, merged ? 'purple' : 'soft')
}
