// The menu: where you can go, with what each place holds now, and the last three nights.
import {where} from './address.js'
import {nights, queue, sessions, sessionsOld, usage} from './data.js'
import {trail} from './deck.js'
import {el, icon, link} from './dom.js'
import {howMany} from './ideas.js'
import {nightLine, rows} from './side.js'

const PLACES = [['home', '#', 'Overview', 'overview'], ['queue', '#queue', 'Queue', 'queue'], ['ideas', '#ideas', 'Ideas', 'ideas'], ['nights', '#nights', 'Nights', 'dark'], ['stats', '#stats', 'Statistics', 'stats'], ['sessions', '#sessions', 'Sessions', 'sessions'], ['room', '#room', 'Room to run', 'room'], ['settings', '#settings', 'Settings', 'settings']]
const UNDER = {add: 'queue', next: 'queue', edit: 'queue', decisions: 'queue', mockup: 'queue', brake: 'room'}  // the screens that belong to another place

// What the one-line tiles said: how many tasks run, if several do, how many need you, how many are in the queue, how many ideas wait, how many sessions are open, and the fullest limit.
function told(place) {
  if (place === 'queue' && queue) {
    const q = rows(queue), needs = q.needs.length
    return [q.running.length > 1 ? el('span', {className: 'mono green', title: `${q.running.length} run now`}, q.running.length, el('span', {className: 'sr'}, ' run now, ')) : null,
      needs ? el('span', {className: 'mono amber', title: `${needs} ${needs === 1 ? 'needs' : 'need'} you`}, needs, el('span', {className: 'sr'}, needs === 1 ? ' needs you, of ' : ' need you, of ')) : null,
      el('span', {className: 'mono'}, needs + q.running.length + q.paused.length + q.next.length + q.waiting.length)]
  }
  if (place === 'ideas' && howMany()) return el('span', {className: 'mono amber', title: `${howMany()} to approve, build or spec`}, howMany())
  if (place === 'sessions' && !sessionsOld()) return el('span', {className: 'mono'}, sessions.sessions.length)
  if (place === 'room' && usage?.limits.length) return el('span', {className: 'mono', title: usage.live ? null : 'From the last run'}, `${Math.max(...usage.limits.map(l => l.used))}%`)
  return null
}

export function menu() {
  const {screen, id} = where(), open = screen === 'session' ? trail[0][1].startsWith('#nights') ? 'nights' : 'queue' : UNDER[screen] || screen, night = screen === 'nights' && (id || nights?.[0]?.id)
  return [PLACES.map(([place, href, name, what]) => link(`menu-${place}`, href, {className: 'place', 'aria-current': place === open ? 'page' : null}, icon(what), el('span', {className: 'grow'}, name), told(place))),
    nights?.length ? el('div', {className: 'recent'}, el('h2', {}, 'Recent nights'), nights.slice(0, 3).map(n => nightLine(n, `menu-night-${n.id}`, 'place night', n.id === night))) : null]
}
