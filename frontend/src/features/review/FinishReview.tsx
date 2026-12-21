import { useState } from 'react'

import { describeMissingPages } from './finishWarning.ts'
import styles from './FinishReview.module.css'

type FinishReviewProps = {
  failedPageNumbers: readonly number[]
  isDisabled: boolean
  onFinish: () => void
}

/**
 * Finish the review; open issues stay as transcribed. While a page is still failed, the user
 * first confirms that it will be missing from the export.
 */
export function FinishReview({ failedPageNumbers, isDisabled, onFinish }: FinishReviewProps) {
  const [isConfirming, setIsConfirming] = useState(false)
  const needsConfirmation = failedPageNumbers.length > 0

  function startFinishing(): void {
    if (needsConfirmation) {
      setIsConfirming(true)
      return
    }
    onFinish()
  }

  if (isConfirming && needsConfirmation) {
    return (
      <div role="group" aria-label="Confirm finishing" className={styles.confirmation}>
        <p className={styles.warning}>{describeMissingPages(failedPageNumbers)}</p>
        <button type="button" disabled={isDisabled} onClick={onFinish}>
          Finish anyway
        </button>
        <button type="button" onClick={() => setIsConfirming(false)}>
          Cancel
        </button>
      </div>
    )
  }
  return (
    <div className={styles.finish}>
      <button type="button" disabled={isDisabled} onClick={startFinishing}>
        Finish review
      </button>
      <p className={styles.note}>Open issues stay as transcribed. A finished review is final.</p>
    </div>
  )
}
