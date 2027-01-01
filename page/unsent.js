// What was typed or changed and not sent yet. The page keeps it until then.
import {typedWords} from './decisions.js'
import {typed} from './form.js'
import {typedAnswers} from './merge.js'
import {typedForNext} from './onward.js'
import {typedMarks} from './quick.js'
import {changes} from './settings.js'

const unsent = () => typed() || typedWords() || typedAnswers() || typedForNext() || typedMarks() || changes().length > 0

addEventListener('beforeunload', e => { if (unsent()) e.preventDefault() })
