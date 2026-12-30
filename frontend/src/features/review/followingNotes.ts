import type { NotePlace } from '../../api/review.ts'
import { voiceOf } from './currentNote.ts'

/** A chord is one moment of its voice: its notes share bar and time. */
function momentOf(place: NotePlace): string {
  return `${place.staff_bar_id}@${place.onset}`
}

/** The first note or rest of each moment from the note's on, in its voice. */
export function momentsFrom({
  place,
  places,
}: {
  place: NotePlace
  places: readonly NotePlace[]
}): NotePlace[] {
  const voice = voiceOf(place.element_id)
  const ofVoice = places.filter((other) => voiceOf(other.element_id) === voice)
  const start = ofVoice.findIndex((other) => momentOf(other) === momentOf(place))
  const fromStart = start === -1 ? [] : ofVoice.slice(start)
  return fromStart.filter((other, index) => {
    const before = fromStart[index - 1]
    return before === undefined || momentOf(before) !== momentOf(other)
  })
}
