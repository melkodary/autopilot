// The brake, in short: how close each session is to it, beside other screens and on a running task.
import type {ReactNode} from 'react'
import {useBrake} from '../api/queries'
import type {Brake, Braking} from '../api/server'
import {several} from '../lib/text'
import {Head, Panel, Small, To} from './Basics'
import {Icon} from './Icon'

// Rounded down, or a session that goes on would read as one that is stopped.
export const dollars = (v: number) => `$${Math.floor(v)}`
export const isStopped = (s: Braking) => s.stopped !== null
export const isClose = (brake: Brake, s: Braking) => !isStopped(s) && (s.used ?? 0) >= brake.close
export const toneOf = (brake: Brake, s: Braking) => isStopped(s) ? 'red' : isClose(brake, s) ? 'amber' : 'blue'
export const wordOf = (s: Braking) => !isStopped(s) ? dollars(s.used ?? 0) : s.used === null ? 'Stopped' : `Stopped at ${dollars(s.used)}`
export const lately = (brake: Brake) => brake.sessions.filter(s => s.lately)

/** Full at the limit, where the red mark is. A stopped one is full whatever it used. */
export const Bar = ({brake, s, thick = ''}: {brake: Brake, s: Braking, thick?: string}) => <div className={`meter brake ${thick} ${isStopped(s) ? 'hit' : isClose(brake, s) ? 'near' : ''}`} aria-hidden="true">
  <i style={{width: `${isStopped(s) ? 100 : Math.min(100, (s.used ?? 0) / brake.limit * 100)}%`}} /><b /></div>

/** Why your own sessions aren't protected, if they aren't. */
const own = (brake: Brake) => !brake.watching ? 'Your own sessions aren’t watched, because autopilot isn’t running.' : !brake.hook ? 'Your own sessions: you’re only notified, because the hook is off.' : ''
const See = ({id}: {id: string}) => <To id={id} to="/brake" className="link">See the last hour</To>

/** Beside the overview, the queue and the nights: one line, until a session is close. */
export function BrakePanel() {
  const brake = useBrake()
  if (!brake) return null
  const all = lately(brake), loud = all.some(s => isStopped(s) || isClose(brake, s)), shown = all.slice(0, 2), rest = all.length - shown.length
  return <Panel><Head name="Brake"><To id="brake-open" to="/brake" className="push" aria-label="Open the brake, live"><Icon what="go" /></To></Head><div className="body stack">
    {loud ? <>{shown.map(s => <div key={s.session}><p className="braked"><span className="grow" title={s.name} dir="auto">{s.name}</span>{s.task === null ? <span className="small soft">yours</span> : null}<span className={`mono ${toneOf(brake, s)}`}>{wordOf(s)}</span></p><Bar brake={brake} s={s} /></div>)}
      <p className="small soft">{rest ? `And ${rest} quieter. ` : ''}Stops a session at {dollars(brake.limit)} in 10 min. <See id="brake-see" /></p></>
      : <p><span className="dot green" />{'\u2002'}Nothing is close to {dollars(brake.limit)} in 10 min</p>}
    {own(brake) ? <Small>{own(brake)}</Small> : null}</div></Panel>
}

/** What becomes of a session that is stopped. */
export function BrakeDoes({lines = false}: {lines?: boolean}): ReactNode {
  const brake = useBrake(lines)
  return brake && <Panel><Head name="When the brake stops a session" /><div className="body"><dl>
    <dt>A task</dt><dd>Is ended, and waits until you try it again. Its commits stay.</dd>
    <dt>Yours</dt><dd>{!brake.watching ? own(brake) : !brake.hook ? <>You’re only notified. To have it stopped, switch the hook on:<span className="mono under">python3 autopilot.py hook on</span></> : 'Ends at its next step, and waits until you let it go on.'}</dd></dl></div></Panel>
}

/** On a running task that is close. Else nothing. */
export function BrakeMeter({session}: {session: string | undefined}) {
  const brake = useBrake(), s = session ? brake?.sessions.find(s => s.session === session) : undefined
  return !brake || !s || !isClose(brake, s) ? null : <div className="ruled"><p className="braked"><b className="grow">Close to the brake</b><span className="mono amber">{dollars(s.used!)} of {dollars(brake.limit)}</span></p><Bar brake={brake} s={s} />
    <p className="small soft" style={{marginTop: 8}}>Used in the last 10 minutes{s.agents ? `, with ${several(s.agents, 'subagent')}` : ''}. At {dollars(brake.limit)} it is stopped and waits for you. Its commits stay. <See id="brake-meter-see" /></p></div>
}
