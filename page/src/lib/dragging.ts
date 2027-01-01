// Whether a row is being dragged now. No new queue is shown until it is dropped.
let drag: Promise<void> | null = null

/** Returns what ends it. */
export function began() {
  let end = () => {}
  const now = drag = new Promise(done => { end = done })
  return () => { if (drag === now) drag = null; end() }
}
/** Done once nothing is dragged, or nothing if that is so now. */
export const dropped = () => drag
