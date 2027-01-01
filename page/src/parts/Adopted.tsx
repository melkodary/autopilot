// The owner's own sessions that they adopted as a task: their row, what it unfolds to, and how they ended.
import {useEffect} from 'react'
import {act, mergeOwn} from '../api/actions'
import {check, forgetPr, known, ownPrId, useOwnPr, useStateOf} from '../api/queries'
import type {Ability, Adopted, Ended, OwnPr} from '../api/server'
import {taskAt} from '../lib/place'
import {clock, several, upper} from '../lib/text'
import {doing, view} from '../state'
import {Button, Count, Head, Outside, Panel, Refusal, Small, To} from './Basics'
import {Icon, type IconName} from './Icon'
import {toggle} from './Row'
import {TaskButton, TaskRefusal} from './TaskButtons'

/** The colour of what a session does. */
export const TONE: Record<string, string> = {Working: 'green live', 'Waits for you': 'amber', Idle: 'soft', Open: 'soft', Closed: 'soft'}
const PR_TONE: Record<string, string> = {open: 'blue', merged: 'purple', closed: 'soft'}
const helpers = (n: number) => n ? several(n, 'subagent') : 'no subagents'
const dollars = (cost: number) => `about $${cost.toFixed(2)}`

function prsText(prs: OwnPr[]) {
  if (!prs.length) return 'no PR'
  if (prs.length === 1) return `PR ${prs[0].number} ${prs[0].state ?? ''}`.trim()
  const open = prs.filter(p => p.state === 'open').length
  return `${prs.length} PRs${open ? `, ${open} open` : prs.every(p => p.state) ? ', none open' : ''}`
}
/** One line with its branch, its subagents, its cost and its PRs. */
export const OwnFacts = ({t}: {t: Adopted}) => <span className="under facts-line">{[t.branch, t.agents === null ? null : helpers(t.agents), t.cost === null ? null : dollars(t.cost), prsText(t.prs)]
  .filter(Boolean).map((fact, i) => <span key={i} dir="auto">{fact}</span>)}</span>

/** What the session does now, or nothing if nobody knows. */
export function AdoptedState({session}: {session: string}) {
  const state = useStateOf(session)
  return state ? <span className={`kind ${TONE[state]}`}>{state}</span> : null
}

// Its PRs

const PrLine = ({p, says, children}: {p: OwnPr, says?: React.ReactNode, children?: React.ReactNode}) => <li><div className="line">
  {p.state ? <span className={`kind ${PR_TONE[p.state] ?? 'soft'}`}>{upper(p.state)}</span> : null}
  <span className="grow"><Outside id={`own-pr-${p.number}`} to={p.pr} className="link">PR {p.number}</Outside> <span className="mono soft">{p.branch}</span>{says}</span>{children}</div></li>

/** An open one, with what GitHub says of it now. */
function OpenPr({t, p}: {t: Adopted, p: OwnPr}) {
  const id = ownPrId(t.id, p.number), busy = !!doing.use('merging')[id], pr = useOwnPr(t.id, p.number, busy), refused = doing.use('notMerged')[id], working = useStateOf(t.session) === 'Working'
  return <PrLine p={p} says={<><span className={`under small ${busy || !pr ? 'soft' : pr.tone}`}>{busy ? 'Merging it, then pulling main.' : pr ? pr.text : 'Checking the PR…'}</span><Refusal text={refused} /></>}>
    {busy || pr?.can ? <Button className="act" id={`merge-${id}`} off={busy} aria-label={`Merge PR ${p.number}`} onClick={() => mergeOwn(t, p, working)}>{busy ? 'Merging…' : 'Merge'}</Button>
      : pr?.again ? <button className="key" id={`check-${id}`} aria-label={`Check PR ${p.number} again`} onClick={() => forgetPr(id)}>Check again</button> : null}</PrLine>
}
function OnePr({t, p, merges}: {t: Adopted, p: OwnPr, merges: Ability | undefined}) {
  const merged = doing.use('merged')[ownPrId(t.id, p.number)], asking = known.use('asking') === t.id
  if (p.state === 'merged' || p.state === 'closed') return <PrLine p={p} says={merged ? <span className={`under small ${merged[0]}`} role="status">{merged[1]}</span> : null} />
  if (merges?.can === 'lost') return <PrLine p={p} says={<span className="under small soft">{merges.why}</span>}><Button className="key" id={`merge-${ownPrId(t.id, p.number)}`} off aria-label={`Merge PR ${p.number}`}>Merge</Button></PrLine>
  return p.state ? <OpenPr t={t} p={p} /> : <PrLine p={p} says={<span className="under small soft">{asking ? 'Checking GitHub…' : 'GitHub can’t be read now, so nobody knows how it is.'}</span>} />
}

// What it can do

const MARK: Record<Ability['can'], [icon: IconName, tone: string, said: string]> = {yes: ['passed', 'green', ', yes'], no: ['not run', 'soft', ', no'], lost: ['failed', 'soft', ', not any more']}
const Can = ({of}: {of: Ability[]}) => <div><p className="label">What it can do</p><ul className="can">{of.map(a => <li key={a.what} className={a.can === 'yes' ? '' : 'no'}>
  <Icon what={MARK[a.can][0]} className={MARK[a.can][1]} /><span><b>{a.name}</b><span className="sr">{MARK[a.can][2]}</span><span className="under small soft">{a.why.replace(/[^.]$/, '$&.')}</span></span></li>)}</ul></div>

/** What its row unfolds to, and what its own screen has. In a row it also has the way to that. */
export const OwnParts = ({t, open}: {t: Adopted, open?: boolean}) => <>
  {t.prs.length ? <ul className="lines prs">{t.prs.map(p => <OnePr key={p.pr} t={t} p={p} merges={t.can.find(a => a.what === 'merge')} />)}</ul> : null}
  <Can of={t.can} />
  <div className="row">{open ? <To id={`go-${t.id}`} to={taskAt(t.id)} className="key" aria-label={`Open ${t.name}`}>Open<Icon what="go" /></To> : null}
    <TaskButton what="out" t={t} aria-label={`Put away ${t.name}`} onClick={() => act('/put-away', t.id)}>Put away</TaskButton><span className="small soft">It leaves the queue. The session and its PRs stay as they are.</span><TaskRefusal id={t.id} /></div></>

/** GitHub is asked about it once it is unfolded. */
function Unfolded({id, t}: {id: string, t: Adopted | undefined}) {
  useEffect(() => { void check(id) }, [id])
  return <div className="front stack" id={`front-${id}`}>{t ? <OwnParts t={t} open /> : <Small>Reading what it did…</Small>}</div>
}

/** Its row among the open sessions and in the queue. `t` is missing until the queue has it, and `name` is the one to show there. */
export function AdoptedRow({id, t, name, mono, repo, session, last}: {id: string, t: Adopted | undefined, name: string, mono?: boolean, repo: string, session: string, last?: string}) {
  const open = view.use('unfolded') === id
  return <li className="open-session" data-to={taskAt(id)}>
    <div className="held"><button className="line" id={`row-${id}`} aria-expanded={open} onClick={() => toggle(id)}><Icon what="go" className="turn" /><AdoptedState session={session} />
      <span className="grow"><b className={mono ? 'mono' : ''} dir="auto">{name}</b>{t ? <OwnFacts t={t} /> : null}</span>
      <span className="meta"><span className="mono repo">{repo}</span><span className="mono last">{last}</span></span><span className="whose"><span className="chip blue">Adopted</span></span></button></div>
    {open ? <Unfolded id={id} t={t} /> : null}</li>
}

// How they ended

const END_TONE: Record<string, string> = {Merged: 'purple'}
/** In a night: the ones that were over that day. */
export const OwnEnded = ({list}: {list: Ended[]}) => !list.length ? null : <Panel className="own-night"><Head name="Your own sessions"><Count>{list.length}</Count></Head><ul className="lines">{list.map((t, i) => <li key={i} className="line">
  <span className={`kind ${END_TONE[t.how] ?? 'soft'}`}>{t.how}</span><span className="grow"><b dir="auto">{t.name}</b>
    <span className="under facts-line">{t.agents === null ? null : <span>{helpers(t.agents)}</span>}{t.cost === null ? null : <span>{dollars(t.cost)}</span>}
      {t.prs.map(pr => <Outside key={pr} id={`ended-${i + 1}-${pr.split('/').pop()}`} to={pr} className="link">PR {pr.split('/').pop()}</Outside>)}</span>
    {t.lost ? <span className="under small soft">{t.lost}</span> : null}</span>
  <span className="meta"><span className="mono repo">{t.repo}</span><span className="mono last">{clock(t.at)}</span></span><span className="chip blue">Adopted</span></li>)}</ul></Panel>
