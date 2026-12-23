import type { PartSheetResponse, ScorePartResponse } from '../../api/apiClient.ts'
import { Button } from '../../components/Button.tsx'
import { PartSheetMatch } from './PartSheetMatch.tsx'
import { partSheetStateText } from './partSheetStateText.ts'
import styles from './PartSheets.module.css'
import type { PartChoice } from './usePartSheets.ts'

type PartSheetListProps = {
  partSheets: PartSheetResponse[]
  scoreParts: ScorePartResponse[]
  onRemove: (sourceNumber: number) => void
  onChoosePart: (choice: PartChoice) => void
}

/** The part sheets of a job with where reading each one stands. */
export function PartSheetList({
  partSheets,
  scoreParts,
  onRemove,
  onChoosePart,
}: PartSheetListProps) {
  if (partSheets.length === 0) {
    return <p className={styles.hint}>No part sheets yet.</p>
  }
  return (
    <ul className={styles.list} aria-label="Part sheets">
      {partSheets.map((partSheet) => (
        <li key={partSheet.source_number} className={styles.sheet}>
          <span className={styles.fileName}>{partSheet.upload_file_name}</span>
          <span className={styles.hint}>{partSheetStateText(partSheet)}</span>
          <Button
            variant="secondary"
            aria-label={`Remove ${partSheet.upload_file_name}`}
            disabled={partSheet.state === 'reading'}
            onClick={() => onRemove(partSheet.source_number)}
          >
            Remove
          </Button>
          {partSheet.state === 'read' && scoreParts.length > 0 && (
            <PartSheetMatch
              partSheet={partSheet}
              scoreParts={scoreParts}
              onChoosePart={onChoosePart}
            />
          )}
        </li>
      ))}
    </ul>
  )
}
