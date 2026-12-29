import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import { splitByHandling } from '../review/handledIssues.ts'
import { describeIssueLocation } from '../review/issueDescriptions.ts'
import { isShownInDrawnScore } from '../review/issueHighlights.ts'
import styles from './ReviewWorkspace.module.css'

type WholeScoreDoubtsProps = {
  openIssues: readonly ReviewIssueResponse[]
  onSelectIssue: (issueId: string) => void
}

/** A line above the score for each doubt that the score itself cannot show. */
export function WholeScoreDoubts({ openIssues, onSelectIssue }: WholeScoreDoubtsProps) {
  // Doubts about a whole page, part or score have no note or bar to colour.
  const uncolouredDoubts = splitByHandling(openIssues).cases.filter(
    (issue) => !isShownInDrawnScore(issue.level),
  )
  return uncolouredDoubts.map((issue) => (
    <button
      key={issue.issue_id}
      type="button"
      className={styles.wholeDoubt}
      onClick={() => onSelectIssue(issue.issue_id)}
    >
      {describeIssueLocation(issue)}: {issue.message}
    </button>
  ))
}
