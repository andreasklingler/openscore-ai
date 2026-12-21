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

export type IssueStep = 'next' | 'previous'

export type NeighbourIssueInput = {
  openIssues: readonly ReviewIssueResponse[]
  currentIssueId: string
  step: IssueStep
}

/**
 * The id of the open issue after or before the current one in review order, or `null` at the
 * end of the list (the selection does not wrap around).
 */
export function neighbourIssueId({
  openIssues,
  currentIssueId,
  step,
}: NeighbourIssueInput): string | null {
  const currentIndex = openIssues.findIndex((issue) => issue.issue_id === currentIssueId)
  if (currentIndex === -1) {
    return null
  }
  const neighbourIndex = step === 'next' ? currentIndex + 1 : currentIndex - 1
  return openIssues[neighbourIndex]?.issue_id ?? null
}

export type IssueAfterDecisionInput = {
  openIssuesBefore: readonly ReviewIssueResponse[]
  decidedIssueId: string
  openIssuesAfter: readonly ReviewIssueResponse[]
}

/**
 * The issue to select after a decision: the first issue that followed the decided one and is
 * still open, otherwise `null`, which selects the first open issue.
 */
export function issueIdAfterDecision({
  openIssuesBefore,
  decidedIssueId,
  openIssuesAfter,
}: IssueAfterDecisionInput): string | null {
  const openIssueIdsAfter = new Set(openIssuesAfter.map((issue) => issue.issue_id))
  const decidedIndex = openIssuesBefore.findIndex((issue) => issue.issue_id === decidedIssueId)
  const issuesThatFollowed = openIssuesBefore.slice(decidedIndex + 1)
  const nextStillOpenIssue = issuesThatFollowed.find((issue) =>
    openIssueIdsAfter.has(issue.issue_id),
  )
  return nextStillOpenIssue?.issue_id ?? null
}
