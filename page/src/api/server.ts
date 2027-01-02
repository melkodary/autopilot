// What the server answers. tests/check_types.py compares it with real answers. A field with a `?` is not always there.

export interface Choice { model: string, effort: string }
export interface Named { id: string, name: string }

// What the worker reported.
export interface Check { what: string, result: '' | 'passed' | 'failed' | 'not run', note: string }
export interface Conflict { where: string, how: string, yours: boolean }
export interface Decision {
  what: string, why?: string, other_way?: string, size?: string, if_you_disagree?: string
  new?: boolean, was?: string, tried?: {want: string, why: string, at: string}
}
export interface Section extends Named {  // one task of a group
  type: string, word: string, built: string, changes: string[], commits: string[], ask: string, branch: string, unmarked: boolean
}
interface Report {
  reported: boolean, conflicts: Conflict[], changes: string[], checks: Check[], decisions: Decision[], left: string[], noticed: string[]
  stacked?: string[], on?: string  // the tasks whose PRs are built on each other, and what the one below is called while it is open
  branch: string | null, type: string, sections?: Section[], cards?: string | null, forgotten?: boolean, auto_merge: boolean, can_merge?: boolean  // whether it merges by itself, and has the switch for that
}

// The step after research or a spec.
export interface Step {
  task: string, session: string, name: string, stem: string, from: string, type: string, file: string, phases: string[], numbers: number[]
  state: 'queued' | 'sent' | 'open' | 'reading' | 'offered' | 'gone', left: boolean, unread: boolean
  queued: (Named & {over: boolean})[], waits: (Named & {n: number})[], later: Named | null
}

// Whether a task that waits for the owner can go on in the `session` of its last run, or `why` not. `note` is what autopilot would tell it, and
// `reading` what reading it again costs, in dollars.
export interface GoOn { can: boolean, why: string | null, note: string, reading: number | null, session: string | null }
// A run that a task had: how it ended and `why`, and how long it `took`. `there` is whether Claude Code still has its session.
export interface Try {
  n: number, at: number, how: string, why: string, took: number | null, cost: number | null, by_itself: boolean, went_on: boolean, session: string, there: boolean
}
interface Tried { tries?: Try[] }  // the latest first. Not from the server before an update

export interface Hindered { kind: string, text: string }
export interface ChangesSent { n: number, changes: {[decision: string]: string}, conflict: boolean, failed: boolean, error: string, at: number | null }
interface Finished extends Report, Tried {
  only_report: boolean, group?: true | Member[], sent?: ChangesSent, came?: {text: string, at: number, conflict: boolean}, answer?: string, reading?: number | null
}

// The table of agents in the spec of a build. `says` is why there are no phases.
export interface Phase { number: number | null, name: string, agents: {work: string, on: string, wrong: boolean}[] }
export interface Plan { phases: Phase[], says: string }

// A task as it was written. Nothing of this is there if its file can't be read.
interface Written { type?: string, led?: string, task?: string, sources?: string[], after?: string[], stack?: boolean, auto_merge?: boolean, can_merge?: boolean, plan?: Plan | null, made_from?: string }
export interface Member extends Named, Written {}
interface OfGroup { own_lead?: boolean, queued?: string, group?: Member[], warnings?: string[] }
interface Basics { repo: string, name: string, changes: number, conflict: boolean }
interface Session { session: string, command: string, kept: number | null }

export interface Item extends Basics, Written, OfGroup, Tried { id: string, note: string, ready: boolean, able: boolean, unfit: string | null }
export interface Paused extends Item { by_owner: boolean, waits: boolean }
export interface Run extends Basics, Written, OfGroup, Session, Tried { id: string, of: string, from: number, pausing: boolean, asked: boolean
  stopping?: boolean }  // whether "Stop now" was pressed. Not from the server before an update
export interface Need extends Finished, Omit<OfGroup, 'group'> {
  group?: true | Member[], task: string, repo: string, name: string, title: string, pr: string | null, at: number | null, kind: string, text: string
  hint?: string, misfit?: string, recommend?: string, stuck?: boolean, go_on?: GoOn, session?: string, hindered?: Hindered | null, next?: Step[], led?: string, task_text?: string
}
export interface Done extends Finished { id: string, name: string, repo: string, pr: string | null, at: number, built: string, how: string, next: Step[]
  by_itself?: true, not_pulled?: string }  // of one that merged by itself. `not_pulled` is why main was not pulled after it
export interface Sent extends Finished { id: string, name: string, repo: string, pr: string | null, built: string, hindered: Hindered | null }

interface EditGroup extends Choice { name: string, group: true, type?: never, task: string, best: Choice | null, stamp: string, repo: string }
interface EditTask extends Choice { group?: never, best?: never, name: string, type: string, task: string, sources: string, after: string, stamp: string, repo: string, stack: boolean }

// The texts that are queued with one press, by the names of their files. `in` is where each is for each repo: the task that is there now, or when it last ran.
// An empty model or effort is the owner's default.
export interface MadeText extends Named, Choice { gives: string, type: string, task: string, sources: string, stamp: string }
export interface Made extends MadeText { in: {[repo: string]: {task?: string, last?: number}} }
export interface ReadyMade { all: Made[], broken: {id: string, problem: string}[]
  removed?: number }  // how many examples were removed. Not from a server that can't change them yet, and then `all` has no texts

export interface Queue {
  form: {repos: string[], efforts: string[], chosen: Choice, models: string[], stack: boolean, earlier: (Named & {repo: string})[]}
  inside: {[task: string]: string}, edit: {[task: string]: EditTask | EditGroup}
  needs: Need[], runs: Run[], running: Run | null, paused: Paused[], tonight: Item[], waiting: Item[], recent: Done[], onward: Done[]
  became: {[task: string]: string}, sent: {[task: string]: Sent}, fable_next: boolean, adopted: Adopted[]
  ready_made?: ReadyMade  // not from the server before an update
}

export interface Ran extends Omit<Report, 'changes'>, Session {
  task: string, repo: string, name: string, changes: string[], conflict: boolean, from: number, to: number, tasks_of?: string[], each?: {[task: string]: string}
  round: number | null, changed: string, status: string, built: string, split: string | null, resumed: boolean, pr: string | null, by_hand: boolean
  lead: string, models: string, question: {ask: string, why: string, recommend: string}, cost: string, agents: {role: string, on: string}[] | null
}
export interface Night { id: string, label: string, headline: string, summary: string, tasks: Ran[], adopted: Ended[] }

export interface Program {
  on: boolean, kind: string, text: string, starts: number | null, running: string[] | null, auto: boolean
  page: {building: boolean, failed: string}  // whether a new page is being built, and why the last one couldn't be
  stopped_sessions: {session: string, title: string, used: string, why: string, at: number, dollars?: number, agents?: number, helped?: number}[]
}

// What happened, the latest first, with all that is new. `upto` is how far in the ledger it goes, which is sent back once the owner looked.
// It opens the `task`, or else run `n` of the `night`. Without `n` that is the whole night. A `session` is one of the owner's own.
export interface Happened {
  id: string, at: number, new: boolean, word: string, name: string, text: string, task: string | null, night: string | null, n: number | null, session: string | null
}
export interface Bell { upto: number, rows: Happened[] }

export interface Usage {
  live?: boolean, saved?: string | null, plan?: boolean  // false if the plan's limits are switched off
  limits: {key: string, name: string, used: number, stop: number, resets: string | null, warning: string | null}[]
}

export type Value = string | number | boolean
export interface Setting {
  key: string, value: any, group: string, kind: 'number' | 'tick' | 'choice', at: string[], default: Value, label: string, note: string, options: string[] | null, when?: 'next start' | 'new tasks' | 'next task' | 'now'
  low?: number, high?: number, unit?: string, whole?: boolean
}

export interface Question {
  number: number, place: number, q: string, at: number, began?: number, a?: string, change?: string, took?: boolean, answered?: number, seen?: boolean, blind?: boolean, failed?: string
}
export interface Mark { mark: string, want?: string, late?: boolean, task?: Named & {done: boolean}, thread?: Question[] }
export interface Marks { [session: string]: {[decision: string]: Mark} }

export interface Idea {
  id: string, repo: string, file: string, type: string, name: string, line: string, at: number | null, url: string | null, draft: boolean
  state: 'left' | 'way' | 'build' | 'approve' | 'spec' | 'built', tasks: {id: string, type: string, merged: boolean}[]
  step: string | null, from: Named | null, until?: number, off?: number
}
export interface Ideas { ideas: Idea[], reading: boolean, approved: string, repos: {name: string, folders: string[], at: number | null, url: string | null, failed: boolean}[] }

// `task` is of one that autopilot started, `adopted` the task that the owner made of their own, and `in_task` whether it is in the folder of a task.
export interface OpenSession { id: string | null, state: string, since: number | null, repo: string, name: string, folder: string, task: string | null, adopted: string | null, in_task: boolean }
export interface Sessions { at: number | null, sessions: OpenSession[], others: number, unread: number, failed: string | null, watching: boolean
  adopts: boolean, closed: string[] }  // whether the running `watch` knows of adopted sessions, and which of those aren't open

// One of the owner's own sessions that they adopted as a task. `state` is null for a PR that nobody has looked at yet.
export interface OwnPr { pr: string, number: number, state: string | null, branch: string | null }
export interface Ability { what: string, name: string, can: 'yes' | 'no' | 'lost', why: string }
export interface Adopted extends Named { repo: string, session: string, branch: string | null, cost: number | null, agents: number | null, prs: OwnPr[], can: Ability[] }
/** One that was over on a day. `lost` is why its cost and its PRs aren't known. */
export interface Ended { task: string, name: string, repo: string, how: string, at: number, cost: number | null, agents: number | null, prs: string[], lost: string }

// How close each session is to the brake, the stopped ones first and then those that used the most. Dollars aren't rounded: the page rounds them down.
export interface Braking {
  session: string, name: string, task: string | null  // `task` is null for one of the owner's own
  used: number | null, agents: number | null, helped: number | null  // of its last 10 minutes, or as it was stopped. null if that wasn't kept
  stopped: number | null, lately: boolean  // when it was stopped, if it still is. `lately` is whether the panels list it: the rest is only for the graph
  points?: [number, number | null][], stops?: [number, number][]  // only for the Brake screen: [when, dollars], null while it was stopped
}
export interface Brake { at: number, limit: number, close: number, watching: boolean, hook: boolean, sessions: Braking[] }

// The brake in the last 30 days: the most that each session used in any 10 minutes. The stopped ones first, the latest of them first.
export interface Past {
  session: string, name: string, task: string | null  // `task` is null for one of the owner's own
  at: number, used: number | null, agents: number | null  // `used` is null if a stopped one's file was gone before it was read
  stopped: boolean, then: string  // what came of the stop
}
export interface Stats { reading: boolean, failed: boolean, days: number, at: number, limit: number, under: number | null, sessions: Past[] }

// What a worker does now.
interface Doing { line: string, code: string, more: number, from: number, unsure: boolean }
type How = 'cut' | 'held' | 'running' | 'passed' | 'failed'
export interface Now extends Doing {
  state: 'now', agents: (Doing & {id: string, role: string, on: string, newest?: number})[], commands: {id: string, line: string, code: string, from: number}[]
  steps: {n: number, at: number, line: string, code: string, how: How, took: number | null}[]
  newest: number, ended: number | null, by_agent: boolean, again: boolean
}
export interface Told { words: string, at: number, read: number | null }  // a note from the owner. `read` is null while it waits
// What is known of its run whatever it does: how long it `worked`, what is `left` of the longest it may, and what its session cost so far. `can_tell`
// is whether it reads notes. Not from the server before an update, nor when the session can't be read.
interface OfRun { worked: number, left: number, cost: string, notes: Told[], stopping: boolean, can_tell: boolean }
export type Live = (Now | {state: 'starting' | 'unread'}) & Partial<OfRun>

// Everything it wrote and ran.
export interface Agent { id: string, role: string, on: string, steps: number, how: 'ended' | 'working' | 'cut', took: number }
export interface Entry {
  n: number, kind: string, at: number, text?: string, took?: number | null, line?: string, how?: How, agent?: Agent | null, report?: boolean
}
export interface Break { how: string, why: string, at: number | null, on: number | null, waits: boolean, sent: 'conflict' | number | null, before: number }
export interface Whole {
  state: 'there', anew: boolean, at: number, live: boolean, steps: number, agents: Agent[], all: number, items: Entry[], changed: Entry[], breaks: Break[]
}
export type WholeSession = Whole | {state: 'starting' | 'unread' | 'gone'}
export interface StepHeld { parts: {name: string, text: string, lines: number, more: boolean, cut: boolean}[], not_run: boolean }

// What a session used. All times are milliseconds. What isn't known is null, such as what an older program didn't save.
export type TimeKind = 'tests' | 'editing' | 'reading' | 'other' | 'agents' | 'waiting' | 'thinking'
export type Part = [from: number, to: number, kind: TimeKind]
export type Sample = [t: number, cpu: number, mb: number]  // 100 is one core
export interface Measured { cpu: number, mb: number, top: {name: string, count: number, cpu: number, mb: number} }  // `top` is the program that used the most CPU
/** What the live panel shows of it: `samples` are of the last 30 minutes. */
export interface UsedBrief { state: 'there' | 'gone' | 'starting' | 'unread', time: {kind: TimeKind, ms: number}[], now: Measured | null, samples: Sample[] }
export interface Spender { who: string, on: string, steps: number | null, time: number | null, tokens: number | null, cost: number | null }  // the first is the worker, whose `who` is empty
export interface Command { name: string, ran: number, failed: number, ms: number, cpu: number | null, mb: number | null }
/** Beside the usual of the sessions in `runs`, the latest first. The costs are null where too few are known. */
export interface Similar { time: number, cost: number | null, usual_time: number, usual_cost: number | null, type: string, repo: string, on: string, runs: string[] }
export interface Used extends UsedBrief {
  live: boolean, worked: number, cost: number | null, tokens: number | null, cached: number | null, peak_mb: number | null, quiet: number | null  // `cached` is a share, from 0 to 1
  lanes: {who: string, on: string, parts: Part[]}[], breaks: [from: number, to: number][]  // the worker first
  who: Spender[], commands: Command[], look: {text: string, note: string}[], similar: Similar | null
  mac: {load: number | null, cores: number | null, free_mb: number | null}
}

// What GitHub says of a PR.
export interface Pr {
  can: boolean, text: string, tone: string, again?: boolean, conflict?: boolean
  failed?: boolean, number?: number, head?: string, how?: 'squash' | 'merge' | 'rebase', repo?: string, way?: {text: string, tone: string}
  checks?: 'passed' | 'running' | 'failed' | 'none', auto?: 'failed' | 'ci' | 'now', why?: string  // what one that merges by itself waits for, and why if that is the owner
  stack?: Stack
}
// And of each in the stack that a PR is in, the one that is merged first at the front.
export interface StackPr {
  task: string, name: string, pr: string, number: number, state: string, word: string, colour: string, text: string, tone: string, failed: boolean, head: string | null
}
export interface Stack {
  prs: StackPr[], can: string[], says: {text: string, tone: string} | null, how?: Pr['how'], way?: Pr['way'], pending?: boolean, stopped?: boolean, finished?: string
  again?: true  // not from the server: the page says so when it has to be looked at anew
}
// What became of a merge of several.
export interface Merged { merged: string[], rest: string[], left: string, text: string, pending?: boolean }
export interface WouldBe { led?: string, own_lead?: boolean, warnings?: string[], refused?: string }

// A task on the page, wherever it is: it has what any of the above may have. So a field that none of them has is a mistake.
type Keys<T> = T extends unknown ? keyof T : never
type Of<T, K extends PropertyKey> = T extends unknown ? K extends keyof T ? T[K] : never : never
type Every = Item | Paused | Run | Need | Done | Sent | Ran
export type Task = {[K in Exclude<Keys<Every>, 'group' | 'changes' | 'id' | 'name' | 'repo'>]?: Of<Every, K>} & {
  id: string, name: string, repo: string
  ask?: string  // the question of one that needs the owner
  group?: true | Member[]  // its tasks, or only `true` once it is done
  changes?: string[] | number  // what was changed, or how many changes it makes
}
