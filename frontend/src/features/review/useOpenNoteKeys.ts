import type { RefObject } from 'react'

import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import type { NotePlace } from '../../api/review.ts'
import { isStepKey, neighbourNoteOf } from './neighbourNote.ts'
import { isNoteKey } from './noteEditing.ts'
import type { NoteCorrections } from './noteQueueTypes.ts'
import { issuesOf, type PointedNote } from './pointedNote.ts'
import { SYLLABLE_FIELD_ATTRIBUTE } from './SyllableField.tsx'
import { useNoteKeys } from './useNoteKeys.ts'
import { WORDS_FIELD_ATTRIBUTE } from './WordsField.tsx'

const SYLLABLE_KEYS: ReadonlySet<string> = new Set(['l', 'Ctrl+l'])

/** MuseScore's key for tempo words; its Ctrl+T for staff text opens a browser tab. */
const WORDS_KEY = 'Alt+Shift+T'

/** Whether there is such a field: a rest has none for a syllable. */
function focusField({ area, attribute }: { area: HTMLElement | null; attribute: string }): boolean {
  const field = area?.querySelector<HTMLInputElement>(`input[${attribute}]`)
  field?.focus({ preventScroll: true })
  field?.select()
  return Boolean(field)
}

type OpenNoteKeysInput = {
  /** The note of the pinned box; keys go to no other. */
  pinned: PointedNote | null
  places: readonly NotePlace[] | undefined
  openIssues: readonly ReviewIssueResponse[]
  corrections: NoteCorrections
  /** Around the drawn score and the note box. */
  areaRef: RefObject<HTMLDivElement | null>
  /** The box moves to this note. */
  onStep: (note: PointedNote) => void
}

/** What a key does while a note box is pinned. */
export function useOpenNoteKeys({
  pinned,
  places,
  openIssues,
  corrections,
  areaRef,
  onStep,
}: OpenNoteKeysInput): void {
  function stepFrom({ elementId, key }: { elementId: string; key: string }): void {
    const area = areaRef.current
    if (area === null || places === undefined) {
      return
    }
    const note = neighbourNoteOf({ area, places, elementId, key })
    if (note !== null) {
      onStep(note)
    }
  }

  function confirmNote({ note, place }: { note: PointedNote; place: NotePlace }): void {
    const issueIds = issuesOf({ note, openIssues }).map((issue) => issue.issue_id)
    corrections.confirm({ place, issueIds })
  }

  useNoteKeys((key) => {
    if (pinned === null) {
      return false
    }
    if (SYLLABLE_KEYS.has(key)) {
      // A rest has no field; Ctrl+L still must not reach the browser's address bar.
      const area = areaRef.current
      return focusField({ area, attribute: SYLLABLE_FIELD_ATTRIBUTE }) || key === 'Ctrl+l'
    }
    if (key === WORDS_KEY) {
      return focusField({ area: areaRef.current, attribute: WORDS_FIELD_ATTRIBUTE })
    }
    if (isStepKey(key)) {
      stepFrom({ elementId: pinned.elementId, key })
      return true
    }
    const place = places?.find((other) => other.element_id === pinned.elementId)
    if (places === undefined || place === undefined) {
      // An open note's keys are never review shortcuts, even before its place is loaded.
      return isNoteKey(key)
    }
    if (key === 'Enter') {
      confirmNote({ note: pinned, place })
      return true
    }
    return corrections.pressKey({ place, places, key })
  })
}
