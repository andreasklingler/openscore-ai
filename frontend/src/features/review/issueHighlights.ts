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

/** How an issue of each level is highlighted on the page images and in the drawn score. */
type LevelHighlighting = {
  onPageImage: 'box' | 'whole_page' | 'nothing'
  inDrawnScore: boolean
}

// A record keyed by the generated union type: a new level fails `tsc` until it is decided here.
const HIGHLIGHTING_OF_LEVEL: Record<IssueLevel, LevelHighlighting> = {
  element: { onPageImage: 'box', inDrawnScore: true },
  measure: { onPageImage: 'box', inDrawnScore: true },
  page: { onPageImage: 'whole_page', inDrawnScore: false },
  // The API sends no box for a part target (docs/spec/modules/review.md).
  part: { onPageImage: 'nothing', inDrawnScore: false },
  score: { onPageImage: 'nothing', inDrawnScore: false },
}

/** Whether an issue of this level can be coloured in the drawn score. */
export function isShownInDrawnScore(level: IssueLevel): boolean {
  return HIGHLIGHTING_OF_LEVEL[level].inDrawnScore
}

/**
 * What to highlight on the page images for `issue`: the whole page for a page issue, the box
 * of the target for element and measure issues, nothing for score and part issues.
 */
export function pageHighlightOfIssue(issue: ReviewIssueResponse): PageHighlight | null {
  const highlightKind = HIGHLIGHTING_OF_LEVEL[issue.level].onPageImage
  if (issue.page_number === null || highlightKind === 'nothing') {
    return null
  }
  if (highlightKind === 'whole_page') {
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
  if (!HIGHLIGHTING_OF_LEVEL[issue.level].inDrawnScore) {
    return null
  }
  return issue.target_id
}

/**
 * Everything to highlight in the rendered score for `issue`: the backend's ids where the target
 * itself is not enough, otherwise the target.
 */
export function scoreHighlightIdsOfIssue(issue: ReviewIssueResponse): string[] {
  const listedIds = issue.highlight_element_ids
  if (listedIds.length > 0) {
    return listedIds
  }
  const targetId = scoreHighlightIdOfIssue(issue)
  return targetId === null ? [] : [targetId]
}
