import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import { Button } from '../../components/Button.tsx'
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
        <Button
          variant="primary"
          isMainAction
          shortcutKey="A"
          disabled={isDisabled}
          onClick={onAccept}
        >
          Accept
        </Button>
      )}
      {canKeep && (
        <Button
          variant="secondary"
          isMainAction
          shortcutKey="K"
          disabled={isDisabled}
          onClick={onKeep}
        >
          Keep
        </Button>
      )}
      {pageNumberToRetry !== null && (
        <Button
          variant="primary"
          isMainAction
          disabled={isDisabled}
          onClick={() => onRetryPage(pageNumberToRetry)}
        >
          Retry page
        </Button>
      )}
    </div>
  )
}
