// The ideas that wait for the owner, for every place that counts them.
import type {Idea, Ideas} from '../api/server'

/** The groups they are shown in: the state, its name and what is in it. */
export const GROUPS: [state: Idea['state'], name: string, hint: string][] = [['build', 'Ready to build', 'Approved specs with no build'], ['approve', 'To approve', 'Drafts. Building one approves it'], ['spec', 'Ready to spec', 'Research with no spec']]
const WEEK = 7 * 864e5
export const waitingIdeas = (ideas: Ideas | null) => (ideas?.ideas ?? []).filter(i => GROUPS.some(([state]) => state === i.state) && !i.until)
/** Whether it has waited for more than a week. */
export const isLate = (i: Idea) => !!i.at && Date.now() - i.at > WEEK
