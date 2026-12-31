// Which of the two tabs is shown.
import {$} from './dom.js'
import {cover} from './panel.js'

export let view = location.hash === '#nights' ? 'nights' : 'queue'

export function show(next) {
  view = next
  history.replaceState(null, '', view === 'nights' ? '#nights' : location.pathname)
  drawView()
}

export function drawView() {
  $('team').hidePopover()
  for (const v of ['queue', 'nights']) {
    $(v).hidden = view !== v
    $(`tab-${v}`).ariaPressed = String(view === v)
  }
  cover()
}
for (const v of ['queue', 'nights']) $(`tab-${v}`).onclick = () => show(v)
