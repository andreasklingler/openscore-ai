import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import { describeIssueLocation, describeSuggestedAction } from './issueDescriptions.ts'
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

/** The selected issue with its message and suggestion. */
function CurrentIssue({ issue }: { issue: ReviewIssueResponse }) {
  return (
    <section className={styles.currentIssue} aria-labelledby="current-issue-heading">
      <h3 id="current-issue-heading">{describeIssueLocation(issue)}</h3>
      <p className={styles.message}>{issue.message}</p>
      <p className={styles.suggestion}>{describeSuggestedAction(issue)}</p>
    </section>
  )
}

/** The current issue and the list of all open issues; selecting one shows it in both views. */
export function IssuePanel({ openIssues, selectedIssue, onSelectIssue }: IssuePanelProps) {
  if (selectedIssue === null) {
    return <p>No open issues. The score is ready to export.</p>
  }
  return (
    <div className={styles.panel}>
      <CurrentIssue issue={selectedIssue} />
      <section aria-labelledby="issue-list-heading">
        <h3 id="issue-list-heading">{describeOpenIssueCount(openIssues.length)}</h3>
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
