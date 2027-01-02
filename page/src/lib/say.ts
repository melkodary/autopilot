// What the page says for a moment, at the bottom.
import {Store} from './store'

export const said = new Store({text: '', undo: undefined as (() => void) | undefined})
let quiet: ReturnType<typeof setTimeout>

/** `undo` is offered with it. */
export function say(text: string, undo?: () => void) {
  said.set({text, undo})
  clearTimeout(quiet)
  quiet = setTimeout(() => said.set({text: '', undo: undefined}), 6000)
}
