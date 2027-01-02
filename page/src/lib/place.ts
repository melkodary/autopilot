// Where you are on the page, and getting from one place to the next. Going back to one puts the focus and the page where they were.
import {dropped} from './dragging'

export const taskAt = (id: string) => `/queue/${encodeURIComponent(id)}`
export const editAt = (id: string) => `/edit/${encodeURIComponent(id)}`
export const decisionsAt = (id: string, n?: number) => `/decisions/${encodeURIComponent(id)}${n ? `/${n}` : ''}`
export const changesAt = (id: string, part?: string) => `/add/${encodeURIComponent(id)}${part ? `/${part}` : ''}`  // the form of a new task that makes the changes to this one, or only a `part` of them
export const nextAt = (id: string) => `/next/${encodeURIComponent(id)}`  // the form of the task that comes after this research or spec
export const readyAt = (id: string) => `/ready/${encodeURIComponent(id)}`  // the form of a ready-made task
export const adjustAt = (id: string) => `/adjust/${encodeURIComponent(id)}`  // the form of a new task, filled in from a ready-made one
export const mockupAt = (id: string, pr: string, n = 1) => `/mockup/${encodeURIComponent(id)}/${pr}/${n}`  // the number of the PR, and which of its mockups
export const sessionAt = (id: string, agent?: string) => `/session/${encodeURIComponent(id)}${agent ? `/${encodeURIComponent(agent)}` : ''}`  // what a worker wrote and ran, or its subagent
export const usedAt = (id: string) => `/used/${encodeURIComponent(id)}`  // where its time went, and what it took from the Mac
export const nightAt = (night: {id: string}, n?: number) => `/nights/${encodeURIComponent(night.id)}${n ? `/${n}` : ''}`

export const $ = (id: string) => document.getElementById(id)
export const here = () => location.pathname
/** What an address is made of, or nothing if it isn't one, such as with a % that stands for nothing. */
export function partsOf(address: string) {
  try { return address.split('/').map(part => decodeURIComponent(part)) } catch { return null }
}

/** The name of a place, and its address. */
export type Crumb = [name: string, address?: string]

let place: {address: string, above: string[]} | null = null  // the screen that is shown, and the addresses above it
let came: string | null = null  // the one before it
const opened: Record<string, string> = {}, scrolls: Record<string, number> = {}  // for each address: the link that was used there, and how far down it was
let wanted: string | null = null  // what gets the focus on the next screen, if not what usually does
let asking = false  // whether the browser asks something
let navigate: (address: string) => void = () => {}

export const moveWith = (how: typeof navigate) => { navigate = how }

/** The screen that was open before this one. */
export const cameFrom = () => came

export function go(address: string, focus: string | null = null) {
  scrolls[here()] = scrollY
  wanted = address === here() ? null : focus
  if (address !== here()) navigate(address)
}

/** Where a screen at `address` comes from if opening it closes another one, and whether it does. `back` is whether the browser's own buttons were used. */
export function closing(address: string, back: boolean) {
  const from = place?.address
  return from !== undefined && from !== address && (back || from !== '/' && ['/', ...place!.above].includes(address)) ? from : null
}

const rowOf = (e: HTMLElement | undefined) => e?.dataset.to ? e.querySelector<HTMLElement>('[id^=row-]') : e

/** A screen is there now. `aimed` is whether it goes to a part of it by itself. */
export function arrive(address: string, above: string[], back: boolean, aimed: boolean) {
  const from = place?.address, closed = closing(address, back)
  place = {address, above}
  if (from === undefined || from === address) return false
  came = from
  const first = wanted && $(wanted)
  wanted = null
  if (aimed) return true
  const links = [...document.querySelectorAll<HTMLElement>('#main a, #main [data-to], #side a')], last = opened[address] && $(opened[address]) || undefined
  const row = !first && closed && (last?.getAttribute('href') === from ? last : rowOf(links.find(a => (a.dataset.to || a.getAttribute('href')) === from)) || last)
  scrollTo(0, closed && !first ? scrolls[address] || 0 : 0)
  const to = first || row || null
  ;(to || $('title'))?.focus({preventScroll: true})
  to?.scrollIntoView({block: 'nearest'})
  return true
}
/** What is above the screen that is shown now: it may only have been read since it opened. */
export const isUnder = (above: string[]) => { if (place) place.above = above }

/** The browser's own question. The key that answers it is not meant for the page. */
export function ask(text: string) {
  asking = true
  const yes = confirm(text)
  setTimeout(() => { asking = false }, 200)
  return yes
}

/** Whether a key is for the page: not in a text field, during a drag, or while the browser asks something. */
export const isForPage = (e: KeyboardEvent, shift = false) => !(e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey || e.shiftKey && !shift || dropped() || asking || hasDialog()
  || (e.target as Element).closest?.('input:not(.quick input, label.line input[type=checkbox]), textarea, select'))
/** Whether the palette or the list of keys is open, which have the keys to themselves. */
export const hasDialog = () => !!document.querySelector('dialog[open]')

history.scrollRestoration = 'manual'
addEventListener('popstate', () => { if (place) scrolls[place.address] = scrollY }, true)
addEventListener('click', e => {  // before the link is followed
  const a = (e.target as Element).closest?.<HTMLElement>('a[href^="/"]')
  if (!a || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
  if (a.closest('#main, #side')) opened[here()] = a.id
  scrolls[here()] = scrollY
}, true)

// What has the focus may be taken from the page, such as a button that did its work. Then what has its name now gets it, or the title.
let focused: HTMLElement | null = null
addEventListener('focusin', e => { focused = e.target as HTMLElement })
addEventListener('focusout', e => {
  const left = e.target
  setTimeout(() => { if (focused === left && focused?.isConnected && document.activeElement !== left) focused = null })
})
new MutationObserver(() => {
  if (!focused || focused.isConnected || document.activeElement && document.activeElement !== document.body) return
  const now = focused.id && $(focused.id) || $('title')
  focused = null
  now?.focus({preventScroll: true})
}).observe(document, {childList: true, subtree: true})
