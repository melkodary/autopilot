// What was typed or changed and not sent yet. The page keeps it until then.
import {typedWords} from './decisions.js'
import {typed} from './form.js'
import {changes} from './settings.js'

export const unsent = () => typed() || typedWords() || changes().length > 0

addEventListener('beforeunload', e => { if (unsent()) e.preventDefault() })
