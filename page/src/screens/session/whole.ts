// Everything that a worker wrote and ran, or its subagent, as far as it was read. Only what is new is asked for. A view outlives its screen, so what
// was unfolded is there again on the way back. None of it is kept in the browser.
import {flushSync} from 'react-dom'
import {Refused, query, read} from '../../api/client'
import type {Agent, Break, Entry, StepHeld, WholeSession} from '../../api/server'
import {$} from '../../lib/place'
import {Store} from '../../lib/store'

export const ASK = 5000
const MOST = 200  // how many lines are drawn at first
const KEEP = 8  // views that are kept

/** What is known of a step once it was unfolded. */
type Inside = {open: boolean, fresh: boolean, trouble: string
  said?: StepHeld | null, how?: Entry['how'], parts: Record<number, StepHeld['parts'][number]>}  // `said` is null if it can't be read, and `parts` are those that were asked for whole
type State = '' | 'there' | 'starting' | 'unread' | 'gone' | 'unknown'
type Shown = {state: State, live: boolean, steps: number, all: number, agents: Agent[], items: Entry[], breaks: Break[], made: number  // `made` counts how often all lines were made anew
  from: number, only: boolean, news: Entry[]}  // the first line that shows, whether only its texts do, and what came while the end was out of sight

const panel = () => $('log')
const bottom = () => panel()?.getBoundingClientRect().bottom ?? 0
const atEnd = () => bottom() <= innerHeight + 40

export class Whole extends Store<Shown> {
  readonly asks: {id: string, agent: string}
  asked = 0
  shown = false  // whether it is on the screen
  #asking = false
  #read = 0
  #insides = new Map<number, Store<Inside>>()
  #reads = new Map<number, number>()

  constructor(id: string, agent: string) {
    super({state: '', live: false, steps: 0, all: 0, agents: [], items: [], breaks: [], made: 0, from: 0, only: false, news: []})
    this.asks = {id, agent}
  }

  async ask() {
    if (this.#asking) return
    this.#asking = true
    this.asked = Date.now()
    try {
      const said = await read<WholeSession>(query('/session', {...this.asks, after: String(this.#read)}))
      if (this.get('state') === 'there' || this.shown) this.#take(said)  // the first answer opens it, so that waits until you are back
    } catch (err) {
      if (err instanceof Refused) {
        if (err.status === 500) this.#fails('unread')
        else if (err.status === 404 && err.message !== 'Not found') this.#fails('unknown')  // the server from before an update says just that, for some seconds
      } else if (!(err instanceof TypeError)) {  // the page says so when it is gone
        console.error(err)
        this.#read = 0  // some of the lines may be missing, so all are made again
      }
    }
    this.#asking = false
  }

  // One that was read before stays as it was.
  #fails(state: State) { if (this.get('state') !== 'there') this.set({state}) }

  #take(said: WholeSession) {
    const was = this.get('state') === 'there'
    if (said.state !== 'there') {
      if (!was || said.state === 'gone') this.set({state: said.state, live: said.state === 'starting'})
      return
    }
    const there = this.shown && !!panel(), follows = there && atEnd(), before = bottom(), {state, live, steps, all, agents, breaks} = said
    const items = said.anew ? [] : [...this.get('items')], ended: number[] = []
    if (said.anew) {
      this.#insides.clear()
      this.#reads.clear()
    }
    for (const x of said.changed) {
      if (items[x.n]?.how !== x.how) ended.push(x.n)
      items[x.n] = x
    }
    for (const x of said.items) items[x.n] = x
    this.#read = said.at
    flushSync(() => this.set({state, live, steps, all, agents, breaks, items, ...said.anew ? {from: Math.max(0, said.items.length - MOST), made: this.get('made') + 1} : {},
      news: [...said.anew ? [] : this.get('news'), ...was && !follows ? said.items : []]}))
    for (const n of ended) this.#again(n)
    if (!this.shown || !panel()) return
    if (!was && live) this.end(false)
    else if (was && follows) scrollBy(0, bottom() - before)
  }

  /** What is under this step. */
  inside(n: number) {
    let one = this.#insides.get(n)
    if (!one) this.#insides.set(n, one = new Store<Inside>({open: false, fresh: false, trouble: '', parts: {}}))
    return one
  }
  unfold(n: number, open: boolean) {
    const one = this.inside(n)
    if (one.get('open') === open) return
    one.set({open})
    if (open && !one.get('fresh')) void this.look(n)
  }
  // It ended, so there is more in it now.
  #again(n: number) {
    const one = this.#insides.get(n)
    if (!one) return
    one.set({fresh: false})
    this.#reads.set(n, (this.#reads.get(n) ?? 0) + 1)  // an answer that is still to come is from before it ended
    if (one.get('open')) void this.look(n)
  }
  /** Reads what is under a step, or the rest of one `part` of it. */
  async look(n: number, part?: number) {
    const one = this.inside(n), rest = part !== undefined, mine = (this.#reads.get(n) ?? 0) + (rest ? 0 : 1)
    if (!rest) this.#reads.set(n, mine)
    const said = await read<StepHeld>(query('/step', {...this.asks, n: String(n), ...rest ? {all: '1'} : {}})).catch(() => null)
    if (one !== this.#insides.get(n)) return
    if (!rest) {
      if (mine === this.#reads.get(n)) one.set({said, fresh: !!said, trouble: '', how: this.get('items')[n]?.how})  // else it was asked again meanwhile, and that answer is newer
      return
    }
    if (!said) return one.set({trouble: 'The rest can’t be read now. Try again in a moment.'})
    flushSync(() => one.set({parts: {...one.get('parts'), [part]: said.parts[part]}, trouble: ''}))
    if (this.shown && one.get('fresh')) document.querySelectorAll<HTMLElement>(`#log [data-n="${n}"] pre`)[part]?.focus({preventScroll: true})  // its button is gone
  }

  /** Shows the lines before those that show. What is on the screen stays where it is. */
  earlier() {
    const log = panel()!.querySelector('[data-log]')!, top = log.firstElementChild!, was = top.getBoundingClientRect().top, first = log.querySelector(`[data-n="${this.get('from')}"]`)
    flushSync(() => this.set({from: 0}))
    let at = first
    while (this.get('only') && at && !at.matches('.wrote')) at = at.nextElementSibling
    focusOn(at?.querySelector('summary') ?? at ?? $('only'))  // the button is gone
    scrollBy(0, top.getBoundingClientRect().top - was)
  }

  seen() { if (this.get('news').length && atEnd()) this.set({news: []}) }
  end(press = true) {
    scrollBy(0, bottom() - innerHeight + 16)
    flushSync(() => this.set({news: []}))
    const last = panel()?.querySelector('[data-log]')?.lastElementChild
    if (press && last) focusOn(last.querySelector('summary') ?? last)  // the button is gone
  }
}

function focusOn(e: Element | null) {
  if (!(e instanceof HTMLElement)) return
  if (!e.matches('summary, a, button')) e.tabIndex = -1
  e.focus({preventScroll: true})
}

const views = new Map<string, Whole>()
export function viewOf(id: string, agent: string) {
  const key = `${id}/${agent}`, found = views.get(key) ?? new Whole(id, agent)
  views.delete(key)
  views.set(key, found)  // the latest at the end
  if (views.size > KEEP) views.delete(views.keys().next().value!)
  return found
}
