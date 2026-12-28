import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import { scoreHighlightIdsOfIssue } from './issueHighlights.ts'

/** What Verovio draws a note, a rest and a whole-bar rest as. */
const DRAWN_NOTE_SELECTOR = 'g.note, g.rest, g.mRest'

export type PointedNote = {
  elementId: string
  /** The drawn bar; it spans all parts and carries the first part's measure id. */
  measureId: string
  /** Where the note and its bar are in the window, to place the box beside them. */
  noteRect: DOMRect
  barRect: DOMRect
}

/** The drawn note or rest under the pointer, or null if the pointer is elsewhere. */
export function pointedNoteOf(target: EventTarget | null): PointedNote | null {
  const drawnNote = target instanceof Element ? target.closest(DRAWN_NOTE_SELECTOR) : null
  const drawnBar = drawnNote?.closest('g.measure')
  const elementId = drawnNote?.getAttribute('data-id')
  const measureId = drawnBar?.getAttribute('data-id')
  if (!drawnNote || !drawnBar || !elementId || !measureId) {
    return null
  }
  return {
    elementId,
    measureId,
    noteRect: drawnNote.getBoundingClientRect(),
    barRect: drawnBar.getBoundingClientRect(),
  }
}

/** An issue explains a note's colour if it names the note, or is about the note's whole bar. */
function isReasonFor({ issue, note }: { issue: ReviewIssueResponse; note: PointedNote }): boolean {
  const namedIds = scoreHighlightIdsOfIssue(issue)
  const namesTheNote = namedIds.includes(note.elementId)
  const namesItsBar = issue.level === 'measure' && namedIds.includes(note.measureId)
  return namesTheNote || namesItsBar
}

/** Why a note is coloured. */
export function reasonsFor({
  note,
  openIssues,
}: {
  note: PointedNote
  openIssues: readonly ReviewIssueResponse[]
}): string[] {
  return openIssues.filter((issue) => isReasonFor({ issue, note })).map((issue) => issue.message)
}
