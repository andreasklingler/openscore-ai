import { type BarAction, changeBars } from '../../api/barChanges.ts'
import type { NotePlace, NoteReading } from '../../api/review.ts'
import { barActionOfKey } from './barKeys.ts'
import type { NoteSteps } from './noteSteps.ts'

/** Add or remove a bar at the open note, by button or by key. */
export function useBarChanges({
  jobId,
  noteSteps,
  readingOf,
  onRemoved,
  setErrorMessage,
}: {
  jobId: string
  noteSteps: NoteSteps
  /** What a change says the user saw on the note. */
  readingOf: (place: NotePlace) => NoteReading
  /** The open note is about to go. */
  onRemoved: () => void
  setErrorMessage: (message: string | null) => void
}) {
  function changeBar({ place, action }: { place: NotePlace; action: BarAction }): void {
    setErrorMessage(null)
    const target = { jobId, elementId: place.element_id, expected: readingOf(place) }
    noteSteps.sendInOrder((scoreVersion) => changeBars({ ...target, scoreVersion, action }))
    if (action === 'remove') {
      onRemoved()
    }
  }

  /** Whether the key was one that adds or removes a bar. */
  function pressBarKey({ place, key }: { place: NotePlace; key: string }): boolean {
    const action = barActionOfKey(key)
    if (action === undefined) {
      return false
    }
    changeBar({ place, action })
    return true
  }

  return { changeBar, pressBarKey }
}
