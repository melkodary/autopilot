// PRs that are built on each other: their rows together in the queue and on the overview, and the panel on each one's task.
import {Fragment, type ReactNode} from 'react'
import {useQueue} from '../api/queries'
import type {Queue} from '../api/server'
import {taskAt} from '../lib/place'
import {rows, type NeedRow} from '../tasks'
import {Count, Head, Panel, To} from './Basics'
import {Icon} from './Icon'
import {StackHead, useStack} from './Merge'

const waits = (t: NeedRow) => !!t.pr && (t.kind === 'Review' || t.kind === 'Partly done')  // for the owner, with an open PR

/** The tasks that need you and follow each other in this one's stack, the one that is merged first at the front. Nothing if it is alone there. */
function around(q: Queue, t: NeedRow) {
  const needs = rows(q).needs, there = (t.stacked ?? []).map(id => needs.find(n => n.id === id && waits(n))), at = there.findIndex(n => n?.id === t.id)
  if (at < 0) return []
  const from = there.slice(0, at).findLastIndex(n => !n) + 1, gap = there.indexOf(undefined, at), found = there.slice(from, gap < 0 ? there.length : gap) as NeedRow[]
  return found.length > 1 ? found : []
}

/** The rows of what needs you, with those of a stack together where the first of them would stand. `draw` makes a row, and `most` is how many are
 * drawn. Where a filter hides one of a stack, the others are normal rows. Only with `merges` they have their button. */
export function NeedRows({list, draw, most = Infinity, merges = false}: {list: NeedRow[], draw: (t: NeedRow) => ReactNode, most?: number, merges?: boolean}) {
  const queue = useQueue(), done = new Set<string>(), out: ReactNode[] = []
  let room = most
  if (!queue) return null
  for (const t of list) {
    if (room < 1) break
    if (done.has(t.id)) continue
    const all = around(queue, t), whole = all.length > 0 && all.every(a => list.some(x => x.id === a.id)), shown = (whole ? all : [t]).slice(0, room)
    for (const a of whole ? all : [t]) done.add(a.id)
    room -= shown.length
    out.push(whole ? <li key={`stack-${all[0].id}`} className="together"><StackHead list={all} merges={merges} /><ol className="lines">{shown.map(x => <Fragment key={x.id}>{draw(x)}</Fragment>)}</ol></li> : <Fragment key={t.id}>{draw(t)}</Fragment>)
  }
  return <>{out}</>
}

/** Beside the type of a task, on its own screen. */
export const StackTag = ({t}: {t: {id: string, stacked?: string[]}}) => t.stacked ? <span className="tag" title={`Merged as number ${t.stacked.indexOf(t.id) + 1}`}><Icon what="stacked" />Stack {t.stacked.indexOf(t.id) + 1} of {t.stacked.length}</span> : null

/** Each PR of the stack that this task is in. */
export const StackPanel = ({t}: {t: {id: string, stacked?: string[]}}) => t.stacked ? <Rail id={t.id} n={t.stacked.length} /> : null
function Rail({id, n}: {id: string, n: number}) {
  const stack = useStack(id), prs = stack?.prs ?? []
  return <Panel><Head name="Stack"><Count>{n}</Count><span className="soft">1 is merged first</span></Head>
    {!prs.length ? <p className="body small soft">{stack === undefined ? 'Checking the PRs…' : 'The PRs can’t be read now.'}</p>
      : <ol className="lines rail">{prs.map((p, i) => <li key={p.task}><To id={`stack-pr-${p.task}`} to={taskAt(p.task)} className="line" aria-current={p.task === id ? 'true' : undefined}>
        <span className={`rung ${p.state}`}><b>{p.state === 'merged' ? <Icon what="passed" /> : i + 1}</b></span>
        <span className="grow"><span className="name"><b>{p.name}</b><span className="mono soft">#{p.number}</span></span><span className="under small soft">{i ? `Built on ${prs[i - 1].name}` : 'Goes straight into main'}</span></span>
        <span className={`how ${p.colour}`}>{p.word}</span></To></li>)}</ol>}</Panel>
}
