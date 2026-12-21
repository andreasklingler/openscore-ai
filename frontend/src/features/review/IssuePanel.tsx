import { type ReactNode, useId } from 'react'

import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import { CurrentIssue } from './CurrentIssue.tsx'
import { describeIssueLocation } from './issueDescriptions.ts'
import styles from './IssuePanel.module.css'

type IssuePanelProps = {
  openIssues: readonly ReviewIssueResponse[]
  selectedIssue: ReviewIssueResponse | null
  onSelectIssue: (issueId: string) => void
  /** The buttons that decide the selected issue. */
  issueActions: ReactNode
}

function describeOpenIssueCount(openIssueCount: number): string {
  if (openIssueCount === 1) {
    return '1 open issue'
  }
  return `${openIssueCount} open issues`
}

/** The current issue and the list of all open issues; selecting one shows it in both views. */
export function IssuePanel({
  openIssues,
  selectedIssue,
  onSelectIssue,
  issueActions,
}: IssuePanelProps) {
  const issueListHeadingId = useId()
  if (selectedIssue === null) {
    return <p>No open issues left. Finish the review to export the score.</p>
  }
  return (
    <div className={styles.panel}>
      <CurrentIssue issue={selectedIssue}>{issueActions}</CurrentIssue>
      <section aria-labelledby={issueListHeadingId}>
        <h3 id={issueListHeadingId}>{describeOpenIssueCount(openIssues.length)}</h3>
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
      </section>
    </div>
  )
}
