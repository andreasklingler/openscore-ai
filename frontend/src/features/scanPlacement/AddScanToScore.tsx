import { useState } from 'react'

import { userErrorMessage } from '../../api/apiRequestError.ts'
import type { ScanOfJob } from '../../api/partSheets.ts'
import { Button } from '../../components/Button.tsx'
import { Notice } from '../../components/Notice.tsx'
import styles from './ScanPlacement.module.css'
import { SuggestedPlacement } from './SuggestedPlacement.tsx'
import { useAddScan } from './useScanPlacement.ts'

type AddScanToScoreProps = {
  scan: ScanOfJob
  fileName: string
}

/** A button that opens where the pages of a read scan would go in the score. */
export function AddScanToScore({ scan, fileName }: AddScanToScoreProps) {
  const add = useAddScan(scan)
  const [isOpen, setIsOpen] = useState(false)

  function toggle() {
    add.reset()
    setIsOpen(!isOpen)
  }

  return (
    <div className={styles.placement}>
      <div>
        <Button
          variant="secondary"
          aria-label={`Add ${fileName} to the score`}
          aria-expanded={isOpen}
          onClick={toggle}
        >
          Add to the score…
        </Button>
      </div>
      {isOpen && <SuggestedPlacement scan={scan} isAdding={add.isPending} onAdd={add.mutate} />}
      {add.error !== null && (
        <Notice tone="error" role="alert">
          {userErrorMessage(add.error)}
        </Notice>
      )}
    </div>
  )
}
