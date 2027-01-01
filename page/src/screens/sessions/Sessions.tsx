// The sessions of Claude Code that are open in your repos, as autopilot last saw them.
import {sessionsOld, useChecking, useNights, useQueue, useSessions} from '../../api/queries'
import type {OpenSession, Sessions as Answer} from '../../api/server'
import {nightAt, taskAt} from '../../lib/place'
import {age, clock, date, several} from '../../lib/text'
import {adopt} from '../../api/actions'
import {AdoptedRow, TONE} from '../../parts/Adopted'
import {Button, Count, Head, Panel, Refusal, Title, To} from '../../parts/Basics'
import {RoomPanel} from '../../parts/Room'
import {Screen} from '../../parts/Screen'
import {doing} from '../../state'
import {find} from '../../tasks'
import css from './Sessions.module.css'

/** Where its task is: in the queue, else its latest run in the nights. Nothing if it is in neither. */
function useWhereIs() {
  const queue = useQueue(), nights = useNights(), checking = useChecking()
  return (task: string) => {
    if (find(queue, task) || find(queue, queue?.inside?.[task])) return taskAt(task)
    for (const night of nights ?? []) {
      const n = night.tasks.findLastIndex(t => t.task === task || t.tasks_of?.includes(task))
      if (n >= 0) return nightAt(night, n + 1)
    }
    return !queue || checking ? taskAt(task) : null
  }
}

function Whose({s}: {s: OpenSession}) {
  const whereIs = useWhereIs()
  if (!s.task) return <span className="chip soft">Yours</span>
  const to = whereIs(s.task)
  return to ? <To id={`task-of-${s.id}`} to={to} className="chip green">Autopilot task</To> : <span className="chip green">Autopilot task</span>
}

const nameOf = (s: OpenSession) => s.name || s.id || `A session in ${s.folder}`

/** One that the owner can adopt has the button for it. `adopts` is whether any can be now. */
function Line({s, old, adopts}: {s: OpenSession, old: boolean, adopts: boolean}) {
  const own = adopts && !s.task, busy = !!doing.use('busy')[s.id ?? ''], refused = doing.use('refused')[s.id ?? '']
  return <li className="line open-session">{old ? null : <span className={`kind ${TONE[s.state]}`}>{s.state}</span>}
  <span className="grow"><b className={s.name ? '' : 'mono'} dir="auto">{nameOf(s)}</b>
    {own && s.in_task ? <span className="under small soft">It is in the folder of an autopilot task, so it can’t be adopted.</span> : null}<Refusal text={refused} /></span>
  <span className="meta"><span className="mono repo">{s.repo}</span><span className="mono last">{old || !s.since ? '' : `open ${age(s.since)}`}</span></span>
  <span className="whose"><Whose s={s} /></span>
  {own && s.id && !s.in_task ? <Button className="key" id={`adopt-${s.id}`} off={busy} aria-label={`Adopt ${nameOf(s)}`} onClick={() => adopt(s)}>{busy ? 'Adopting…' : 'Adopt'}</Button> : null}</li>
}

/** Why the list is old, and from when it is. */
function Notice({of: {at, failed, watching}}: {of: Answer}) {
  const today = at && date(at) === date(Date.now()), why = !watching ? 'Autopilot isn’t running, so this list isn’t kept up to date.'
    : failed ? `Claude Code’s list of sessions can’t be read now: “${failed}”.` : ''
  const text = at ? [why, `This is how it was ${today ? '' : `on ${date(at)} `}at ${clock(at)}.`] : ['The sessions haven’t been read yet.', why]
  return <div className={`notice ${watching && failed ? 'bad' : ''}`} role="status"><span className="grow">{text.filter(Boolean).join(' ')}</span></div>
}

/** An adopted one: what is known of it is in the queue. */
function Own({s, old}: {s: OpenSession, old: boolean}) {
  const t = useQueue()?.adopted?.find(t => t.id === s.adopted)
  return <AdoptedRow id={s.adopted!} t={t} name={nameOf(s)} mono={!s.name} repo={s.repo} session={s.id!} last={old || !s.since ? '' : `open ${age(s.since)}`} />
}

const List = ({of: {sessions: all, others, unread, adopts}, old}: {of: Answer, old: boolean}) => <Panel className={css.sessions}><Head name="Open sessions"><Count>{all.length}</Count></Head>
  {all.length ? <ul className="lines">{all.map((s, i) => s.adopted ? <Own key={s.id || i} s={s} old={old} /> : <Line key={s.id || i} s={s} old={old} adopts={!old && !!adopts} />)}</ul> : <p className="body">No session {old ? 'was' : 'is'} open in your repos.</p>}
  <p className="foot-note small soft">{[others ? `${several(others, 'other is', 'others are')} open outside your repos.` : '', unread ? `${several(unread, 'session')} couldn’t be read.` : '',
    'Only open sessions are listed. One that you close goes from this list.'].filter(Boolean).join(' ')}</p></Panel>

export function Sessions() {
  const sessions = useSessions(), old = sessionsOld(sessions)
  return <Screen trail={[['Sessions', '/sessions']]} side={<RoomPanel />}><Title>Sessions</Title>
    {sessions ? <>{old ? <Notice of={sessions} /> : null}{sessions.at ? <List of={sessions} old={old} /> : null}</> : <Panel className="body"><p className="soft">Reading the sessions…</p></Panel>}</Screen>
}
