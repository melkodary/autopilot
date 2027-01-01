// The sessions of Claude Code that are open in your repos, as autopilot last saw them.
import {sessionsOld, useChecking, useNights, useQueue, useSessions} from '../../api/queries'
import type {OpenSession, Sessions as Answer} from '../../api/server'
import {nightAt, taskAt} from '../../lib/place'
import {age, clock, date, several} from '../../lib/text'
import {Count, Head, Panel, Title, To} from '../../parts/Basics'
import {RoomPanel} from '../../parts/Room'
import {Screen} from '../../parts/Screen'
import {find} from '../../tasks'
import css from './Sessions.module.css'

const TONE: Record<string, string> = {Working: 'green live', 'Waits for you': 'amber', Idle: 'soft', Open: 'soft'}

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

const Line = ({s, old}: {s: OpenSession, old: boolean}) => <li className="line open-session">{old ? null : <span className={`kind ${TONE[s.state]}`}>{s.state}</span>}
  <span className="grow"><b className={s.name ? '' : 'mono'} dir="auto">{s.name || s.id || `A session in ${s.folder}`}</b></span>
  <span className="meta"><span className="mono repo">{s.repo}</span><span className="mono last">{old || !s.since ? '' : `open ${age(s.since)}`}</span></span>
  <span className="whose"><Whose s={s} /></span></li>

/** Why the list is old, and from when it is. */
function Notice({of: {at, failed, watching}}: {of: Answer}) {
  const today = at && date(at) === date(Date.now()), why = !watching ? 'Autopilot isn’t running, so this list isn’t kept up to date.'
    : failed ? `Claude Code’s list of sessions can’t be read now: “${failed}”.` : ''
  const text = at ? [why, `This is how it was ${today ? '' : `on ${date(at)} `}at ${clock(at)}.`] : ['The sessions haven’t been read yet.', why]
  return <div className={`notice ${watching && failed ? 'bad' : ''}`} role="status"><span className="grow">{text.filter(Boolean).join(' ')}</span></div>
}

const List = ({of: {sessions: all, others, unread}, old}: {of: Answer, old: boolean}) => <Panel className={css.sessions}><Head name="Open sessions"><Count>{all.length}</Count></Head>
  {all.length ? <ul className="lines">{all.map((s, i) => <Line key={s.id || i} s={s} old={old} />)}</ul> : <p className="body">No session {old ? 'was' : 'is'} open in your repos.</p>}
  <p className="foot-note small soft">{[others ? `${several(others, 'other is', 'others are')} open outside your repos.` : '', unread ? `${several(unread, 'session')} couldn’t be read.` : '',
    'Only open sessions are listed. One that you close goes from this list.'].filter(Boolean).join(' ')}</p></Panel>

export function Sessions() {
  const sessions = useSessions(), old = sessionsOld(sessions)
  return <Screen trail={[['Sessions', '/sessions']]} side={<RoomPanel />}><Title>Sessions</Title>
    {sessions ? <>{old ? <Notice of={sessions} /> : null}{sessions.at ? <List of={sessions} old={old} /> : null}</> : <Panel className="body"><p className="soft">Reading the sessions…</p></Panel>}</Screen>
}
