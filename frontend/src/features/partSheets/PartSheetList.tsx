import type { PartSheetResponse, ScorePartResponse } from '../../api/apiClient.ts'
import { Button } from '../../components/Button.tsx'
import { PartSheetMatch } from './PartSheetMatch.tsx'
import { partSheetStateText } from './partSheetStateText.ts'
import styles from './PartSheets.module.css'
import { ScanUse } from './ScanUse.tsx'
import type { PartChoice } from './usePartSheets.ts'

type PartSheetListProps = {
  jobId: string
  partSheets: PartSheetResponse[]
  scoreParts: ScorePartResponse[]
  onRemove: (sourceNumber: number) => void
  onChoosePart: (choice: PartChoice) => void
}

/** The added scans of a job with where each one stands. */
export function PartSheetList({
  jobId,
  partSheets,
  scoreParts,
  onRemove,
  onChoosePart,
}: PartSheetListProps) {
  if (partSheets.length === 0) {
    return <p className={styles.hint}>No scans added yet.</p>
  }
  return (
    <ul className={styles.list} aria-label="Added scans">
      {partSheets.map((partSheet) => (
        <li key={partSheet.source_number} className={styles.sheet}>
          <span className={styles.fileName}>{partSheet.upload_file_name}</span>
          <span className={styles.hint}>{partSheetStateText(partSheet)}</span>
          <Button
            variant="secondary"
            aria-label={`Remove ${partSheet.upload_file_name}`}
            disabled={partSheet.state === 'reading' || partSheet.is_in_score}
            onClick={() => onRemove(partSheet.source_number)}
          >
            Remove
          </Button>
          {partSheet.state === 'read' && scoreParts.length > 0 && !partSheet.is_in_score && (
            <PartSheetMatch
              partSheet={partSheet}
              scoreParts={scoreParts}
              onChoosePart={onChoosePart}
            />
          )}
          {partSheet.state === 'read' && scoreParts.length > 0 && (
            <div className={styles.added}>
              <ScanUse jobId={jobId} partSheet={partSheet} />
            </div>
          )}
        </li>
      ))}
    </ul>
  )
}
