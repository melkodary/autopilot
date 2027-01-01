// What every screen has around it: the trail above it, what the page has to say, and the side with what belongs to it.
import {Fragment, useEffect, useLayoutEffect, useRef, type ReactNode} from 'react'
import {useLocation, useNavigationType} from 'react-router'
import {forget} from '../state'
import {arrive, go, isForPage, isUnder, type Crumb} from '../lib/place'
import {To} from './Basics'
import {Icon} from './Icon'
import {Notices} from './Notice'

/** The addresses in the side's list, and which one is open. Left and right go through them. */
export type Lines = {all: string[], at: number}

export function Screen({trail = [], lines, side, full, wide, children}: {trail?: Crumb[], lines?: Lines, side?: ReactNode, full?: boolean, wide?: boolean, children: ReactNode}) {
  const {pathname, state} = useLocation(), back = useNavigationType() === 'POP', up = trail.at(-2)?.[1] || '/', name = trail.at(-1)?.[0]
  const above = trail.map(([, address]) => address ?? ''), now = useRef({up, lines})
  now.current = {up, lines}

  useLayoutEffect(() => { document.body.className = full ? 'full' : wide ? 'no-side' : '' }, [full, wide])
  useEffect(() => { document.title = name ? `${name} · Autopilot` : 'Autopilot' }, [name])
  useLayoutEffect(() => { if (arrive(pathname, above, back, !back && !!state?.aim)) forget(true) }, [pathname])
  useLayoutEffect(() => isUnder(above))
  useEffect(() => {
    const press = (e: KeyboardEvent) => {
      if (!isForPage(e)) return
      const {up, lines} = now.current, by = {ArrowLeft: -1, ArrowRight: 1}[e.key]
      const to = e.key === 'Escape' ? location.pathname !== '/' && !e.repeat && up : by && lines && lines.at >= 0 && lines.all[lines.at + by]
      if (!to) return
      e.preventDefault()
      go(to)
    }
    addEventListener('keydown', press)
    return () => removeEventListener('keydown', press)
  }, [])

  return <>
    <div className="center">
      <nav className="trail" id="trail" aria-label="Where you are" hidden={!trail.length}>{trail.length ? <>
        <To id="trail-home" to="/">Overview</To>
        {trail.map(([name, address], i) => <Fragment key={i}><Icon what="go" />
          {i < trail.length - 1 ? <To id={`trail-${i}`} to={address!}>{name}</To> : <span aria-current="page">{name}</span>}</Fragment>)}
        <To id="close" to={up} className="close">Close <kbd>Esc</kbd></To></> : null}</nav>
      <div id="notices"><Notices /></div>
      <main id="main">{children}</main>
    </div>
    <aside id="side" aria-label="What belongs to what is open">{side}</aside>
  </>
}
