// The top: the one switch, what autopilot does now, the bell, and dark or light.
import {Fragment, useState, useSyncExternalStore, type ReactNode} from 'react'
import {switchAuto} from '../api/actions'
import {countdown, look, running, upNext, useProgram, useQueue} from '../api/queries'
import type {Run} from '../api/server'
import {taskAt} from '../lib/place'
import {several, since, upper} from '../lib/text'
import {To} from '../parts/Basics'
import {Icon} from '../parts/Icon'
import {Activity} from './Activity'
import {Bell} from './Bell'

/** Whether autopilot starts tasks by itself. Each task has its own buttons to run or pause it. */
function Switch() {
  const program = useProgram(), [busy, setBusy] = useState(false)
  async function press() {
    if (busy) return
    setBusy(true)
    await switchAuto()
    setBusy(false)
    void look()
    setTimeout(look, 6000)  // by then it has looked again too
  }
  return <button className="switch" id="auto" role="switch" aria-checked={!!program?.auto} aria-label="Autopilot" disabled={!program?.on} title={program?.on ? 'Whether autopilot starts tasks by itself' : undefined} onClick={press}>{program?.auto ? 'On' : 'Off'}</button>
}

const Task = ({t, children = t.name}: {t: {id: string, name: string}, children?: ReactNode}) => <To id={`now-${t.id}`} to={taskAt(t.id)}>{children}</To>

/** What the running tasks do. Three or more are only counted, with the way to all of them. */
function Works({list}: {list: Run[]}) {
  const at = list.filter(t => !t.pausing), ending = list.filter(t => t.pausing), its = ending.length > 1 ? 'their' : 'its', all = (n: number) => <To id="now-tasks" to="/queue" aim="running">{several(n, 'task')}</To>
  if (list.length > 2) return !at.length ? <>Pausing {all(ending.length)} at {its} next step</> : <>Working on {all(at.length)}{ending.length ? `, pausing ${ending.length}` : ''}</>
  const verb = (t: Run) => t.conflict ? 'resolving the conflicts of ' : t.changes ? 'making ' : 'working on '
  return <>{at.map((t, i) => <Fragment key={t.id}>{i ? ', and ' : ''}{i && verb(at[0]) === verb(t) ? '' : i ? verb(t) : upper(verb(t))}{t.changes && !t.conflict ? `${several(t.changes, 'change')} to ` : ''}<Task t={t}>{t.changes ? t.of : t.name}</Task>, for {since(t.from)}</Fragment>)}
    {at.length && ending.length ? '. ' : ''}{ending.length ? <>Pausing {ending.map((t, i) => <Fragment key={t.id}>{i ? ' and ' : ''}<Task t={t} /></Fragment>)} at {its} next step</> : ''}</>
}

/** What autopilot does now, and what comes next. */
function State() {
  const program = useProgram(), queue = useQueue(), next = upNext(queue), list = running(queue), soon = countdown(program), {on, auto, kind, text = ''} = program ?? {}
  if (list.length) return <><Works list={list} />{!on || auto ? '' : `. Nothing starts after ${list.length > 1 ? 'them' : 'it'}`}</>
  if (!program) return ''
  if (kind === 'running') return !queue ? 'Working on a task' : 'Starting a task'
  if (!on) return 'Not set up to start tasks by itself. For that, run “python3 autopilot.py on”'
  if (kind === 'stopped') return `${text.replace('Stopped itself:', 'It switched itself off, because')}. Nothing starts by itself`
  if (!auto) return 'Nothing starts by itself'
  if (kind !== 'waiting' || !next) return text
  return <>Next: <Task t={next} />{soon ? `, ${soon}` : `. ${text}`}</>
}

// Dark or light: as the Mac is set, until the button says otherwise.
const system = matchMedia('(prefers-color-scheme:dark)'), themes = new Set<() => void>()
const tell = () => { for (const one of themes) one() }
system.onchange = tell
addEventListener('storage', tell)  // changed in another tab
const theme = () => localStorage.theme || (system.matches ? 'dark' : 'light')
function Theme() {
  const now = useSyncExternalStore(one => { themes.add(one); return () => { themes.delete(one) } }, theme), other = now === 'dark' ? 'light' : 'dark', text = `Switch to ${other} mode`
  document.documentElement.dataset.theme = localStorage.theme || ''
  function press() {
    if (other === (system.matches ? 'dark' : 'light')) localStorage.removeItem('theme')  // back to what the Mac is set to: follow it again
    else localStorage.theme = other
    tell()
  }
  return <button className="icon" id="theme" title={text} aria-label={text} onClick={press}><Icon what={other} /></button>
}

export const Top = () => <header className="top"><To className="brand" id="brand" to="/"><img src="/icon.svg" alt="" width="28" height="28" /><span>Autopilot</span></To>
  <span id="switch"><Switch /></span><p className="now" id="now"><span><State /></span></p>
  <To className="act" id="add-task" to="/add"><Icon what="add" />Add a task</To><Bell /><Theme /><Activity /></header>
