// What explains something, behind an ⓘ. It shows on hover and with the keyboard, and on a phone once it is touched.
// The owner can have every one shown as its text instead.
import {useId, type ReactNode} from 'react'
import {useFeature} from '../lib/features'

export function Info({children}: {children: ReactNode}) {
  const id = useId()
  if (useFeature('explained')) return <span className="explained small soft">{children}</span>
  return <button type="button" className="info" aria-label="About this" aria-describedby={id}>i<span id={id} role="tooltip">{children}</span></button>
}
