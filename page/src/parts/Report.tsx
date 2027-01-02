// What a worker reported, the same for a night and for the queue: a tab for each part, and the panels beside it.
import type {ReactNode} from 'react'
import type {Ran, Run, Section} from '../api/server'
import {useMockups} from '../api/queries'
import {mockupAt, sessionAt, usedAt} from '../lib/place'
import {say} from '../lib/say'
import {clock, date, several} from '../lib/text'
import {chooseTab, view} from '../state'
import {Count, Facts, Head, Outside, Panel, Small, To} from './Basics'
import {useProgress, type Decided} from './decisions'
import {Icon, type IconName} from './Icon'
import {offered} from './steps'
import {typeName} from './types'

/** A line with an icon, a title and a note, which opens to show the rest: a task of a group, or one of several runs. `of` names it. */
export function Fold({of, name = '', what, title, note, children}: {of: string | number, name?: string, what: IconName, title: ReactNode, note?: ReactNode, children: ReactNode}) {
  const key = `${of} ${name} ${what}`, open = view.use('folds')[key] ?? false  // one that was opened stays so on another screen
  return <details className="part" open={open} onToggle={e => { if (e.currentTarget.open !== open) view.put('folds', key, e.currentTarget.open) }}>
    <summary className="fold" id={`part-${what}-${of}`}><Icon what="go" className="turn" /><Icon what={what} /><h2>{title}</h2><small>{note}</small></summary>{children}</details>
}

/** One part of a report, which is a tab. */
export type Part = {what: string, name: string, count?: ReactNode, inside: ReactNode}
/** One with nothing in it has no tab. */
const ofPoints = (what: string, name: string, count: ReactNode, points: ReactNode[]): Part | null => points.length ? {what, name, count, inside: <ul>{points}</ul>} : null

export const Point = ({what, tone, text, more, word, after}: {what: IconName, tone: string, text: ReactNode, more?: ReactNode, word?: string, after?: ReactNode}) => <li><Icon what={what} className={tone} />
  <div>{word ? <em className={tone}>{word}: </em> : null}{text}{more ? <small>{more}</small> : null}{after}</div></li>

const RESULTS: Record<string, [tone: string, word: string]> = {failed: ['red', 'Failed'], 'not run': ['amber', 'Not run'], passed: ['green', ''], '': ['soft', '']}

function checks({checks: list}: Decided) {
  const order = Object.keys(RESULTS), counts = order.slice(0, 3).map(r => [list.filter(c => c.result === r).length, r] as const).filter(c => c[0]), bad = counts.filter(([, r]) => r !== 'passed')
  return ofPoints('checks', 'Checks', bad.length ? bad.map(([n, r], i) => <span key={r}>{i ? ', ' : ''}<span className={RESULTS[r][0]}>{n} {r}</span></span>) : list.length,
    [...list].sort((a, b) => order.indexOf(a.result) - order.indexOf(b.result)).map((c, i) =>
      <Point key={i} what={c.result || 'dot'} tone={RESULTS[c.result][0]} text={c.what} more={c.note} word={RESULTS[c.result][1]} after={c.result === 'passed' ? <span className="sr"> (passed)</span> : null} />))
}

/** How far the owner is with the decisions, and the way to them. */
function HowFar({t}: {t: Decided}) {
  const far = useProgress(t)
  return far && <div className="row"><span className="grow small soft">{far.text}</span><To id="decide" to={far.to} className="key">{far.label}<Icon what="go" /></To></div>
}
/** A finished task has a card for each decision, and the way to them is above the list. */
function decisions(t: Decided): Part | null {
  return !t.decisions.length ? null : {what: 'decisions', name: 'Decisions', count: t.decisions.length, inside: <><p className="soft">What it decided without you.</p>
    {t.cards ? <HowFar t={t} /> : null}
    <ul>{t.decisions.map((d, i) => <Point key={i} what="dot" tone="soft" text={d.what} more={<>{d.why}<span style={{display: 'block'}}>If you disagree{d.size ? `, a ${d.size} change` : ''}: {d.if_you_disagree}</span></>} />)}</ul></>}
}

const WORDS: Record<string, string> = {Done: 'green', Question: 'amber', 'Partly done': 'soft', 'Back in line': 'soft'}
const Commit = ({pr, sha}: {pr: string | null, sha: string}) => pr ? <Outside id={`commit-${sha}`} to={`${pr}/commits/${sha}`} className="link mono">{sha.slice(0, 7)}</Outside> : <span className="mono">{sha.slice(0, 7)}</span>
const SectionFold = ({t, s, of}: {t: Decided, s: Section, of: string | number}) => <Fold of={`${of}-${s.id}`} name={s.name} what="dot" title={s.name}
  note={<>{typeName(s.type) ? <span className="soft">{typeName(s.type)} · </span> : null}<span className={WORDS[s.word] || 'red'}>{s.word}</span></>}>
  {s.built ? <p>{s.built}</p> : null}
  {s.unmarked ? <p className="small amber">It says it is done, but no commit on the branch is marked as this task’s.</p> : null}
  {s.ask ? <p><b className="amber">It asks: </b>{s.ask}</p> : null}
  {s.changes.length ? <ul>{s.changes.map((c, i) => <Point key={i} what="dot" tone="soft" text={c} />)}</ul> : null}
  {s.branch ? <p className="small soft">Left out, and kept on the branch <span className="mono">{s.branch}</span></p> : null}
  {s.commits.length ? <p className="small soft">Commits: {s.commits.map((c, i) => <span key={c}>{i ? ' ' : ''}<Commit pr={t.pr} sha={c} /></span>)}</p> : null}</Fold>

/** The conflicts that a follow-up solved, or left to the owner. Then none of them is merged yet. */
function conflicts({conflicts: list}: Decided) {
  const yours = list.filter(c => c.yours), rest = list.filter(c => !c.yours)
  return ofPoints('conflicts', 'Conflicts', yours.length ? <span className="amber">{yours.length} for you to decide</span> : `${list.length} resolved`, [
    ...yours.map((c, i) => <Point key={`y${i}`} what="question" tone="amber" text={c.where} more={c.how} word="For you" />),
    ...rest.map((c, i) => <Point key={i} what={yours.length ? 'dot' : 'passed'} tone={yours.length ? 'soft' : 'green'} text={c.where} more={c.how} />),
    ...yours.length ? [<Point key="wait" what="dot" tone="soft" text="Nothing was merged or pushed yet. That waits for what you decide." />] : []])
}

/** What the worker reported. `of` tells its folded tasks apart from those of another run. */
export const reported = (t: Decided, of: string | number = t.id): (Part | null)[] => [
  conflicts(t),
  ofPoints('left', 'Left for you', t.left.length, t.left.map((l, i) => <Point key={i} what="todo" tone="soft" text={l} />)),
  t.sections?.length ? {what: 'tasks', name: 'Tasks', count: t.sections.length, inside: t.sections.map(s => <SectionFold key={s.id} t={t} s={s} of={of} />)} : null,
  !('group' in t && t.group) && 'next' in t && offered(t).length ? null : decisions(t),  // else the offer has them
  ofPoints('changes', 'What changed', t.changes.length, t.changes.map((c, i) => <Point key={i} what="dot" tone="soft" text={c} />)),
  checks(t),
  ofPoints('noticed', 'Noticed', t.noticed.length, t.noticed.map((n, i) => <Point key={i} what="noticed" tone="amber" text={n} />))]

export const PrLink = ({t, className = 'act'}: {t: {id?: string, pr: string | null}, className?: string}) => t.pr ? <Outside id={t.id ? `pr-${t.id}` : 'pr'} to={t.pr} className={className}>Open the PR</Outside> : null

/** The report. The first tab is open until another one is chosen, which stays so. `of` names whose it is. */
export function Report({of, parts}: {of: string | number, parts: (Part | null | false | undefined)[]}) {
  const all = parts.filter(p => !!p), chosen = view.use('tabs')[of], open = all.find(p => p.what === chosen) ?? all[0]
  if (!open) return null
  return <Panel className="report"><div className="tabs" role="tablist" aria-label="Parts of the report" data-of={of}>{all.map(p => <button key={p.what} role="tab" id={`tab-${p.what}`} aria-selected={p === open} aria-controls={p === open ? 'tab-panel' : undefined}
    onClick={() => chooseTab(String(of), p.what)}>{p.name}{p.count ? <span className="count">{p.count}</span> : null}</button>)}</div>
    <div key={open.what} id="tab-panel" className="pane" role="tabpanel" aria-labelledby={`tab-${open.what}`}>{open.inside}</div></Panel>
}

export const ends = (t: {status: string, to: number}) => t.status === 'Running' ? 'now' : clock(t.to)

/** The side of a task: the run it is about, and the subagents that run started. `day` is whether to say which day it was. */
export const RunPanels = ({t, day}: {t: Ran | undefined, day?: boolean}) => !t ? null : <>
  <Panel><Head name="This run" /><div className="body"><Facts of={[['Ran', <span className="mono">{day ? `${date(t.from)}, ` : ''}{clock(t.from)} to {ends(t)}</span>], ['Cost', t.cost],
    ['Led by', t.lead], ['Branch', t.branch && <span className="mono">{t.branch}</span>], ['Changes', t.changed]]} /></div></Panel>
  {t.agents?.length ? <Panel><Head name="Subagents"><Count>{t.agents.length}</Count></Head><ul className="body stack">{t.agents.map((a, i) => <li key={i}>{a.role}{a.on ? <small>{a.on}</small> : null}</li>)}</ul></Panel> : null}</>

export const copied = (text: string) => navigator.clipboard.writeText(text).then(() => say('Copied. Paste it in a terminal.'), () => say('It couldn’t be copied. Select the command and copy it yourself.'))

const ToUsed = ({t}: {t: Ran | Run}) => <To id={`used-${t.session}`} to={usedAt(t.session)} className="key">What it used<Icon what="go" /></To>
const Opening = ({t}: {t: Ran | Run}) => <div className="body stack"><p className="mono">{t.session}</p>
  {t.command ? <><To id={`whole-${t.session}`} to={sessionAt(t.session)} className="key">Everything it wrote and ran<Icon what="go" /></To>
    <ToUsed t={t} />
    <button className="key" id={`copy-${t.session}`} onClick={() => copied(t.command)}>Copy the command to open a copy</button>
    <pre className="code" tabIndex={0} aria-label="The command">{t.command}</pre>
    <Small>Run it in a terminal to ask the copy things. It starts in plan mode, which changes nothing, and the session itself stays as it is.</Small>
    {t.kept ? <Small>Claude Code keeps the session until about {date(t.kept)}.</Small> : null}</>
    : <><Small>Claude Code has deleted it. What it reported and its work are still there.</Small><ToUsed t={t} /></>}</div>
/** The sessions of these runs, each one once: the way to all of it, how to open a copy, and until when it is there. The first is open, the others are folded. */
export function SessionPanel({runs}: {runs: (Ran | Run)[]}) {
  const [first, ...others] = [...new Map(runs.filter(t => t.session).map(t => [t.session, t])).values()]
  return first ? <Panel><Head name="Session" /><Opening t={first} />{others.map(t => <Fold key={t.session} of={t.session} name={t.name} what="clock" title={`Run of ${date(t.from)}, ${clock(t.from)}`}><Opening t={t} /></Fold>)}</Panel> : null
}

/** What a run took, in one line. */
export const spent = (t: Ran) => [t.changed, t.cost, t.lead.split(',')[0], t.agents?.length ? several(t.agents.length, 'subagent') : ''].filter(Boolean).join(' · ')
/** How it split the work, and which agents it really started. */
export const runList = (t: Partial<Ran> & Pick<Ran, 'repo' | 'type' | 'from' | 'to' | 'status' | 'lead'>): [string, ReactNode][] => [['Repo', t.repo], ['Type', typeName(t.type)], ['Ran', `${date(t.from)}, ${clock(t.from)} to ${ends(t)}${t.by_hand ? ', started by hand' : ''}`], ['Cost', t.cost], ['Led by', t.lead], ['Models', t.models], ['Branch', t.branch],
  ['Why this split', t.split === '' ? 'It gave no reason' : t.split && <>{t.split}{t.resumed ? <small>About the whole run, also before the pause</small> : null}</>],
  ['Subagents', t.agents && (t.agents.length ? t.agents.map((a, i) => <div key={i}>{a.role}{a.on ? <small>{a.on}</small> : null}</div>) : 'None')]]
/** Everything about the run, or each of the runs. */
export const details = (inside: ReactNode, n = 1): Part => ({what: 'clock', name: 'Run details', count: n > 1 ? n : '', inside})

/** The way to the mockups in a task's PR, if it has any. */
export function MockupButton({t}: {t: {id: string, pr: string | null}}) {
  const number = t.pr?.split('/').pop(), n = useMockups(t.id, number, true).list?.length
  return n ? <To id={`mockup-${t.id}`} to={mockupAt(t.id, number!)} className="key"><Icon what="mockup" />{n > 1 ? `View ${n} mockups` : 'View mockup'}</To> : null
}
