import { useState } from 'react'

import type { PartSheetResponse } from '../../api/apiClient.ts'
import type { ScanOfJob } from '../../api/scanPlacement.ts'
import { Button } from '../../components/Button.tsx'
import { Notice } from '../../components/Notice.tsx'
import { partSheetErrorMessage } from './partSheetErrorMessage.ts'
import styles from './PartSheets.module.css'
import { ScanPlacementForm } from './ScanPlacementForm.tsx'
import { usePlacementSuggestion, useScanChanges } from './useScanPlacement.ts'

type ScanInScoreProps = {
  jobId: string
  partSheet: PartSheetResponse
}

/** Put a read scan into the score, or take it out again. */
export function ScanInScore({ jobId, partSheet }: ScanInScoreProps) {
  const scan = { jobId, sourceNumber: partSheet.source_number }
  const { add, takeOut } = useScanChanges(scan)
  const [isOpen, setIsOpen] = useState(false)
  const error = add.error ?? takeOut.error
  const fileName = partSheet.upload_file_name

  return (
    <div className={styles.placement}>
      <div>
        {partSheet.is_in_score ? (
          <Button
            variant="secondary"
            aria-label={`Take ${fileName} out of the score`}
            disabled={takeOut.isPending}
            onClick={() => takeOut.mutate()}
          >
            Take out of the score
          </Button>
        ) : (
          <Button
            variant="secondary"
            aria-label={`Add ${fileName} to the score`}
            aria-expanded={isOpen}
            onClick={() => setIsOpen(!isOpen)}
          >
            Add to the score…
          </Button>
        )}
      </div>
      {isOpen && !partSheet.is_in_score && (
        <SuggestedPlacement scan={scan} isAdding={add.isPending} onAdd={add.mutate} />
      )}
      {error !== null && (
        <Notice tone="error" role="alert">
          {partSheetErrorMessage(error)}
        </Notice>
      )}
    </div>
  )
}

type SuggestedPlacementProps = {
  scan: ScanOfJob
  isAdding: boolean
  onAdd: React.ComponentProps<typeof ScanPlacementForm>['onAdd']
}

function SuggestedPlacement({ scan, isAdding, onAdd }: SuggestedPlacementProps) {
  const { data: suggestion, error } = usePlacementSuggestion(scan)
  if (error !== null) {
    return (
      <Notice tone="error" role="alert">
        {partSheetErrorMessage(error)}
      </Notice>
    )
  }
  if (suggestion === undefined) {
    return <p className={styles.hint}>Looking where it belongs…</p>
  }
  if (!suggestion.can_be_added) {
    return (
      <p className={styles.hint}>
        This scan does not have every part of the score, so it cannot be added. It can check a part.
      </p>
    )
  }
  return (
    <ScanPlacementForm
      key={suggestion.score_version}
      suggestion={suggestion}
      isAdding={isAdding}
      onAdd={onAdd}
    />
  )
}
