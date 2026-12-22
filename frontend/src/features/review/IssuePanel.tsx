import { useId } from 'react'

import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import { Kbd } from '../../components/Kbd.tsx'
import { describeIssueLocation } from './issueDescriptions.ts'
import styles from './IssuePanel.module.css'

type IssuePanelProps = {
  /** The issues the list shows, which the part filter may have narrowed. */
  openIssues: readonly ReviewIssueResponse[]
  openIssueCount: number
  partNames: readonly string[]
  chosenPartName: string | null
  onChoosePart: (partName: string | null) => void
  selectedIssue: ReviewIssueResponse | null
  onSelectIssue: (issueId: string) => void
}

const ALL_PARTS_VALUE = ''

type IssueCounts = {
  shownCount: number
  openIssueCount: number
}

function describeOpenIssueCount({ shownCount, openIssueCount }: IssueCounts): string {
  const noun = openIssueCount === 1 ? 'open issue' : 'open issues'
  if (shownCount === openIssueCount) {
    return `${openIssueCount} ${noun}`
  }
  return `${shownCount} of ${openIssueCount} ${noun}`
}

/** The list of all open issues in the sidebar; selecting one shows it in both views. */
export function IssuePanel({
  openIssues,
  openIssueCount,
  partNames,
  chosenPartName,
  onChoosePart,
  selectedIssue,
  onSelectIssue,
}: IssuePanelProps) {
  const issueListHeadingId = useId()
  if (selectedIssue === null) {
    return (
      <p className={styles.empty}>No open issues left. Finish the review to export the score.</p>
    )
  }
  return (
    <section className={styles.panel} aria-labelledby={issueListHeadingId}>
      <h3 id={issueListHeadingId} className={styles.count}>
        {describeOpenIssueCount({ shownCount: openIssues.length, openIssueCount })}
      </h3>
      {partNames.length > 1 && (
        <label className={styles.partFilter}>
          Part
          <select
            value={chosenPartName ?? ALL_PARTS_VALUE}
            onChange={(event) =>
              onChoosePart(event.target.value === ALL_PARTS_VALUE ? null : event.target.value)
            }
          >
            <option value={ALL_PARTS_VALUE}>All parts</option>
            {partNames.map((partName) => (
              <option key={partName} value={partName}>
                {partName}
              </option>
            ))}
          </select>
        </label>
      )}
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
