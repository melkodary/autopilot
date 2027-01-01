// What the page knows that isn't from the server, and that outlives the screen it is on. A component that uses a part of it is drawn again when that changes.
import {useSyncExternalStore} from 'react'

type Entries<T> = {[K in keyof T]: T[K] extends Record<string, infer V> ? V : never}

export class Store<T extends object> {
  #now: T
  #listeners = new Set<() => void>()

  constructor(start: T) { this.#now = start }

  get = <K extends keyof T>(key: K) => this.#now[key]
  set = (changes: Partial<T>) => {
    this.#now = {...this.#now, ...changes}
    for (const tell of [...this.#listeners]) tell()
  }

  /** Changes one entry of a part that is a list of names. Without a value it goes. */
  put = <K extends keyof T>(key: K, name: string, value?: Entries<T>[K]) => {
    const {[name]: _, ...others} = this.#now[key] as Record<string, unknown>
    this.set({[key]: value === undefined ? others : {...others, [name]: value}} as Partial<T>)
  }

  #subscribe = (tell: () => void) => {
    this.#listeners.add(tell)
    return () => { this.#listeners.delete(tell) }
  }
  use = <K extends keyof T>(key: K) => useSyncExternalStore(this.#subscribe, () => this.#now[key])
}

// What stays as it was when the page is loaded again.
export const keep = (name: string, value: unknown) => { sessionStorage[name] = JSON.stringify(value) }
export function kept<T>(name: string): T | null {
  try { return JSON.parse(sessionStorage[name]) } catch { return null }
}
