// The one place that asks the server for something.
import {STOPPED} from '../lib/text'
import {Store} from '../lib/store'

/** What the server said when it didn't do it, in its own words. */
export class Refused extends Error {
  constructor(text: string, readonly status: number) { super(text) }
}

export const version = new Store({updated: false})  // whether the server is newer than the page that is open here
let first: string | null = null

async function ask(path: string, options?: RequestInit) {
  const answer = await fetch(`/api${path}`, options), now = answer.headers.get('X-Version')
  if (now) {
    first ??= now
    if ((now !== first) !== version.get('updated')) version.set({updated: now !== first})
  }
  return answer
}

export async function read<T>(path: string, signal?: AbortSignal): Promise<T> {
  const answer = await ask(path, {signal})
  if (!answer.ok) throw new Refused(await answer.text(), answer.status)
  return await answer.json()
}

/** Sent once, and never again by itself. `problem` is why it was refused, or nothing. */
export async function post(path: string, body: object): Promise<{problem: string, said: string}> {
  try {
    const answer = await ask(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}), said = await answer.text()
    return answer.ok ? {problem: '', said} : {problem: said || `The page answered with ${answer.status}.`, said: ''}
  } catch { return {problem: STOPPED, said: ''} }
}

export const query = (path: string, asked: Record<string, string | string[]>) =>
  `${path}?${Object.entries(asked).flatMap(([name, values]) => [values].flat().map(v => `${name}=${encodeURIComponent(v)}`)).join('&')}`
