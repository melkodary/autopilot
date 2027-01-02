// The whole queue, in groups.
import {useLayoutEffect, useState, type ReactNode} from 'react'
import {flushSync} from 'react-dom'
import {useLocation, useNavigationType} from 'react-router'
import {queueNow, useChecking, useMarks, useProgram, useQueue, useTrouble} from '../../api/queries'
import type {Queue as Answer, Task} from '../../api/server'
import {useNextDrag} from '../../hooks/useNextDrag'
import {$, closing, taskAt} from '../../lib/place'
import {HOW_TO_ADD, ago, date, several} from '../../lib/text'
import {Count, Panel, Reading, Title, Wrong} from '../../parts/Basics'
import {AdoptedRow} from '../../parts/Adopted'
import {BrakePanel} from '../../parts/Brake'
import {Label} from '../../parts/Chip'
import {Front} from '../../parts/Front'
import {LivePanel} from '../../parts/Live'
import {became} from '../../parts/Merge'
import {QuickPanel} from '../../parts/Quick'
import {RoomPanel} from '../../parts/Room'
import {Row, type Says} from '../../parts/Row'
import {Blank, RunningPanel, goesOn, turn, underNeed} from '../../parts/Running'
import {Screen} from '../../parts/Screen'
import {NeedRows} from '../../parts/Stack'
import {under, word} from '../../parts/steps'
import {doing} from '../../state'
import {membersOf, placed, rows, type Kind, type NeedRow, type Placed, type Rows} from '../../tasks'
import {AboutGroups, GroupBar, GroupButton, TickRow} from './Grouping'
import {grouping, list} from './ticked'
import s from './Queue.module.css'

const LIMIT: Partial<Record<Kind, number>> = {next: 10, waiting: 6, ready: 6}
const ALL: Kind[] = ['running', 'needs', 'next', 'paused', 'waiting', 'ready', 'done']

const matches = (t: {name: string, repo: string}, repo: string, words: string) => (!repo || t.repo === repo) && t.name.toLowerCase().includes(words.trim().toLowerCase())
const inLine = (groups: Rows) => [...groups.running, ...groups.paused, ...groups.next, ...groups.waiting]

/** Makes sure that a group, or the task at this address, isn't hidden. */
function reveal(kind: string | null, address?: string) {
  const q = queueNow()
  if (!q) return
  const groups = rows(q), at = (t: Task) => matches(t, list.get('repo'), list.get('words'))
  if (kind && kind in groups && !(groups[kind as Kind] as Task[]).some(at)) list.set({repo: '', words: ''})
  for (const k of ALL) if ((groups[k] as Task[]).filter(at).findIndex(t => taskAt(t.id) === address) >= (LIMIT[k] ?? Infinity)) list.put('all', k, true)
}

/** What stands before a task's name, under it and after it. */
function says({kind, t}: Placed, queue: Answer, program: ReturnType<typeof useProgram>): Says {
  switch (kind) {
    case 'needs': return {first: <Label>{t.kind}</Label>, under: underNeed(t), last: t.at ? ago(t.at) : ''}
    case 'next': return {first: <span className="n">{queue.tonight.findIndex(x => x.id === t.id) + 1}</span>, under: t.note || membersOf(t)?.map(m => m.name).join(' · '), last: turn(t, queue, program)}
    case 'paused': return {under: goesOn(t, queue, program) ? `${t.note}. Goes on ${goesOn(t, queue, program)}` : t.note}
    case 'waiting': return {under: t.note}
    case 'ready': return {first: <span className="kind soft">{word(t)}</span>, under: under(t), last: `merged, ${date(t.at)}`}
    case 'done': return {last: `${became(t)}, ${date(t.at)}`}
    case 'running': return {}
  }
}

function Group({kind, name, tasks, filtered}: {kind: Exclude<Kind, 'running'>, name: string, tasks: Task[], filtered: boolean}) {
  const queue = useQueue()!, program = useProgram(), choosing = grouping.use('ticking'), all = list.use('all')[kind], limit = LIMIT[kind] ?? Infinity
  doing.use('starting')
  useMarks()
  const some = (!choosing || kind === 'ready') && !all && tasks.length > limit + 2 ? tasks.slice(0, limit) : tasks  // never hides just one or two
  const drag = useNextDrag(some.length, to => {
    if (to >= some.length) list.put('all', kind, true)  // never moved out of sight
    return false
  })
  const ticks = choosing && ['next', 'paused', 'waiting'].includes(kind), isNext = kind === 'next'
  const draw = (t: Task): ReactNode => {
    const of = {kind, t} as Placed, face = says(of, queue, program)
    return ticks ? <TickRow key={t.id} t={t as never} queue={queue} {...face} /> : <Row key={t.id} t={t} {...face} grip={isNext && !filtered ? drag.grip(t) : null} className={isNext ? drag.look(t.id) : ''}><Front of={of} /></Row>
  }
  function showAll() {
    flushSync(() => list.put('all', kind, true))
    $(`group-${kind}`)?.closest('section')?.querySelectorAll<HTMLElement>('.lines .line')[limit]?.focus()
  }
  return <Panel className={`group ${kind === 'needs' ? 'alert' : ''}`}><div className="head"><h2 id={`group-${kind}`} tabIndex={-1}>{name}</h2><Count>{tasks.length}</Count>
    {isNext ? <span className="push"><span className="soft">{ticks ? 'Tick the tasks that go together' : !drag.movable ? '' : filtered ? 'Clear the filter to change the order' : 'Drag to change the order'}</span><GroupButton /></span> : null}</div>
    {isNext ? <ol className="lines" id="tonight" ref={drag.list}>{some.map(draw)}</ol> : <ul className="lines">{kind === 'needs' ? <NeedRows list={some as NeedRow[]} draw={draw as (t: NeedRow) => ReactNode} merges /> : some.map(draw)}</ul>}
    {some.length < tasks.length ? <p className="head"><button className="link" id={`all-${kind}`} onClick={showAll}>Show {tasks.length - some.length} more</button></p> : null}</Panel>
}

function Groups({queue}: {queue: Answer}) {
  const repo = list.use('repo'), words = list.use('words'), filtered = !!(repo || words), groups = rows(queue), line = inLine(groups), everything = placed(groups, ALL).map(({t}) => t as Task), match = (t: Task) => matches(t, repo, words)
  const own = queue.adopted ?? [], ownFound = own.filter(t => matches(t, repo, words)), all = [...everything, ...own]
  if (!all.length) return <Reading what="The queue is empty">{HOW_TO_ADD}</Reading>
  const small = line.length < 10 && !filtered, needs = groups.needs.length, found = (kind: Kind) => (groups[kind] as Task[]).filter(match)
  const group = (kind: Exclude<Kind, 'running'>, name: string) => found(kind).length ? <Group key={kind} kind={kind} name={name} tasks={found(kind)} filtered={filtered} /> : null
  function clear() {
    flushSync(() => list.set({repo: '', words: ''}))
    $('words')?.focus()
  }
  return <>
    <div className={`row ${s.find}`}><Title className="grow">Queue</Title><input type="search" id="words" placeholder="Find a task" aria-label="Find a task" autoComplete="off" hidden={small} value={words} onChange={e => list.set({words: e.target.value})} /></div>
    <div className="row" role="group" aria-label="Show one repo" hidden={small}>{['', ...queue.form.repos.filter(r => r === repo || all.some(t => t.repo === r))].map(r =>
      <button key={r} className="key pill" id={`repo-${r}`} aria-pressed={r === repo} onClick={() => list.set({repo: r})}>{r ? <>{r}<span className="mono">{line.filter(t => t.repo === r).length}</span></> : 'All repos'}</button>)}</div>
    <p className="soft">{line.length ? `${several(line.length, 'task')} in line` : 'No task is in line'}{needs ? `, and ${needs} ${needs === 1 ? 'needs' : 'need'} you.` : '.'}</p>
    <RunningPanel list={groups.running.filter(match)} />
    {group('needs', 'Needs you')}
    {group('next', 'Next') ?? (filtered ? null : <Panel><div className="head"><h2 id="group-next" tabIndex={-1}>Next</h2><span className="push"><GroupButton /></span></div><p className="body">Nothing is ready to run.</p></Panel>)}
    {group('paused', 'Paused')}{group('waiting', 'Waiting')}
    {ownFound.length ? <Panel className="group"><div className="head"><h2 id="group-adopted" tabIndex={-1}>Adopted</h2><Count>{ownFound.length}</Count><span className="push soft">Your own sessions. They are never in line</span></div>
      <ul className="lines">{ownFound.map(t => <AdoptedRow key={t.id} id={t.id} t={t} name={t.name} repo={t.repo} session={t.session} />)}</ul></Panel> : null}
    {group('ready', 'Ready to spec or build')}{group('done', 'Recently done')}
    {everything.some(match) || ownFound.length ? null : <Panel className="body stack"><p>No task matches.</p><div><button className="key" id="clear" onClick={clear}>Clear the filter</button></div></Panel>}
    <GroupBar /></>
}

export function Queue() {
  const queue = useQueue(), checking = useChecking(), trouble = useTrouble(), choosing = grouping.use('ticking'), {pathname, state, key} = useLocation(), back = useNavigationType() === 'POP'
  const asked: string | null = back ? null : state?.aim ?? null, [aim, setAim] = useState<{key: string, kind: string | null}>({key: '', kind: null})
  useState(() => {  // before it is drawn for the first time, so that the focus finds the row you came from
    const from = closing(pathname, back)
    if (from && !asked) reveal(null, from)
  })
  useLayoutEffect(() => {
    if (!asked) return
    reveal(asked)
    setAim({key, kind: asked})
  }, [key])
  // Goes to the group that was asked for, once it is there.
  useLayoutEffect(() => {
    if (!aim.kind || aim.key !== key) return
    const group = $(`group-${aim.kind}`)
    if (group) {
      group.scrollIntoView()
      group.focus({preventScroll: true})
    } else $('title')?.focus()
    if (group || !checking) setAim({key, kind: null})
  })
  return <Screen trail={[['Queue', '/queue']]} side={<><LivePanel />{choosing ? <AboutGroups /> : <QuickPanel />}<RoomPanel /><BrakePanel /></>}>
    {queue ? <Groups queue={queue} /> : checking ? <><Title>Queue</Title><Blank /></> : <Wrong>{trouble ? 'The queue can’t be read now.' : 'There is no queue.'}</Wrong>}</Screen>
}
