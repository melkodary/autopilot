// The forms that are being written: a new task, one edit, and a new task that is filled in from a finished one. Each keeps what is typed in it
// until that is sent or discarded, whatever screen is open.
import {post} from '../../api/client'
import {changed, load, showQueue} from '../../api/queries'
import type {Item, Queue} from '../../api/server'
import {$, go, here, taskAt} from '../../lib/place'
import {say} from '../../lib/say'
import {Store} from '../../lib/store'
import {upper} from '../../lib/text'
import {mayBeUnsent} from '../../state'
import type {From, Given} from './given'

export type Values = {name: string, repo: string, type: string, task: string, sources: string, after: string, stack: boolean, model: string, effort: string, auto_merge: boolean}
export type Field = keyof Values
export type Form = {
  n: number, id?: string, at?: string, group: boolean  // which one it is: the task that is edited, or the address of what it is filled in from
  values: Values, base: Partial<Values> | null, labels: Partial<Record<Field, string>>  // `base` is what it was given, for the fields it has
  named: boolean, stamp?: string, changes?: object | null, open: boolean, sending: boolean, problem: string
}
export type Slot = 'adding' | 'editing' | 'filling'
export const forms = new Store<Record<Slot, Form | null>>({adding: null, editing: null, filling: null})

const EMPTY: Values = {name: '', repo: '', type: '', task: '', sources: '', after: '', stack: false, model: '', effort: '', auto_merge: false}
let made = 0
export const make = (q: Queue, id?: string, at?: string): Form => ({n: ++made, id, at, group: !!(id && q.edit[id]?.group), values: EMPTY, base: null, labels: {}, named: false, open: false, sending: false, problem: ''})

/** The fields that hold something typed or chosen here. A name counts once it isn't the suggested one. */
export const touched = (f: Form | null) => f?.base ? (Object.keys(f.base) as Field[]).filter(k => f.values[k] !== f.base![k] && (k !== 'name' || f.named)) : []
mayBeUnsent(() => [forms.get('adding'), forms.get('editing'), forms.get('filling')].some(f => touched(f).length))

/** Gives every field that wasn't touched here its value, and leaves the others. */
function fill(f: Form, given: Partial<Values>): Form {
  const mine = touched(f)
  return {...f, base: given, values: {...EMPTY, ...given, ...Object.fromEntries(mine.map(k => [k, f.values[k]]))}, labels: Object.fromEntries(mine.map(k => [k, f.labels[k]]))}
}

function suggestedName(f: Form) {
  if (f.at) return f.base?.name ?? ''
  const said = f.values.task.trim(), source = f.values.sources.trim().split('\n')[0], pr = source.match(/\/pull\/(\d+)/)
  const from = pr ? `review pr ${pr[1]}` : source.replace(/[?#].*$/, '').replace(/\/+$/, '').split('/').pop()!.replace(/\.\w+$/, '').replace(/^\d{4}-\d\d-\d\d-|-design$/g, '')
  const words = (said || from).normalize('NFKD').replace(/[\u0300-\u036f\u2019']/g, '').match(/[a-z0-9]+/gi) ?? []  // what a name can hold
  return words.slice(0, 5).join(' ').slice(0, 50)
}
const withName = (f: Form): Form => f.id || f.named ? f : {...f, values: {...f.values, name: suggestedName(f)}}

/** What the queue says of the task that is edited. */
function asked(q: Queue, id: string) {
  const edit = q.edit[id]
  if (!edit) return null
  const {task, model, effort, stamp} = edit
  return {stamp, given: edit.group ? {task, model, effort} : {task, model, effort, type: edit.type, sources: edit.sources, after: edit.after, stack: !!edit.stack, auto_merge: !!edit.auto_merge}}
}
function blank(q: Queue, given: Given | null, filling: boolean) {
  const {changes: _, ...rest} = given ?? {changes: null}, {repos, chosen, stack} = q.form
  return {stamp: JSON.stringify(filling ? given : [repos[0], chosen, stack]), given: {...EMPTY, repo: repos[0], stack, model: chosen.model, effort: chosen.effort, ...rest}}
}
/** What is known now that the form could be given. */
export const nowFor = (f: Form, q: Queue, from?: From) => f.id ? asked(q, f.id) : from && !from.given ? null : blank(q, from?.given ?? null, !!from)

/** The form with what is known now, without touching what was typed in it. The same one if nothing is new. */
export function renewed(f: Form, q: Queue, from?: From): Form {
  const now = nowFor(f, q, from), anew = f.id || from ? now && (!f.base || !touched(f).length) : true
  return !now || !anew || now.stamp === f.stamp ? f : withName({...fill(f, now.given), stamp: now.stamp, changes: from?.given?.changes})
}
/** Keeps what was typed here, and takes the rest from the task as it is now. */
export function rebase(f: Form, q: Queue) {
  const now = asked(q, f.id!)
  if (now) forms.set({editing: {...fill(f, now.given), stamp: now.stamp, problem: ''}})
}

/** Something was typed or chosen. `label` is what the list calls it. */
export function write<K extends Field>(slot: Slot, k: K, value: Values[K], label?: string) {
  const f = forms.get(slot)
  if (!f) return
  const next: Form = {...f, values: {...f.values, [k]: value}, labels: {...f.labels, [k]: label}}
  if (k === 'name') next.named = value !== ''
  forms.set({[slot]: k === 'name' || f.group ? next : withName(next)})
}
export const change = (slot: Slot, now: Partial<Form>) => { const f = forms.get(slot); if (f) forms.set({[slot]: {...f, ...now}}) }

/** What can be chosen, with what is chosen now even if it isn't there any more. */
export const choices = (f: Form, k: Field, all: [value: string, name: string][]): [value: string, name: string][] => {
  const value = String(f.values[k])
  return all.some(o => o[0] === value) ? all : [...all, [value, f.labels[k] ?? value.split('\n').join(' and ')]]
}
export const titled = (list: string[]) => list.map((x): [string, string] => [x, upper(x)])

/** Whether it can start from the PR of the task before it: only one in the same repo leaves a branch for that. */
export function canStack(f: Form, q: Queue) {
  const repo = f.id ? q.edit[f.id]?.repo : f.values.repo, before = f.values.after.split('\n')
  return q.form.earlier.some(t => before.includes(t.id) && t.repo === repo)
}
/** Only what a task makes on a branch of its own, from main, merges by itself. A group has no such switch. */
export const canMerge = (f: Form, q: Queue) => ['build', 'custom'].includes(f.values.type) && !(canStack(f, q) && f.values.stack) && !(f.id && q.edit[f.id]?.auto_merge === null)

/** Shows the task as it was just saved. */
function edited(id: string, said: string) {
  let now: {edit?: Queue['edit'][string], about?: object}
  try { now = JSON.parse(said) } catch { return }  // the server from before an update says only that it is done
  const {edit, about} = now, of = <T extends {id: string}>(t: T): T => t.id === id ? {...t, ...about} : t, all = (list: Item[]) => list.map(t => of(t.group ? {...t, group: t.group.map(of)} : t))
  if (edit) showQueue(q => ({...q, edit: {...q.edit, [id]: edit}, tonight: all(q.tonight), waiting: all(q.waiting)}))
}

export async function submit(slot: Slot, q: Queue, from?: From) {
  const f = forms.get(slot)
  if (!f || f.sending) return
  const at = here(), {name, repo, type, task, sources, after, stack, model, effort, auto_merge} = f.values, sent = JSON.stringify(f.values)
  change(slot, {problem: '', sending: true})
  const own = f.id ? {} : {name, repo}, rest = f.group ? {} : {...type ? {type} : {}, sources, after, ...canStack(f, q) && stack ? {stack: 'on'} : {}, ...canMerge(f, q) ? {auto_merge} : {}}
  const {problem, said} = await post(f.id ? '/edit' : '/add', {...own, task, model, effort, ...rest, ...f.id ? {id: f.id, stamp: f.stamp} : {}, ...from ? {changes: f.changes} : {}})
  const now = forms.get(slot), mine = now?.n === f.n
  if (problem) {
    if (mine) change(slot, {problem, sending: false})
    if (f.id) void load()  // the file may have changed
    if (here() !== at) return say(`Not ${f.id ? 'saved' : 'added'}. ${problem}`)
    return void setTimeout(() => $('f-problem')?.scrollIntoView({block: 'center'}))
  }
  if (f.id) edited(f.id, said)
  say(f.id ? 'Saved.' : 'Added to the queue.')
  void changed()
  if (here() === at) go(taskAt(f.id ?? said))
  if (!mine) return from?.added?.()  // it was discarded meanwhile, and is in the queue all the same
  if (JSON.stringify(now.values) !== sent) return change(slot, {sending: false})  // more was typed since, which isn't sent
  forms.set({[slot]: null})
  from?.added?.()
}
