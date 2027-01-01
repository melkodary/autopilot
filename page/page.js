// Where the page starts.
import {where} from './address.js'
import {check, load, look, readBrake, readSessions, readStats, refresh} from './data.js'
import {draw} from './deck.js'
import {$, icon} from './dom.js'

// Dark or light: as the Mac is set, until the button says otherwise.
const system = matchMedia('(prefers-color-scheme:dark)')

function drawTheme() {
  const other = (localStorage.theme || (system.matches ? 'dark' : 'light')) === 'dark' ? 'light' : 'dark', b = $('theme')
  document.documentElement.dataset.theme = localStorage.theme || ''
  b.title = b.ariaLabel = `Switch to ${other} mode`
  b.replaceChildren(icon(other))
  b.onclick = () => {
    // Back to what the Mac is set to: follow it again.
    if (other === (system.matches ? 'dark' : 'light')) localStorage.removeItem('theme')
    else localStorage.theme = other
    drawTheme()
  }
}
system.onchange = drawTheme
addEventListener('storage', drawTheme)  // changed in another tab
drawTheme()

$('add-task').prepend(icon('add'))
draw()
load()
let last = ''
function opened() {
  const {screen, id} = where(), task = id && ['queue', 'decisions'].includes(screen) ? id : ''
  if (task && task !== last) check(task)  // going from one of its decisions to the next isn't opening it again
  last = task
  if (screen === 'brake') readBrake()  // its points are asked for only while it is open
  if (screen === 'stats') readStats()
}
opened()
if (where().screen !== 'brake') readBrake()
addEventListener('hashchange', opened)
// So that what starts and ends shows by itself.
setInterval(() => { if (!document.hidden) { look(); readSessions() } }, 10000)
setInterval(() => { if (!document.hidden) readBrake() }, 15000)
setInterval(() => { if (!document.hidden) refresh() }, 60000)
setInterval(() => { if (!document.hidden && where().screen === 'stats') readStats() }, 60000)
document.addEventListener('visibilitychange', () => {
  if (document.hidden) return
  refresh()
  readBrake()
  if (where().screen === 'stats') readStats()
})
