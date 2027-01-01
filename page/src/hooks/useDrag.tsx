// Putting the rows of a list in another order, by dragging them or with the arrow keys.
import {useEffect, useRef, useState, type KeyboardEvent, type PointerEvent, type RefObject} from 'react'
import {began, dropped} from '../lib/dragging'
import {Icon} from '../parts/Icon'

/** The rows of a list that can be moved: their ids in order, how many of them are `shown`, the first place that one can get, what moves one,
 * and what is called before the keys do, which returns whether they can't. */
type Line = {ids: string[], shown?: number, least?: number, move: (id: string, to: number) => void, before?: (to: number) => boolean}

export function useDrag<T extends HTMLElement>({ids, shown = ids.length, least = 0, move, before}: Line) {
  const list = useRef<T>(null), [drag, setDrag] = useState<{id: string, at: number, to: number} | null>(null)
  const now = useRef({ids, least, move}), stop = useRef<(() => void) | null>(null)
  now.current = {ids, least, move}
  useEffect(() => () => stop.current?.(), [])

  function begin(id: string, event: PointerEvent<HTMLButtonElement>) {
    if (event.button || dropped() || !list.current) return
    const grip = event.currentTarget, row = grip.closest('li')!, others = [...list.current.children].filter(li => li !== row)
    const at = now.current.ids.indexOf(id), from = event.clientY + scrollY, end = began()
    let y = event.clientY, to = at, over = false
    grip.setPointerCapture(event.pointerId)
    setDrag({id, at, to})
    function follow() {
      if (over) return
      if (y < 60) scrollBy(0, -10)
      else if (y > innerHeight - 60 && row.getBoundingClientRect().bottom < document.documentElement.scrollHeight - scrollY) scrollBy(0, 10)
      row.style.transform = `translateY(${y + scrollY - from}px)`
      const place = Math.max(now.current.least, others.filter(li => { const box = li.getBoundingClientRect(); return y > box.top + box.height / 2 }).length)
      if (place !== to) setDrag({id, at, to: to = place})
      requestAnimationFrame(follow)
    }
    function finish(drop: boolean) {
      if (over) return
      over = true
      stop.current = null
      removeEventListener('keydown', escape, true)
      grip.onpointermove = grip.onpointerup = grip.onpointercancel = null
      row.style.transform = ''
      setDrag(null)
      if (drop && to !== at) now.current.move(id, to)
      end()  // what arrived meanwhile shows now
    }
    const escape = (e: globalThis.KeyboardEvent) => { if (e.key === 'Escape') { e.preventDefault(); finish(false) } }
    addEventListener('keydown', escape, true)
    grip.onpointermove = e => { y = e.clientY }
    grip.onpointerup = () => finish(true)
    grip.onpointercancel = () => finish(false)
    stop.current = () => finish(false)
    follow()
  }

  function press(id: string, event: KeyboardEvent) {
    const by = {ArrowUp: -1, ArrowDown: 1}[event.key], at = ids.indexOf(id)
    if (!by || dropped()) return
    event.preventDefault()
    if (!ids[at + by] || before?.(at + by)) return
    move(id, at + by)
  }

  return {
    list: list as RefObject<T>,
    /** The handle of a row. */
    grip: (t: {id: string, name: string}) => {
      const label = `Move ${t.name}: drag it, or use the up and down arrow keys`
      return <button className="icon grip" id={`move-${t.id}`} title={label} aria-label={label} onPointerDown={e => begin(t.id, e)} onKeyDown={e => press(t.id, e)}><Icon what="move" /></button>
    },
    /** How a row looks while one is dragged: that one, and where it would be dropped. */
    look: (id: string) => {
      if (!drag) return ''
      if (drag.id === id) return 'dragged'
      const others = ids.slice(0, shown).filter(x => x !== drag.id), at = others.indexOf(id)
      return drag.to === drag.at ? '' : at === drag.to ? 'drop-before' : drag.to >= others.length && at === others.length - 1 ? 'drop-after' : ''
    }
  }
}
