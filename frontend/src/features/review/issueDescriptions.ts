import type { ReviewIssueResponse } from '../../api/apiClient.ts'

const FILLED_WORDS_CHECK_NAME = 'part_sheet_words_filled'

/**
 * Where the issue is, in words: "Alto · Page 2, measure 5". The part and voice are left out
 * where there is nothing to tell apart. Measures are counted from 1 for people.
 */
export function describeIssueLocation(issue: ReviewIssueResponse): string {
  const location = describePageAndMeasure(issue)
  if (issue.part_label === null) {
    return location
  }
  return `${issue.part_label} · ${location}`
}

function describePageAndMeasure(issue: ReviewIssueResponse): string {
  const { page_number: pageNumber, measure_index: measureIndex } = issue
  const measureNumber = measureIndex === null ? null : measureIndex + 1
  if (pageNumber !== null && measureNumber !== null) {
    return `Page ${pageNumber}, measure ${measureNumber}`
  }
  if (pageNumber !== null) {
    return `Page ${pageNumber}`
  }
  if (measureNumber !== null) {
    return `Measure ${measureNumber}`
  }
  return 'Whole score'
}

/** What the user can do about the issue, in words. */
export function describeSuggestedAction(issue: ReviewIssueResponse): string {
  if (issue.check_name === FILLED_WORDS_CHECK_NAME) {
    return 'Already handled: the export has the words of the part sheet.'
  }
  if (issue.is_handled_automatically && !issue.is_pre_corrected) {
    return 'Already handled: the export stays as read.'
  }
  if (issue.is_pre_corrected) {
    return 'Keep the correction, or choose another reading.'
  }
  switch (issue.suggested_action) {
    case 'fix':
      if (issue.fix_description === null) {
        return 'A suggested fix is available.'
      }
      return `Suggested fix: ${issue.fix_description}`
    case 'retry_page':
      return 'Suggested: read this page again.'
    case null:
      return 'No suggested fix.'
  }
}
