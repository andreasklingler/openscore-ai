import type { ReviewIssueResponse } from '../../api/apiClient.ts'

/** What Verovio draws a note, a rest and a whole-bar rest as. */
const DRAWN_NOTE_SELECTOR = 'g.note, g.rest, g.mRest'

export type PointedNote = {
  elementId: string
  measureId: string | null
  /** Where the note and its bar are in the window, to place the box beside them. */
  noteRect: DOMRect
  barRect: DOMRect
}

/** The drawn note or rest under the pointer, or null if the pointer is elsewhere. */
export function pointedNoteOf(target: EventTarget): PointedNote | null {
  const drawnNote = target instanceof Element ? target.closest(DRAWN_NOTE_SELECTOR) : null
  const elementId = drawnNote?.getAttribute('data-id') ?? null
  if (drawnNote === null || elementId === null) {
    return null
  }
  const drawnBar = drawnNote.closest('g.measure')
  return {
    elementId,
    measureId: drawnBar?.getAttribute('data-id') ?? null,
    noteRect: drawnNote.getBoundingClientRect(),
    barRect: (drawnBar ?? drawnNote).getBoundingClientRect(),
  }
}

/** Why a note is coloured: the issues about the note itself or about its bar. */
export function reasonsFor({
  note,
  openIssues,
}: {
  note: PointedNote
  openIssues: readonly ReviewIssueResponse[]
}): string[] {
  return openIssues
    .filter((issue) => {
      const isAboutNote =
        issue.target_id === note.elementId || issue.highlight_element_ids.includes(note.elementId)
      const isAboutItsBar = issue.level === 'measure' && issue.target_id === note.measureId
      return isAboutNote || isAboutItsBar
    })
    .map((issue) => issue.message)
}
