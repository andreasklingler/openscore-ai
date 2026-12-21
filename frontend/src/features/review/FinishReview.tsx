import { useState } from 'react'

import { Button } from '../../components/Button.tsx'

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
        <div className={styles.buttons}>
          <Button variant="primary" disabled={isDisabled} onClick={onFinish}>
            Finish anyway
          </Button>
          <Button variant="secondary" onClick={() => setIsConfirming(false)}>
            Cancel
          </Button>
        </div>
      </div>
    )
  }
  return (
    <div className={styles.finish}>
      <Button variant="secondary" disabled={isDisabled} onClick={startFinishing}>
        Finish review
      </Button>
      <p className={styles.note}>Open issues stay as transcribed. A finished review is final.</p>
    </div>
  )
}
