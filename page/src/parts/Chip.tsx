// How a task is, in the state's colour, and what type it is.
import type {ReactNode} from 'react'
import type {Member} from '../api/server'
import {TONE} from '../lib/text'
import {Icon} from './Icon'
import {TYPES, known} from './types'

export const Chip = ({tone, children}: {tone?: string, children: string}) => <span className={`chip ${tone ?? TONE[children]}`}>{children}</span>
export const Label = ({children}: {children: string}) => <span className={`kind ${TONE[children]}`}>{children}</span>

// Build, spec and review have a colour of their own. A task without a type, or with one this page doesn't know, shows nothing.
export function TypeTag({type}: {type: string | undefined}) {
  const it = known(type)
  return it && <span className={`tag ${it}`}><Icon what={it} />{TYPES[it].name}</span>
}
export const AutoTag = ({on}: {on: boolean | undefined}) => on ? <span className="tag auto">Auto-merge</span> : null
/** What stands right of a name: the type, or of how many tasks a group is, and whether it merges by itself. */
export const KindTag = ({t}: {t: {type?: string, group?: true | Member[], auto_merge?: boolean}}) => <>
  {Array.isArray(t.group) ? <span className="tag"><Icon what="group" />Group of {t.group.length}</span> : <TypeTag type={t.type} />}<AutoTag on={t.auto_merge} /></>
export function TypeMark({type}: {type: string | undefined}): ReactNode {
  const it = known(type)
  return it && <span className={`type-mark ${it}`} title={TYPES[it].name}><Icon what={it} /><span className="sr">{TYPES[it].name}</span></span>
}
