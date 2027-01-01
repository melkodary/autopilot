// Helpers that every part of the page uses.
export const $ = id => document.getElementById(id)

export function el(tag, props = {}, ...kids) {
  const e = document.createElement(tag)
  for (const [k, v] of Object.entries(props)) if (v !== null && v !== undefined) k in e && k !== 'style' ? e[k] = v : e.setAttribute(k, v)
  e.append(...kids.flat(Infinity).filter(k => k !== null && k !== undefined && k !== ''))
  return e
}

const ICONS = {
  add: '<path d="M12 5v14M5 12h14"/>',
  overview: '<rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/>',
  queue: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
  ideas: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-4 10.5c.7.7 1 1.5 1 2.5h6c0-1 .3-1.8 1-2.5A6 6 0 0 0 12 3z"/>',
  sessions: '<rect x="3" y="4.5" width="18" height="15" rx="2"/><path d="M7.5 9.5l3 2.5-3 2.5M13 15h3.5"/>',
  stats: '<path d="M5 20v-8M12 20V4M19 20v-11"/>',
  room: '<path d="M12 21a9 9 0 1 1 9-9M12 12l4-3"/>',
  move: '<path d="M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01" stroke-width="3"/>',
  top: '<path d="M5 4h14M12 20V9M7 13l5-5 5 5"/>',
  run: '<path d="M7 4.5v15l12-7.5z"/>',
  spin: '<path d="M12 3.5a8.5 8.5 0 1 1-8.5 8.5"/>',
  mockup: '<path d="M3.5 5h17v14h-17zM3.5 9h17M6.5 7h.01M9 7h.01"/>',
  research: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5L21 21"/>',
  spec: '<path d="M6 3.5h8l4.5 4.5v12.5H6zM14 3.5V8h4.5M9 12.5h6M9 16.5h6"/>',
  build: '<path d="M8.5 7L3.5 12l5 5M15.5 7l5 5-5 5"/>',
  review: '<circle cx="7" cy="5.5" r="2.5"/><circle cx="7" cy="18.5" r="2.5"/><circle cx="17" cy="8" r="2.5"/><path d="M7 8v8M17 10.5c0 3.5-5 3-9.5 5.8"/>',
  custom: '<path d="M12 3l1.9 5.6L19.5 10.5l-5.6 1.9L12 18l-1.9-5.6L4.5 10.5l5.6-1.9z"/>',
  edit: '<path d="M4 20l1-4.5L16.5 4a2.1 2.1 0 0 1 3 3L8 18.9zM14.5 6l3.5 3.5"/>',
  remove: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/>',
  pause: '<path d="M8.5 5v14M15.5 5v14" stroke-width="3"/>',
  dark: '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/>',
  light: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
  settings: '<path d="M4 7h9M19 7h1M4 17h1M11 17h9"/><circle cx="16" cy="7" r="2.7"/><circle cx="8" cy="17" r="2.7"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3.5 2"/>',
  cost: '<circle cx="12" cy="12" r="8.5"/><path d="M14.8 9.2c-.5-.9-1.5-1.4-2.8-1.4-1.6 0-2.8.8-2.8 2.1 0 3 5.8 1.3 5.8 4.3 0 1.3-1.3 2.1-3 2.1-1.4 0-2.5-.6-3-1.6M12 6v12"/>',
  agents: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6M16 4.9a3.5 3.5 0 0 1 0 6.2M18.3 14.7c2 .9 3.2 2.8 3.2 5.3"/>',
  model: '<rect x="6" y="6" width="12" height="12" rx="1.5"/><path d="M10 2.5V6M14 2.5V6M10 18v3.5M14 18v3.5M2.5 10H6M2.5 14H6M18 10h3.5M18 14h3.5"/>',
  changes: '<path d="M12 3l1.9 5.6L19.5 10.5l-5.6 1.9L12 18l-1.9-5.6L4.5 10.5l5.6-1.9zM19 16.5v4M17 18.5h4"/>',
  checks: '<path d="M4 6.5l1.5 1.5L8.5 5M4 16.5L5.5 18l3-3M12.5 7H20M12.5 17H20"/>',
  decisions: '<path d="M12 21v-7M12 14L5.5 7.5M12 14l6.5-6.5M5 12V7h5M14 7h5v5"/>',
  conflicts: '<path d="M6 3v4.5l12 9V21M18 3v4.5l-12 9V21"/>',
  left: '<circle cx="12" cy="7.5" r="4"/><path d="M4.5 21c0-4 3.3-6.5 7.5-6.5s7.5 2.5 7.5 6.5"/>',
  noticed: '<path d="M12 4L2.8 20h18.4zM12 10v4.5M12 17.3v.01"/>',
  question: '<circle cx="12" cy="12" r="8.5"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.7 2.2c-.8.5-1.2 1-1.2 1.9M12 16.7v.01"/>',
  fold: '<path d="M5 9l7 7 7-7"/>',
  stacked: '<circle cx="6" cy="5" r="2.3"/><circle cx="6" cy="12" r="2.3"/><circle cx="6" cy="19" r="2.3"/><path d="M6 7.3v2.4M6 14.3v2.4M12 5h8M12 12h8M12 19h8"/>',
  group: '<path d="M12 3l9 5-9 5-9-5zM3 13l9 5 9-5"/>',
  out: '<path d="M14 5H5v14h9M11 12h10M17 8l4 4-4 4"/>',
  apart: '<path d="M10 5H5v14h5M14 5h5v14h-5M12 9v6"/>',
  retry: '<path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3L20 9.5M20 4v5.5h-5.5"/>',
  open: '<path d="M6 3.5h8l4.5 4.5v12.5H6zM14 3.5V8h4.5"/>',
  go: '<path d="M9 5l7 7-7 7"/>',
  branch: '<circle cx="7" cy="5.5" r="2.5"/><circle cx="7" cy="18.5" r="2.5"/><circle cx="17" cy="8" r="2.5"/><path d="M7 8v8M17 10.5c0 3.5-5 3-9.5 5.8"/>',
  undecided: '<circle cx="12" cy="12" r="6"/>',
  back: '<path d="M15 5l-7 7 7 7"/>',
  dot: '<path d="M12 12h.01" stroke-width="7"/>',
  todo: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  passed: '<path d="M4.5 12.5l5 5 10-11"/>',
  failed: '<path d="M6 6l12 12M18 6L6 18"/>',
  'not run': '<path d="M5 12h14"/>'}

export function icon(what, className = '') {
  const t = document.createElement('template')
  t.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true" class="${className}">${ICONS[what]}</svg>`
  return t.content.firstChild
}

// The colour of each status.
export const TONE = {Done: 'green', Running: 'green', Question: 'amber', Review: 'blue', 'To read': 'blue', Failed: 'red', 'Too fast': 'red', 'Hit a usage limit': 'red', Stopped: 'red', 'Partly done': 'soft', Paused: 'soft'}

/** @param {number | Date} m */
export const clock = m => new Date(m).toLocaleTimeString('en-GB', {hour: '2-digit', minute: '2-digit'})

/** @param {number | Date} m */
export const date = m => new Date(m).toLocaleDateString('en-GB', {weekday: 'short', day: 'numeric', month: 'short'})

export const length = ms => { const m = Math.round(ms / 6e4); return (m >= 60 ? Math.floor(m / 60) + ' h ' : '') + m % 60 + ' min' }
export const since = from => length(Math.max(0, Date.now() - from))
// How long since then, in one number.
export function age(from) {
  const m = Math.max(0, Math.round((Date.now() - from) / 6e4))
  return m < 60 ? `${m} min` : m < 2880 ? `${Math.round(m / 60)} h` : `${Math.round(m / 1440)} d`
}
export const ago = from => `${age(from)} ago`

let quiet

export function say(text) {
  $('said').textContent = text
  clearTimeout(quiet)
  quiet = setTimeout(() => $('said').textContent = '', 6000)
}

export const HOW_TO_ADD = 'Add a task, or say \u201cqueue it\u201d about an idea or a spec in any of your repos.'

export const upper = text => text && text[0].toUpperCase() + text.slice(1)

export const STOPPED = 'The page isn\u2019t running any more. Start it again, then try once more.'

// What stays as it was when the page is loaded again. Without a value it says what was kept.
export function keep(name, value) {
  if (value === undefined) try { return JSON.parse(sessionStorage[name]) } catch { return null }
  sessionStorage[name] = JSON.stringify(value)
  return value
}

// Reads from the server. A lost connection is tried again for some seconds: the page may just be starting again after an update.
export async function read(path, patience = 15000) {
  const end = Date.now() + patience
  for (;;) {
    try { return await fetch(path) } catch (err) { if (Date.now() >= end) throw err }
    await new Promise(done => setTimeout(done, 1000))
  }
}

/** @param {string} path @param {object} body @param {(said: string) => void} [done] */
export async function post(path, body, done = () => {}) {  // why it was refused, or nothing
  try {
    const r = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}), said = await r.text()
    if (r.ok) done(said)
    return r.ok ? '' : said
  } catch { return STOPPED }
}

// Shows these in a part of the page. What is the same as before stays, with its focus, its selection and what was typed.
export function put(parent, ...kids) {
  kids = kids.flat(Infinity).filter(Boolean)
  kids.forEach((kid, i) => {
    const old = parent.children[i]
    if (old === kid || old?.isEqualNode(kid)) return
    if (old && parent.children.length >= kids.length && !kids.includes(old)) old.replaceWith(kid)
    else parent.insertBefore(kid, old || null)
  })
  while (parent.children.length > kids.length) parent.lastElementChild.remove()
}

// The pieces that every screen is made of.
export const title = (text, className = '') => el('h1', {id: 'title', tabIndex: -1, className}, text)
export const chip = (word, tone = TONE[word]) => el('span', {className: `chip ${tone}`}, word)
export const label = word => el('span', {className: `kind ${TONE[word]}`}, word)
export const link = (id, href, props, ...kids) => el('a', {id, href, ...props}, ...kids)
export const outside = (id, href, className, text) => link(id, href, {className, target: '_blank', rel: 'noreferrer'}, text)
export const panel = (className, ...kids) => el('section', {className: `panel ${className}`}, ...kids)
export const head = (name, ...kids) => el('div', {className: 'head'}, el('h2', {}, name), ...kids)
export const count = n => el('span', {className: 'count'}, n)
export const several = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

// The one kind of screen for what can't be shown: what is wrong, and a way home.
export const wrong = (what, ...more) => [el('div', {className: 'stack'}, title('This can\u2019t be shown'), el('p', {}, what),
  el('div', {className: 'row'}, ...more, link('home', '#', {className: 'key'}, 'Back to the overview')))]
export const reading = (what, note) => [el('div', {className: 'stack'}, title(what), el('p', {className: 'soft'}, note))]
