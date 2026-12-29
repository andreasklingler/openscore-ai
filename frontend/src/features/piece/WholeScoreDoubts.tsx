import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import { splitByHandling } from '../review/handledIssues.ts'
import { describeIssueLocation } from '../review/issueDescriptions.ts'
import styles from './ReviewWorkspace.module.css'

/** Doubts about a whole page, part or score have no note or bar to colour. */
const LEVELS_WITHOUT_COLOUR: ReadonlySet<ReviewIssueResponse['level']> = new Set([
  'page',
  'part',
  'score',
])

type WholeScoreDoubtsProps = {
  openIssues: readonly ReviewIssueResponse[]
  onSelectIssue: (issueId: string) => void
}

/** A line above the score for each doubt that the score itself cannot show. */
export function WholeScoreDoubts({ openIssues, onSelectIssue }: WholeScoreDoubtsProps) {
  const uncolouredDoubts = splitByHandling(openIssues).cases.filter((issue) =>
    LEVELS_WITHOUT_COLOUR.has(issue.level),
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
