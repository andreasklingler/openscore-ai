import type { BoxResponse, IssueLevel, ReviewIssueResponse } from '../../api/apiClient.ts'

/** A rectangle on one page image, from the issue's box (coordinates relative to the page). */
export type BoxHighlight = {
  kind: 'box'
  pageNumber: number
  box: BoxResponse
}

/** An outline around a whole page image, for page issues. */
export type WholePageHighlight = {
  kind: 'whole_page'
  pageNumber: number
}

export type PageHighlight = BoxHighlight | WholePageHighlight

// Records keyed by the generated union type: a new level fails `tsc` until it is decided here.
const LEVELS_DRAWN_IN_THE_SCORE: Record<IssueLevel, boolean> = {
  element: true,
  measure: true,
  page: false,
  part: false,
  score: false,
}

/**
 * What to highlight on the page images for `issue`: the whole page for a page issue, the box
 * of the target for element and measure issues, nothing for score and part issues.
 */
export function pageHighlightOfIssue(issue: ReviewIssueResponse): PageHighlight | null {
  if (issue.page_number === null) {
    return null
  }
  if (issue.level === 'page') {
    return { kind: 'whole_page', pageNumber: issue.page_number }
  }
  if (issue.box === null) {
    return null
  }
  return { kind: 'box', pageNumber: issue.page_number, box: issue.box }
}

/**
 * The element id to highlight in the rendered score: the note or rest of an element issue, the
 * measure of a measure issue, and nothing for page, part and score issues.
 */
export function scoreHighlightIdOfIssue(issue: ReviewIssueResponse): string | null {
  if (!LEVELS_DRAWN_IN_THE_SCORE[issue.level]) {
    return null
  }
  return issue.target_id
}
