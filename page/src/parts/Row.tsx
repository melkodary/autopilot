// The rows of the overview and the queue, which unfold in place. One is unfolded at a time.
import type {ReactNode} from 'react'
import {flushSync} from 'react-dom'
import type {Member} from '../api/server'
import {$, taskAt} from '../lib/place'
import {forget, unfold, view} from '../state'
import {KindTag} from './Chip'
import {Icon} from './Icon'

export function toggle(id: string) {
  const top = () => $(`row-${id}`)?.getBoundingClientRect().top ?? 0, before = top()
  flushSync(() => {
    unfold(view.get('unfolded') === id ? null : id)
    forget(false)
  })
  scrollBy(0, top() - before)  // the one that folded above it took room away
}

/** What a row is of: a task, or a file among the ideas. */
type Of = {id: string, name: string, repo: string, type?: string, group?: true | Member[], auto_merge?: boolean}
/** What a row says: `first` before its name, `under` under it and `last` after it, such as how long ago it asked, how long it runs, or when it starts. */
export type Says = {first?: ReactNode, under?: ReactNode, last?: ReactNode}
export const Face = ({t, first, under, last}: {t: Of} & Says) => <>{first}
  <span className="grow"><span className="name"><b>{t.name}</b><KindTag t={t} /></span>{under ? <span className="under small soft">{under}</span> : null}</span>
  <span className="meta"><span className="mono repo">{t.repo || 'Unknown repo'}</span><span className="mono last">{last || null}</span></span></>

/** `grip` moves the row, `after` is what stays beside it, and `more` what stays under it. Its children are only drawn while it is unfolded.
 * `isTask` is false for what has no screen of its own. */
export function Row({t, grip, after, more, className = '', isTask = true, children, ...says}: {t: Of, grip?: ReactNode, after?: ReactNode, more?: ReactNode, className?: string, isTask?: boolean, children: ReactNode} & Says) {
  const open = view.use('unfolded') === t.id
  return <li className={`${grip ? 'movable' : ''} ${className}`.trim()} data-to={isTask ? taskAt(t.id) : undefined}>
    <div className="held">{grip}
      <button className="line" id={`row-${t.id}`} aria-expanded={open} onClick={() => toggle(t.id)}><Icon what="go" className="turn" /><Face t={t} {...says} /></button>{after}</div>
    {more}
    {open ? <div className="front stack" id={`front-${t.id}`}>{children}</div> : null}
  </li>
}
