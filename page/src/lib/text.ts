// Times, lengths and words, as the page says them.
export const TONE: Record<string, string> = {Done: 'green', Running: 'green', Question: 'amber', Review: 'blue', 'To read': 'blue', Failed: 'red', 'Too fast': 'red', 'Hit a usage limit': 'red', Stopped: 'red', 'Stopped itself': 'red', 'Still going': 'red', 'Using a lot': 'red', 'Partly done': 'soft', Paused: 'soft'}  // the colour of each status, and of what the bell says

export const clock = (m: number | Date) => new Date(m).toLocaleTimeString('en-GB', {hour: '2-digit', minute: '2-digit'})
export const date = (m: number | Date) => new Date(m).toLocaleDateString('en-GB', {weekday: 'short', day: 'numeric', month: 'short'})
export const day = (m: number | Date) => date(m).split(' ').slice(1).join(' ')  // without the day of the week
/** When something happened: today only the time, in the six days before that with the weekday, else with the date. */
export function moment(m: number) {
  const start = (at: number) => new Date(at).setHours(0, 0, 0, 0), days = Math.round((start(Date.now()) - start(m)) / 864e5)
  return `${days <= 0 ? '' : days <= 6 ? `${new Date(m).toLocaleDateString('en-GB', {weekday: 'short'})} ` : `${day(m)} `}${clock(m)}`
}

export const length = (ms: number) => { const m = Math.round(ms / 6e4); return (m >= 60 ? Math.floor(m / 60) + ' h ' : '') + m % 60 + ' min' }
/** The same in fewer letters, such as 3 h 46. */
export const brief = (ms: number) => { const m = Math.round(ms / 6e4); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${String(m % 60).padStart(2, '0')}` : ''}` }
export const since = (from: number) => length(Math.max(0, Date.now() - from))
// How long since then, in one number.
export function age(from: number) {
  const m = Math.max(0, Math.round((Date.now() - from) / 6e4))
  return m < 60 ? `${m} min` : m < 2880 ? `${Math.round(m / 60)} h` : `${Math.round(m / 1440)} d`
}
export const ago = (from: number) => `${age(from)} ago`
// A length of time, to the second while it is short.
export function lasted(ms: number) {
  const s = Math.max(0, Math.round(ms / 1000)), m = Math.floor(s / 60)
  return s < 60 ? `${s} s` : m < 10 ? `${m} min${s % 60 ? ` ${s % 60} s` : ''}` : m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ''}`
}

export const upper = (text: string) => text && text[0].toUpperCase() + text.slice(1)
export const several = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`
/** With commas, and “and” before the last one. */
export const listed = (all: string[]) => all.map((x, i) => `${i ? i < all.length - 1 ? ', ' : ' and ' : ''}${x}`).join('')

export const HOW_TO_ADD = 'Add a task, or say “queue it” about an idea or a spec in any of your repos.'
export const STOPPED = 'The page isn’t running any more. Start it again, then try once more.'
export const SECRETS = 'Known kinds of keys are hidden. Others can still show.'
