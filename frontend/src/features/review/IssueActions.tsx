import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import { availableIssueActions } from './availableIssueActions.ts'
import styles from './IssueActions.module.css'

type IssueActionsProps = {
  issue: ReviewIssueResponse
  isDisabled: boolean
  onAccept: () => void
  onKeep: () => void
  onRetryPage: (pageNumber: number) => void
}

/** The buttons for the current issue: Accept and Keep, or Retry page for a page issue. */
export function IssueActions({
  issue,
  isDisabled,
  onAccept,
  onKeep,
  onRetryPage,
}: IssueActionsProps) {
  const { canAccept, canKeep, pageNumberToRetry } = availableIssueActions(issue)
  return (
    <div className={styles.actions}>
      {canAccept && (
        <button type="button" disabled={isDisabled} aria-keyshortcuts="A" onClick={onAccept}>
          Accept <kbd aria-hidden="true">A</kbd>
        </button>
      )}
      {canKeep && (
        <button type="button" disabled={isDisabled} aria-keyshortcuts="K" onClick={onKeep}>
          Keep <kbd aria-hidden="true">K</kbd>
        </button>
      )}
      {pageNumberToRetry !== null && (
        <button type="button" disabled={isDisabled} onClick={() => onRetryPage(pageNumberToRetry)}>
          Retry page
        </button>
      )}
      <p className={styles.keyHint}>N and P go to the next and previous issue.</p>
    </div>
  )
}
