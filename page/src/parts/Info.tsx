// What explains something, behind an ⓘ. It shows on hover and with the keyboard, and on a phone once it is touched.
import {useId, type ReactNode} from 'react'

export function Info({children}: {children: ReactNode}) {
  const id = useId()
  return <button type="button" className="info" aria-label="About this" aria-describedby={id}>i<span id={id} role="tooltip">{children}</span></button>
}
