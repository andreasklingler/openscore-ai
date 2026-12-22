import type { ReviewIssueResponse } from '../../api/apiClient.ts'
import { Button } from '../../components/Button.tsx'
import { availableIssueActions } from './availableIssueActions.ts'
import styles from './IssueActions.module.css'

type IssueActionsProps = {
  issue: ReviewIssueResponse
  isDisabled: boolean
  onAccept: () => void
  /** Accept one of the other offered fixes, numbered from 1. */
  onAcceptOtherFix: (fixIndex: number) => void
  onKeep: () => void
  onRetryPage: (pageNumber: number) => void
}

/**
 * The buttons for the current issue: Accept, one per other offered fix, and Keep; or Retry page
 * for a page issue.
 */
export function IssueActions({
  issue,
  isDisabled,
  onAccept,
  onAcceptOtherFix,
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
      {canAccept &&
        issue.other_fix_descriptions?.map((description, position) => (
          <Button
            key={`${issue.issue_id}-${position}`}
            variant="secondary"
            isMainAction
            disabled={isDisabled}
            onClick={() => onAcceptOtherFix(position + 1)}
          >
            Instead: {description}
          </Button>
        ))}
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
