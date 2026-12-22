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
 * The fixes with their own "Instead" button. Where the score already holds a correction, that
 * is every offered fix, the suggested one too; else only the ones besides it.
 */
function fixesOfferedInstead(issue: ReviewIssueResponse) {
  const otherFixes = (issue.other_fix_descriptions ?? []).map((description, position) => ({
    description,
    fixIndex: position + 1,
  }))
  if (issue.is_pre_corrected !== true || issue.fix_description === null) {
    return otherFixes
  }
  return [{ description: issue.fix_description, fixIndex: 0 }, ...otherFixes]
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
  const isPreCorrected = issue.is_pre_corrected === true
  const otherFixes = fixesOfferedInstead(issue)
  return (
    <div className={styles.actions}>
      {canAccept && !isPreCorrected && (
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
        otherFixes.map(({ description, fixIndex }) => (
          <Button
            key={`${issue.issue_id}-${fixIndex}`}
            variant="secondary"
            isMainAction
            disabled={isDisabled}
            onClick={() => (fixIndex === 0 ? onAccept() : onAcceptOtherFix(fixIndex))}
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
