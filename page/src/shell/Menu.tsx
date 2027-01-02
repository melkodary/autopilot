// The menu: where you can go, with what each place holds now, and the last three nights.
import {useLocation} from 'react-router'
import {running, sessionsOld, useIdeas, useNights, useQueue, useSessions, useUsage} from '../api/queries'
import type {Ran, Run} from '../api/server'
import {To} from '../parts/Basics'
import {Icon, type IconName} from '../parts/Icon'
import {waitingIdeas} from '../parts/ideas'
import {NightLine} from '../parts/Side'
import {canChangeMade, find, member, rows} from '../tasks'

export const PLACES: [place: string, to: string, name: string, icon: IconName][] = [['home', '/', 'Overview', 'overview'], ['queue', '/queue', 'Queue', 'queue'], ['ready', '/ready', 'Ready-made', 'ready'], ['ideas', '/ideas', 'Ideas', 'ideas'], ['nights', '/nights', 'Nights', 'dark'],
  ['stats', '/stats', 'Statistics', 'stats'], ['sessions', '/sessions', 'Sessions', 'sessions'], ['room', '/room', 'Room to run', 'room'], ['features', '/features', 'Features', 'features'], ['settings', '/settings', 'Limits and defaults', 'settings']]
const UNDER: Record<string, string> = {add: 'queue', adjust: 'queue', next: 'queue', edit: 'queue', decisions: 'queue', mockup: 'queue', brake: 'room'}  // the screens that belong to another place

// How many tasks run, if several do, how many need you, how many are in the queue, how many ideas wait, how many sessions are open, and the fullest limit.
function Told({place}: {place: string}) {
  const queue = useQueue(), ideas = useIdeas(), sessions = useSessions(), usage = useUsage()
  if (place === 'queue' && queue) {
    const q = rows(queue), needs = q.needs.length, run = q.running.length
    return <>{run > 1 ? <span className="mono green" title={`${run} run now`}>{run}<span className="sr"> run now, </span></span> : null}
      {needs ? <span className="mono amber" title={`${needs} ${needs === 1 ? 'needs' : 'need'} you`}>{needs}<span className="sr">{needs === 1 ? ' needs you, of ' : ' need you, of '}</span></span> : null}
      <span className="mono">{needs + run + q.paused.length + q.next.length + q.waiting.length}</span></>
  }
  const wait = waitingIdeas(ideas).length
  if (place === 'ideas' && wait) return <span className="mono amber" title={`${wait} to approve, build or spec`}>{wait}</span>
  if (place === 'sessions' && sessions && !sessionsOld(sessions)) return <span className="mono">{sessions.sessions.length}</span>
  if (place === 'room' && usage?.limits.length) return <span className="mono" title={usage.live ? undefined : 'From the last run'}>{Math.max(...usage.limits.map(l => l.used))}%</span>
  return null
}

/** Whether this session is shown under its night: its task isn't in the queue any more. */
function useIsOfNight(session: string | undefined) {
  const queue = useQueue(), nights = useNights(), run: Ran | Run | undefined = (nights ?? []).flatMap(n => n.tasks).filter(t => t.session === session).sort((a, b) => b.from - a.from)[0] ?? running(queue).find(t => t.session === session)
  return !!run && 'status' in run && !find(queue, run.task) && !member(queue, run.task)
}

export function Menu() {
  const [, screen, id] = useLocation().pathname.split('/').map(part => { try { return decodeURIComponent(part) } catch { return part } }), nights = useNights(), ofSession = screen === 'session' || screen === 'used', ofNight = useIsOfNight(ofSession ? id : undefined)
  const queue = useQueue(), places = PLACES.filter(([place]) => place !== 'ready' || !queue || canChangeMade(queue))
  const open = ofSession ? ofNight ? 'nights' : 'queue' : UNDER[screen] ?? (screen || 'home'), night = screen === 'nights' && (id || nights?.[0]?.id)
  return <nav id="menu" aria-label="Sections">{places.map(([place, to, name, what]) => <To key={place} id={`menu-${place}`} to={to} className="place" aria-current={place === open ? 'page' : undefined}><Icon what={what} /><span className="grow">{name}</span><Told place={place} /></To>)}
    {nights?.length ? <div className="recent"><h2>Recent nights</h2>{nights.slice(0, 3).map(n => <NightLine key={n.id} n={n} id={`menu-night-${n.id}`} className="place night" on={n.id === night} />)}</div> : null}</nav>
}
