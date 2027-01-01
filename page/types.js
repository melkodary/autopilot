// The types a task can be: how each is named, shown, and asked for in the form. taskfile.py has their rules.
import {el, icon} from './dom.js'
/** @import {Task} from './server.js' */

const SOURCES = 'Optional, one per line: a path from the repo\u2019s root, or a link.'
export const TYPES = {
  research: {name: 'Research', gives: 'Find out about an idea. You get one file with what was found and where.', ask: 'What to find out', hint: 'In your own words. Say what you want to decide with it, if you know.', sources: 'Sources', from: 'Optional, one per line: where to start looking. A path from the repo\u2019s root, or a link.'},
  spec: {name: 'Spec', gives: 'Turn a clear idea into a spec. You get a spec file, with mockups if it has a screen.', ask: 'The idea', hint: 'In your own words. Can stay empty if the sources say it all.', sources: 'Sources', from: 'Optional, one per line: the research, or your list of ideas. A path from the repo\u2019s root, or a link.'},
  build: {name: 'Build', gives: 'Build a spec you approved. You get a PR with the working change.', ask: 'Which part, and any limits', hint: 'Can stay empty: then it builds the whole spec, or the next part if the spec has its parts merged apart.', sources: 'The spec', from: 'The spec: its path from the repo\u2019s root, or a link. Needed.'},
  review: {name: 'PR review', gives: 'Check an open PR, or change something in it. The fixes go to its own branch.', ask: 'What to look for or change', hint: 'Can stay empty: then it reviews the PR and fixes the real problems.', sources: 'The PR', from: 'The link of the PR. Needed.'},
  custom: {name: 'Custom', gives: 'Anything else, such as a small change with no spec. You say what you want back.', ask: 'What to do, and what you want back', hint: 'Say what the result should be. Without that, the worker decides and tells you.', sources: 'Sources', from: SOURCES}}
export const NO_TYPE = {ask: 'What to do', hint: '', sources: 'Sources', from: SOURCES}

export const typeName = type => TYPES[type]?.name
// Build, spec and review have a colour of their own in page.css. A task without a type, or with one this page doesn't know, shows nothing.
export const tag = type => TYPES[type] ? el('span', {className: `tag ${type}`}, icon(type), TYPES[type].name) : null
/** @param {{auto_merge?: boolean}} t */
export const autoTag = t => t.auto_merge ? el('span', {className: 'tag auto'}, 'Auto-merge') : null
// What stands right of a name: the type, or of how many tasks a group is, and whether it merges by itself.
/** @param {Task} t */
export const kindTag = t => [Array.isArray(t.group) ? el('span', {className: 'tag'}, icon('group'), `Group of ${t.group.length}`) : tag(t.type), autoTag(t)]
export const typeMark = type => TYPES[type] ? el('span', {className: `type-mark ${type}`, title: TYPES[type].name}, icon(type), el('span', {className: 'sr'}, TYPES[type].name)) : null
