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
  if (!drawnNote || !drawnBar) {
    return null
  }
  const elementId = drawnNote.getAttribute('data-id')
  const measureId = drawnBar.getAttribute('data-id')
  if (elementId === null || measureId === null) {
    return null
  }
  return {
    elementId,
    measureId,
    noteRect: drawnNote.getBoundingClientRect(),
    barRect: drawnBar.getBoundingClientRect(),
  }
}

/** Whether the note is no longer drawn where it was when its box was placed. */
export function hasMoved({ area, note }: { area: HTMLElement; note: PointedNote }): boolean {
  const drawn = area.querySelector(`[data-id="${note.elementId}"]`)
  const now = drawn?.getBoundingClientRect()
  return now === undefined || now.x !== note.noteRect.x || now.y !== note.noteRect.y
}

/** An issue explains a note's colour if it names the note, or is about the note's whole bar. */
function isReasonFor({ issue, note }: { issue: ReviewIssueResponse; note: PointedNote }): boolean {
  const namedIds = scoreHighlightIdsOfIssue(issue)
  const namesTheNote = namedIds.includes(note.elementId)
  return namesTheNote || isAboutItsWholeBar({ issue, namedIds, note })
}

/**
 * An empty bar has no notes to explain: its issue names the first part's bar, which also is
 * the drawn bar of every other part.
 */
function isAboutItsWholeBar({
  issue,
  namedIds,
  note,
}: {
  issue: ReviewIssueResponse
  namedIds: readonly string[]
  note: PointedNote
}): boolean {
  const isAboutNotes = issue.level === 'measure' && issue.empty_bar_staff_indexes.length === 0
  return isAboutNotes && namedIds.includes(note.measureId)
}

/** The open issues that colour a note. */
export function issuesOf({
  note,
  openIssues,
}: {
  note: PointedNote
  openIssues: readonly ReviewIssueResponse[]
}): ReviewIssueResponse[] {
  return openIssues.filter((issue) => isReasonFor({ issue, note }))
}

/** Why a note is coloured. */
export function reasonsFor(input: {
  note: PointedNote
  openIssues: readonly ReviewIssueResponse[]
}): string[] {
  return issuesOf(input).map((issue) => issue.message)
}
