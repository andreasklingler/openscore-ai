import { splitByHandling } from './handledIssues.ts'
import type { ReviewStateResponse } from '../../api/apiClient.ts'

/** How many issues of a review are decided, out of all issues it has had so far. */
export type DecidedIssueCounts = {
  decidedCount: number
  totalCount: number
}

/**
 * The decided issues and the total: decided plus open, page issues included. A page retry can
 * add issues, so the total, and with it the share decided, can go down again.
 */
export function decidedIssueCounts(reviewState: ReviewStateResponse): DecidedIssueCounts {
  const decidedCount = reviewState.decided_count
  const totalCount = decidedCount + splitByHandling(reviewState.open_issues).cases.length
  return { decidedCount, totalCount }
}

/** The progress of the review in words: "3 of 7 issues decided". */
export function describeDecidedIssues({ decidedCount, totalCount }: DecidedIssueCounts): string {
  const issueWord = totalCount === 1 ? 'issue' : 'issues'
  return `${decidedCount} of ${totalCount} ${issueWord} decided`
}
