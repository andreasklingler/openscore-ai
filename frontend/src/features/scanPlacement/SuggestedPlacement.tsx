import { userErrorMessage } from '../../api/apiRequestError.ts'
import type { ScanAddition, ScanOfJob } from '../../api/partSheets.ts'
import { Notice } from '../../components/Notice.tsx'
import styles from './ScanPlacement.module.css'
import { ScanPlacementForm } from './ScanPlacementForm.tsx'
import { usePlacementSuggestion } from './useScanPlacement.ts'

type SuggestedPlacementProps = {
  scan: ScanOfJob
  isAdding: boolean
  onAdd: (addition: ScanAddition) => void
}

/** The suggestion for a scan once it is there, as a form to adapt. */
export function SuggestedPlacement({ scan, isAdding, onAdd }: SuggestedPlacementProps) {
  const { data: suggestion, error } = usePlacementSuggestion(scan)
  if (error !== null) {
    return (
      <Notice tone="error" role="alert">
        {userErrorMessage(error)}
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
  // The user's choices are kept when the score changes, unless the bars or the pages do.
  const formKey = JSON.stringify([suggestion.score_bar_count, suggestion.pages])
  return (
    <ScanPlacementForm key={formKey} suggestion={suggestion} isAdding={isAdding} onAdd={onAdd} />
  )
}
