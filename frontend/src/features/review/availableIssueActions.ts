import type { ReviewIssueResponse } from '../../api/apiClient.ts'

/** Which buttons the current issue offers on the review screen. */
export type AvailableIssueActions = {
  canAccept: boolean
  canKeep: boolean
  /** The page to read again, or `null` when the issue offers no page retry. */
  pageNumberToRetry: number | null
}

/**
 * Element, measure, part and score issues offer Keep, and Accept only with a suggested fix.
 * Page issues offer only Retry page: the backend refuses a decision on them.
 */
export function availableIssueActions(issue: ReviewIssueResponse): AvailableIssueActions {
  if (issue.level === 'page') {
    const offersRetry = issue.suggested_action === 'retry_page'
    return {
      canAccept: false,
      canKeep: false,
      pageNumberToRetry: offersRetry ? issue.page_number : null,
    }
  }
  return {
    canAccept: issue.suggested_action === 'fix',
    canKeep: true,
    pageNumberToRetry: null,
  }
}
