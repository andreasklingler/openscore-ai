import { type ChangeEvent, useRef } from 'react'

import { Button } from '../../components/Button.tsx'
import { Notice } from '../../components/Notice.tsx'
import { partSheetErrorMessage } from './partSheetErrorMessage.ts'
import { PartSheetList } from './PartSheetList.tsx'
import styles from './PartSheets.module.css'
import { usePartSheetChanges, usePartSheets } from './usePartSheets.ts'

type PartSheetPanelProps = {
  jobId: string
}

/** Upload and see a job's further scans, to add to the score or check it against. */
export function PartSheetPanel({ jobId }: PartSheetPanelProps) {
  const partSheetsQuery = usePartSheets(jobId)
  const { upload, remove, choosePart } = usePartSheetChanges(jobId)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const error = upload.error ?? remove.error ?? choosePart.error ?? partSheetsQuery.error

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const pickedFile = event.target.files?.item(0)
    if (pickedFile) {
      // Only a finished one is reset: resetting a running change would hide its outcome.
      if (!remove.isPending) {
        remove.reset()
      }
      upload.mutate(pickedFile)
    }
    // Cleared so that picking the same file again uploads it again.
    event.target.value = ''
  }

  function removeSheet(sourceNumber: number) {
    if (!upload.isPending) {
      upload.reset()
    }
    remove.mutate(sourceNumber)
  }

  return (
    <div className={styles.panel}>
      <p className={styles.hint}>
        More scans of this piece: a better version, further pages, or the sheet of one singer or
        instrument. Reading each one costs money; nothing changes the score until you say so.
      </p>
      {partSheetsQuery.data !== undefined && (
        <PartSheetList
          jobId={jobId}
          partSheets={partSheetsQuery.data.part_sheets}
          scoreParts={partSheetsQuery.data.score_parts}
          onRemove={removeSheet}
          onChoosePart={choosePart.mutate}
        />
      )}
      <input
        ref={fileInputRef}
        className={styles.fileInput}
        type="file"
        accept="application/pdf,image/jpeg,image/png,.pdf,.jpg,.jpeg,.png"
        aria-label="PDF or photo of a scan"
        tabIndex={-1}
        onChange={handleFileChange}
      />
      <div>
        <Button
          variant="secondary"
          disabled={upload.isPending}
          onClick={() => fileInputRef.current?.click()}
        >
          {upload.isPending ? 'Uploading…' : 'Add a scan'}
        </Button>
      </div>
      {error !== null && (
        <Notice tone="error" role="alert">
          {partSheetErrorMessage(error)}
        </Notice>
      )}
    </div>
  )
}
