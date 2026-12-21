import { useId } from 'react'

import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import { Kbd } from '../../components/Kbd.tsx'
import { describeIssueLocation } from './issueDescriptions.ts'
import styles from './IssuePanel.module.css'

type IssuePanelProps = {
  openIssues: readonly ReviewIssueResponse[]
  selectedIssue: ReviewIssueResponse | null
  onSelectIssue: (issueId: string) => void
}

function describeOpenIssueCount(openIssueCount: number): string {
  if (openIssueCount === 1) {
    return '1 open issue'
  }
  return `${openIssueCount} open issues`
}

/** The list of all open issues in the sidebar; selecting one shows it in both views. */
export function IssuePanel({ openIssues, selectedIssue, onSelectIssue }: IssuePanelProps) {
  const issueListHeadingId = useId()
  if (selectedIssue === null) {
    return (
      <p className={styles.empty}>No open issues left. Finish the review to export the score.</p>
    )
  }
  return (
    <section className={styles.panel} aria-labelledby={issueListHeadingId}>
      <h3 id={issueListHeadingId} className={styles.count}>
        {describeOpenIssueCount(openIssues.length)}
      </h3>
      <ol className={styles.issueList} aria-label="Open issues">
        {openIssues.map((issue) => {
          const isSelected = issue.issue_id === selectedIssue.issue_id
          return (
            <li key={issue.issue_id}>
              <button
                type="button"
                className={styles.issueButton}
                aria-current={isSelected ? 'true' : undefined}
                onClick={() => onSelectIssue(issue.issue_id)}
              >
                <span className={styles.issueLocation}>{describeIssueLocation(issue)}</span>
                <span>{issue.message}</span>
              </button>
            </li>
          )
        })}
      </ol>
      <p className={styles.keyHint}>
        <Kbd>N</Kbd> and <Kbd>P</Kbd> go to the next and previous issue.
      </p>
    </section>
  )
}
