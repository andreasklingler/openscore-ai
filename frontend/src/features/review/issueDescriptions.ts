import type { ReviewIssueResponse } from '../../api/apiClient.ts'

/** Where the issue is, in words: "Page 2, measure 5". Measures are counted from 1 for people. */
export function describeIssueLocation(issue: ReviewIssueResponse): string {
  const locationParts: string[] = []
  if (issue.page_number !== null) {
    locationParts.push(`Page ${issue.page_number}`)
  }
  if (issue.measure_index !== null) {
    const measureNumber = issue.measure_index + 1
    locationParts.push(`measure ${measureNumber}`)
  }
  if (locationParts.length === 0) {
    return 'Whole score'
  }
  const location = locationParts.join(', ')
  return location.charAt(0).toUpperCase() + location.slice(1)
}

/** What the user can do about the issue, in words. */
export function describeSuggestedAction(issue: ReviewIssueResponse): string {
  switch (issue.suggested_action) {
    case 'fix':
      return `Suggested fix: ${issue.fix_description ?? 'no description'}`
    case 'retry_page':
      return 'Suggested: read this page again.'
    case null:
      return 'No suggested fix.'
  }
}
