// What the page says for a moment, at the bottom.
import {Store} from './store'

export const said = new Store({text: ''})
let quiet: ReturnType<typeof setTimeout>

export function say(text: string) {
  said.set({text})
  clearTimeout(quiet)
  quiet = setTimeout(() => said.set({text: ''}), 6000)
}
