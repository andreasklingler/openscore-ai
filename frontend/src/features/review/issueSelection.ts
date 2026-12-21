import type { ReviewIssueResponse } from '../../api/apiClient.ts'

export type IssueSelectionInput = {
  openIssues: readonly ReviewIssueResponse[]
  selectedIssueId: string | null
}

/**
 * The issue the screen shows: the one the user selected while it is still open, otherwise the
 * first open issue in review order, or `null` when no issue is open.
 */
export function selectedIssueOf({
  openIssues,
  selectedIssueId,
}: IssueSelectionInput): ReviewIssueResponse | null {
  const issueSelectedByUser = openIssues.find((issue) => issue.issue_id === selectedIssueId)
  return issueSelectedByUser ?? openIssues[0] ?? null
}
