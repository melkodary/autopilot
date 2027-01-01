// The “Merge” button of a task whose PR waits for review, and what became of it. Or “Resolve conflicts”, if it has any.
import type {ReactNode} from 'react'
import {merge, mergeStack, solve, upTo} from '../api/actions'
import {forgetPr, usePr, useRunning, type Looked} from '../api/queries'
import type {Done, Stack, StackPr} from '../api/server'
import {listed, upper} from '../lib/text'
import {doing, drafts} from '../state'
import type {NeedRow} from '../tasks'
import {Busy, Button, Refusal} from './Basics'
import {Icon} from './Icon'
import {approves, itsNext} from './steps'
import {ByHand, TaskRefusal, useAuto, useBeside} from './TaskButtons'

const Said = ({tone = '', children, role}: {tone?: string, children: ReactNode, role?: string}) => children ? <p className={`small ${tone}`} role={role}>{children}</p> : null

/** What the result's type has to say before a merge. Only a merge approves research or a spec. */
export function TypeLines({t}: {t: NeedRow}) {
  const next = (t.next ?? []).filter(s => s.state === 'open')
  return t.kind !== 'Review' ? null : <>
    <Said tone="amber">{t.misfit ? `${t.misfit} Look at that before you merge.` : ''}</Said>
    <Said tone="soft">{approves(t) ? `Merging it means that you approve it.${next.length ? ` After that you can queue ${itsNext(t, next)} here.` : ''}` : ''}</Said></>
}

/** What one that merges by itself waits for. Why it can't be merged now stands here, and not under the button too. */
function ByItself({pr}: {pr: Looked}) {
  const auto = useAuto()
  if (pr.why) return <p><b className="amber">Doesn’t merge by itself, and waits for you: </b>{pr.why}</p>
  if (pr.auto === 'failed') return <p><b className="amber">Didn’t merge by itself: </b>{pr.text}</p>
  if (pr.auto === 'now') return <p><b className="amber">Doesn’t merge by itself now: </b>{pr.text || 'It goes into another PR.'}</p>
  return pr.auto ? <p>{auto ? 'Merges by itself once CI passes.' : 'It would merge by itself, but autopilot is switched off.'}</p> : null
}
const NotByItself = ({t, pr}: {t: NeedRow, pr: Looked | null}) => pr?.auto ? <ByHand t={t} /> : null
const Merging = ({id}: {id: string}) => <Button className="act" id={`merge-${id}`} off><Icon what="spin" className="spin" />Merging…</Button>
const CheckAgain = ({id}: {id: string}) => <button className="key" id={`check-${id}`} onClick={() => forgetPr(id)}>Check again</button>

/** The buttons, and under them what GitHub says of the PR. */
export function MergeParts({t, links}: {t: NeedRow, links?: ReactNode}) {
  const alone = doing.use('merging')[t.id], both = doing.use('both')[t.id], busy = !!(alone || both), pr = usePr(t.id, busy), refused = doing.use('notMerged')[t.id]
  if (pr?.conflict && !busy) return <><ByItself pr={pr} /><Solve t={t} text={pr.auto && !pr.why ? '' : pr.text} links={<><NotByItself t={t} pr={pr} />{links}</>} /><TaskRefusal id={t.id} /><TypeLines t={t} /></>
  if (pr?.stack?.prs.length && !busy) return <InStack t={t} pr={pr} stack={pr.stack} links={links} />
  return <>{pr && !busy ? <ByItself pr={pr} /> : null}
    <div className="row">{busy || pr?.can ? <Button className="act" id={`merge-${t.id}`} off={busy} onClick={() => merge(t)}>{busy ? 'Merging…' : 'Merge'}</Button> : pr?.again ? <CheckAgain id={t.id} /> : null}
      {busy ? null : <NotByItself t={t} pr={pr} />}{links}</div>
    <Refusal text={refused} /><TaskRefusal id={t.id} />
    {busy ? <Said tone="soft">Merging it, then pulling main.</Said> : pr ? <>{pr.auto && pr.auto !== 'ci' && !pr.why ? null : <Said tone={pr.tone}>{pr.text}</Said>}{pr.way ? <Said tone={pr.way.tone}>{pr.way.text}</Said> : null}</> : <Said tone="soft">Checking the PR…</Said>}
    <TypeLines t={t} /></>
}

/** What can be done about the conflicts of a PR: its session solves them, or a new task if that can't go on. */
function Solve({t, text, links}: {t: NeedRow, text: string, links: ReactNode}) {
  const list = useRunning(), busy = !!doing.use('solving')[t.id], refused = doing.use('notMerged')[t.id], why = t.hindered, off = busy || !!why, typed = drafts.use('answers')[t.id], beside = useBeside(t)
  if (why && why.kind !== 'switch') return <><div className="row">{links}</div><Refusal text={refused} /><Said tone="amber">{`${text} ${why.text}. Queue a task that links this PR to resolve it.`.trim()}</Said></>
  return <>
    {t.conflicts.some(c => c.yours) ? <div className="stack"><span className="label amber">Which way do you want it?</span>
      <textarea id="answer" rows={2} dir="auto" aria-label="Which way you want it" value={typed ?? t.answer ?? ''} onChange={e => drafts.put('answers', t.id, e.target.value)} /></div> : null}
    <div className="row"><Button className="act" id={`solve-${t.id}`} off={off} onClick={() => solve(t, true)}><Busy busy={busy} what="run" />{busy ? 'Sending…' : 'Resolve conflicts'}</Button>
      <Button className="key" id={`queue-${t.id}`} off={busy} onClick={() => solve(t, false)}>Queue it</Button>{links}</div>
    <Refusal text={refused} /><Said tone="amber">{text}</Said>{why ? <Said tone="amber">{why.text}.</Said> : null}
    <Said tone="soft">The session that made this PR resolves that, and adds a merge commit to it. First it reads the whole session again{t.reading ? `, about $${t.reading.toFixed(2)} at API prices` : ''}.</Said>
    {list.length ? <Said tone="soft">{`${why ? '' : beside('You can resolve these conflicts')} Queued, this goes after ${list.length > 1 ? 'the running tasks' : `“${list[0].name}”`}, once autopilot may start a task.`.trim()}</Said> : null}</>
}

// PRs that are built on each other

function label(stack: Stack, list: StackPr[]) {
  const n = list.length, all = stack.prs.filter(p => p.state !== 'merged').length
  return stack.stopped && n === all ? n > 1 ? `Try the other ${n} again` : `Try ${list[0].name} again` : n === 1 ? `Merge ${list[0].name}` : n === all ? `Merge all ${n}` : `Merge these ${n}`
}
/** The button that merges up to this task. `at` is the task that the page read the stack for. */
function StackButton({at, id, stack, className = 'act'}: {at: string, id: string, stack: Stack, className?: string}) {
  const list = upTo(stack, id)
  return list.length ? <button className={className} id={`merge-${at}-${id}`} onClick={() => mergeStack(at, id)}>{label(stack, list)}</button> : null
}

/** What is known of the PRs in the stack of this task: null if they can't be read, and undefined as long as nobody knows. */
export function useStack(id: string, busy = false) {
  const pr = usePr(id, !!doing.use('merging')[id] || busy)
  return pr ? pr.stack ?? null : undefined
}

/** Over the rows of a stack: how many there are. With `merges` also how they are, and the button. */
export function StackHead({list, merges}: {list: NeedRow[], merges: boolean}) {
  return merges ? <MergesHead list={list} /> : <HeadOf n={list.length}><Said tone="soft">They are merged in this order.</Said></HeadOf>
}
const HeadOf = ({n, id, button, children}: {n: number, id?: string, button?: ReactNode, children: ReactNode}) => <div className="stack-head" id={id}>
  <div className="grow"><div className="name"><Icon what="stacked" /><b>{n} stacked PRs</b></div>{children}</div>{button}</div>
function MergesHead({list}: {list: NeedRow[]}) {
  const top = list.at(-1)!.id, both = doing.use('both'), busy = list.some(t => both[t.id]), stack = useStack(top, busy), refused = doing.use('notMerged')[top], can = stack?.can.filter(id => list.some(t => t.id === id)) ?? []
  const [tone, says] = busy ? ['soft', 'GitHub merges them in order. Then main is pulled.'] : stack ? [stack.says?.tone, stack.says?.text] : stack === null ? ['amber', 'The PRs can’t be read now.'] : ['soft', 'Checking the PRs…']
  return <HeadOf n={list.length} id={`stack-${top}`} button={busy ? <Merging id={top} /> : stack && can.length ? <StackButton at={top} id={can.at(-1)!} stack={stack} /> : stack === null || stack?.again ? <CheckAgain id={top} /> : null}>
    <Refusal text={refused === says ? '' : refused} /><Said tone={tone}>{says}</Said></HeadOf>
}

/** The same on the task itself, or in its row. */
function InStack({t, pr, stack, links}: {t: NeedRow, pr: Looked, stack: Stack, links: ReactNode}) {
  const refused = doing.use('notMerged')[t.id], me = stack.prs.find(p => p.task === t.id), list = upTo(stack, t.id), last = stack.can.at(-1)
  const open = stack.prs.filter(p => p.state !== 'merged'), all = list.length && last !== t.id && stack.can.length === open.length, [lowest] = open
  const note = list.length > 1 ? `This also merges what it is built on: ${listed(list.slice(0, -1).map(p => p.name))}.` : !list.length && me?.state === 'ready' && !stack.pending && !stack.again && lowest !== me ? `${lowest.name} has to be merged first.` : ''
  const said = pr.auto && pr.auto !== 'ci' && !pr.why  // why it can't be merged now, by ByItself
  return <><ByItself pr={pr} />
    <div className="row"><StackButton at={t.id} id={t.id} stack={stack} />{all ? <StackButton at={t.id} id={last!} stack={stack} className="key" /> : null}{stack.again || !list.length && !stack.pending ? <CheckAgain id={t.id} /> : null}<NotByItself t={t} pr={pr} />{links}</div>
    <TaskRefusal id={t.id} /><Refusal text={refused === stack.says?.text ? '' : refused} /><Said>{note}</Said>
    {me?.text && !said ? <Said tone={me.state === 'ready' || me.state === 'stopped' ? me.tone : 'amber'}>{me.text}</Said> : null}
    {stack.says && !(me?.text && stack.says.text.includes(me.text.slice(1))) ? <Said tone={stack.says.tone}>{stack.says.text}</Said> : null}
    {stack.way && list.length === 1 ? <Said tone={stack.way.tone}>{stack.way.text}</Said> : null}<TypeLines t={t} /></>
}

/** What is said of one that was merged. */
export function MergedNote({t}: {t: {id: string, not_pulled?: string}}) {
  const merged = doing.use('merged')[t.id]
  return merged ? <Said tone={merged[0]} role="status">{merged[1]}</Said> : <Said tone="amber">{t.not_pulled ? `Merged by itself, but main was not pulled: ${t.not_pulled}` : ''}</Said>
}
/** What became of a task that is over. */
export const became = (t: Pick<Done, 'by_itself' | 'how'>) => t.by_itself ? 'Merged by itself' : upper(t.how)

