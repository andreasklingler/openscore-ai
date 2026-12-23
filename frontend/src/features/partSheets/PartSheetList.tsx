import type { PartSheetResponse } from '../../api/apiClient.ts'
import { Button } from '../../components/Button.tsx'
import { partSheetStateText } from './partSheetStateText.ts'
import styles from './PartSheets.module.css'

type PartSheetListProps = {
  partSheets: PartSheetResponse[]
  onRemove: (sourceNumber: number) => void
}

/** The part sheets of a job with where reading each one stands. */
export function PartSheetList({ partSheets, onRemove }: PartSheetListProps) {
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
        </li>
      ))}
    </ul>
  )
}
