import type { ReviewIssueResponse } from '../../api/apiClient.ts'

/** The open issues apart: what the user has to decide, and what the app has handled itself. */
export type SplitIssues = {
  cases: ReviewIssueResponse[]
  handled: ReviewIssueResponse[]
}

export function splitByHandling(openIssues: readonly ReviewIssueResponse[]): SplitIssues {
  return {
    cases: openIssues.filter((issue) => issue.is_handled_automatically !== true),
    handled: openIssues.filter((issue) => issue.is_handled_automatically === true),
  }
}

/** The cases first, then what was handled, so the screen starts at the first case. */
export function casesFirst(openIssues: readonly ReviewIssueResponse[]): ReviewIssueResponse[] {
  const { cases, handled } = splitByHandling(openIssues)
  return [...cases, ...handled]
}
