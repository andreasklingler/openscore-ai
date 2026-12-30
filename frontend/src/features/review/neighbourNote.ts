import type { NotePlace } from '../../api/review.ts'
import { voiceOf } from './currentNote.ts'
import { type PointedNote, pointedNoteOf } from './pointedNote.ts'

const STEPS_BY_KEY: Readonly<Record<string, number>> = { ArrowLeft: -1, ArrowRight: 1 }

export function isStepKey(key: string): boolean {
  return key in STEPS_BY_KEY
}

/** The drawn note before or after `elementId` in its voice, scrolled into view; null at the ends. */
export function neighbourNoteOf({
  area,
  places,
  elementId,
  key,
}: {
  area: HTMLElement
  places: readonly NotePlace[]
  elementId: string
  key: string
}): PointedNote | null {
  const ofVoice = places.filter((place) => voiceOf(place.element_id) === voiceOf(elementId))
  const position = ofVoice.findIndex((place) => place.element_id === elementId)
  const neighbour = ofVoice[position + (STEPS_BY_KEY[key] ?? 0)]
  if (position === -1 || neighbour === undefined) {
    return null
  }
  const drawn = area.querySelector(`[data-id="${neighbour.element_id}"]`)
  drawn?.scrollIntoView({ behavior: 'instant', block: 'nearest', inline: 'nearest' })
  return pointedNoteOf(drawn)
}
