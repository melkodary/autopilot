// The ideas: every spec and research file on main that nobody built yet, and the ways to go on with one.
import {taskAt} from './address.js'
import {changed, ideas, noIdeas, queue, readIdeas} from './data.js'
import {draw} from './deck.js'
import {clock, count, date, el, head, link, outside, panel, post, put, say, several, title, upper} from './dom.js'
import {forIdea} from './onward.js'
import {fold} from './report.js'
import {find, mark} from './side.js'
import {row} from './unfold.js'
/** @import {Idea} from './server.js' */

const DAY = 864e5
/** @type {[string, string, string][]} */
const GROUPS = [['build', 'Ready to build', 'Approved specs with no build'], ['approve', 'To approve', 'Drafts. Building one approves it'], ['spec', 'Ready to spec', 'Research with no spec']]
const SAID = {later: 'It is back in 14 days.', left: 'It is under \u201cBuilt or left\u201d now.', back: 'It is back.'}
let repo = ''  // what the list is filtered by
const busy = new Set(), refused = {}
const pills = el('div', {className: 'row', role: 'group', ariaLabel: 'Show one repo'})

const all = () => ideas?.ideas || []
const waiting = () => all().filter(i => GROUPS.some(([state]) => state === i.state) && !i.until)
export const howMany = () => waiting().length
/** @param {Idea} i */
const late = i => !!i.at && Date.now() - i.at > 7 * DAY
export const lateOnes = () => waiting().filter(late).length

const days = at => at ? Date.now() - at < DAY ? 'today' : several(Math.floor((Date.now() - at) / DAY), 'day') : ''
const day = at => date(at).split(' ').slice(1).join(' ')

/** @param {Idea} i */
async function act(i, path, body, done) {
  if (busy.has(i.id)) return
  busy.add(i.id)
  delete refused[i.id]
  draw()
  const problem = await post(path, {repo: i.repo, file: i.file, ...body})
  if (problem) refused[i.id] = problem
  say(problem ? '' : done)
  await readIdeas()  // until then its buttons would look as if they can be pressed again
  busy.delete(i.id)
  draw()
  changed()  // the queue takes longer
}
export const forgetIdeas = () => { for (const id of Object.keys(refused)) delete refused[id] }
/** @param {Idea} i */
const hide = (i, how) => act(i, '/idea', {how}, SAID[how])
/** @param {Idea} i */
const button = (i, how, text) => el('button', {className: 'key', id: `${how}-${i.id}`, ariaLabel: how === 'back' ? `${text}: ${i.name}` : null, ariaDisabled: busy.has(i.id) ? 'true' : null, onclick: () => hide(i, how)}, text)
/** @param {Idea} i */
const refusal = i => refused[i.id] ? el('p', {className: 'small red refusal', role: 'alert'}, refused[i.id]) : null

// What an unfolded row holds. One that is also the next step of a finished task has that one's phases, changes and button.
/** @param {Idea} i */
function inside(i) {
  const stuck = busy.has(i.id), what = i.type === 'spec' ? 'build' : 'spec', {model, effort} = queue?.form.chosen || {}
  const more = [i.url ? outside(`read-${i.id}`, i.url, 'key', 'Read it') : null, button(i, 'later', 'Not now')]
  const step = i.step && forIdea(i.step, {also: i.draft ? ideas.approved : '', more})
  return [el('p', {className: 'small soft'}, el('span', {className: 'mono'}, i.file), step?.phases ? ` \u00b7 ${several(step.phases, 'phase')}` : '',
    i.from ? [' \u00b7 from the task \u201c', link(`from-${i.id}`, taskAt(i.from.id), {className: 'link'}, i.from.name), '\u201d'] : ''),
  refusal(i),
  step ? step.front : i.step ? el('p', {className: 'soft'}, 'Reading the queue\u2026') : [
    el('div', {className: 'row'}, el('button', {className: 'act', id: `build-${i.id}`, ariaDisabled: stuck ? 'true' : null, onclick: () => act(i, '/build-idea', {}, 'Added to the queue. It is on its way now.')}, stuck ? 'One moment\u2026' : upper(`${what} this`)),
      more, button(i, 'left', 'Leave it')),
    el('p', {className: 'small soft'}, `${i.draft ? 'This approves the draft, and the task says so. ' : ''}${model ? `It runs with ${upper(model)}, ${effort} effort, when it\u2019s next. ` : ''}You can remove it again.`)]]
}

const group = ([state, name, hint], list) => list.length ? panel(state === 'approve' ? 'alert' : '', head(name, count(list.length), el('span', {className: 'push soft'}, hint)),
  el('ul', {className: 'lines'}, list.map(i => row('idea', i, {under: i.line ? el('span', {className: 'clamp'}, i.line) : '', last: el('span', {className: late(i) ? 'amber' : ''}, days(i.at)), inside: () => inside(i)})))) : null

/** @param {Idea} i */
const hidden = (i, note) => el('li', {className: 'row'}, el('span', {className: 'grow'}, i.name, el('span', {className: 'soft'}, ` \u00b7 ${i.repo}${note}`)), i.until || i.state === 'left' ? button(i, 'back', 'Bring it back') : null, refusal(i))
function folded(list) {
  const off = list.filter(i => i.until).sort((a, b) => a.until - b.until), over = list.filter(i => i.state === 'left' || i.state === 'built')
  return off.length || over.length ? panel('', off.length ? fold({id: 'off', name: 'ideas'}, 'clock', 'Not now', `${off.length} \u00b7 back on ${day(off[0].until)}`, el('ul', {className: 'hidden-ideas'}, off.map(i => hidden(i, ` \u00b7 put off on ${day(i.off)}`)))) : null,
    over.length ? fold({id: 'over', name: 'ideas'}, 'passed', 'Built or left', over.length, el('ul', {className: 'hidden-ideas'}, over.map(i => hidden(i, i.state === 'left' ? ' \u00b7 left' : ' \u00b7 built')))) : null) : null
}

// Where a file is that is on its way: its task, as the queue has it.
const ENDS = {Review: 'is done, and waits for you', 'To read': 'is done, and waits for you', Question: 'has a question'}
const DOES = {running: 'is running', paused: 'is paused', next: 'is queued', waiting: 'is queued', needs: 'needs you'}
/** @param {Idea} i */
function way(i) {
  const places = i.tasks.map(w => ({w, ...(find(w.id) || find(queue?.inside?.[w.id]))})), order = ['running', 'needs', 'paused', 'next', 'waiting']
  const {w, kind, t} = places.sort((a, b) => (order.indexOf(a.kind) + 9) % 9 - (order.indexOf(b.kind) + 9) % 9)[0]
  const [word, tone] = w.merged ? ['Merged', 'purple'] : t && mark(kind, t) || ['In line', 'soft'], noun = {build: 'build', spec: 'spec', research: 'research', review: 'review'}[w.type] || 'task'
  const does = w.merged ? 'is merged. Main is being read again' : kind === 'needs' && ENDS[t.kind] || DOES[kind] || 'is in line'
  return el('li', {}, link(`way-${i.id}`, taskAt(w.id), {className: 'line'}, el('span', {className: 'grow'}, i.name, el('span', {className: 'under small soft'}, `Its ${noun} ${does}${i.tasks.length > 1 ? ` \u00b7 ${i.tasks.length} tasks` : ''}`)),
    el('span', {className: `chip ${tone}`}, kind === 'next' && typeof word === 'number' ? `Next ${word}` : word)))
}
const onTheirWay = () => {
  const list = all().filter(i => i.state === 'way')
  return list.length ? panel('', head('Already on their way', count(list.length)), el('ul', {className: 'lines'}, list.map(way))) : null
}

const when = at => day(at) === day(Date.now()) ? clock(at) : `${day(at)}, ${clock(at)}`
const from = () => panel('', head('Where these come from', ideas?.reading ? el('span', {className: 'push soft'}, 'Reading\u2026') : null),
  ideas ? el('dl', {className: 'body'}, ideas.repos.map(r => [el('dt', {}, r.name), el('dd', {}, r.folders.map(f => el('div', {className: 'mono'}, f)), el('small', {}, r.at ? `Read at ${when(r.at)}` : r.failed ? 'Can\u2019t be read now' : 'Not read yet'))])) : el('p', {className: 'body soft'}, 'Reading the repos\u2026'))

export function ideasScreen() {
  const screen = (...main) => ({trail: [['Ideas', '#ideas']], main: [el('div', {className: 'stack'}, title('Ideas'), el('p', {className: 'soft text'}, 'Every spec and research file on main that isn\u2019t built yet, whoever wrote it. It stays here until you build it or leave it.')), ...main], side: [onTheirWay(), from()]})
  if (!ideas) return screen(panel('body', el('p', {className: 'soft'}, noIdeas ? `The ideas can\u2019t be read now. ${noIdeas}` : 'Reading the repos\u2026')))
  const open = waiting(), repos = ideas.repos.map(r => r.name).filter(name => open.some(i => i.repo === name))
  if (!repos.includes(repo)) repo = ''
  pills.hidden = repos.length < 2
  put(pills, ['', ...repos].map(r => el('button', {className: 'key pill', id: `ideas-of-${r}`, ariaPressed: String(r === repo), onclick: () => { repo = r; draw() }}, r || 'All repos', el('span', {className: 'mono'}, open.filter(i => !r || i.repo === r).length))))
  const mine = i => !repo || i.repo === repo, pending = ideas.repos.some(r => !r.at && !r.failed)
  return screen(pills, noIdeas ? el('p', {className: 'notice', role: 'status'}, `The ideas can\u2019t be read now, so this is how they were. ${noIdeas}`) : null, ideas.repos.filter(r => r.failed).map(r => el('p', {className: 'notice', role: 'status'}, `Can\u2019t read ${r.name} now.${r.at ? ` This is from ${when(r.at)}.` : ''}`)),
    GROUPS.map(g => group(g, open.filter(i => i.state === g[0] && mine(i)))),
    pending ? panel('body', el('p', {className: 'soft'}, 'Reading the repos\u2026')) : !open.length && ideas.repos.some(r => r.at) ? panel('body', el('p', {}, 'Nothing waits. Every spec on main is built, on its way, or left.')) : null,
    folded(all().filter(mine)))
}
