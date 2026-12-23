import { useState } from 'react'

import type { PartSheetResponse, ScorePartResponse } from '../../api/apiClient.ts'
import { Button } from '../../components/Button.tsx'
import styles from './PartSheets.module.css'
import type { PartChoice } from './usePartSheets.ts'

const NOT_CHOSEN = ''

type PartSheetMatchProps = {
  partSheet: PartSheetResponse
  scoreParts: ScorePartResponse[]
  onChoosePart: (choice: PartChoice) => void
}

function matchStatusText({
  partSheet,
  hasUnsavedChange,
}: {
  partSheet: PartSheetResponse
  hasUnsavedChange: boolean
}): string {
  if (hasUnsavedChange) {
    return 'Not saved yet. Confirm to keep it.'
  }
  if (partSheet.matched_part_id !== null) {
    return 'Confirmed.'
  }
  if (partSheet.suggested_part_id !== null) {
    return 'Suggested from the notes. Please confirm.'
  }
  return 'No part fits clearly. Please choose one.'
}

/** Which part of the score a read sheet is: preset to the suggestion, confirmed by the user. */
export function PartSheetMatch({ partSheet, scoreParts, onChoosePart }: PartSheetMatchProps) {
  const [pickedPartId, setPickedPartId] = useState<string | null>(null)
  const storedPartId = partSheet.matched_part_id ?? partSheet.suggested_part_id ?? NOT_CHOSEN
  const selectedPartId = pickedPartId ?? storedPartId
  const isAlreadyConfirmed = selectedPartId === (partSheet.matched_part_id ?? NOT_CHOSEN)

  function confirm() {
    onChoosePart({
      sourceNumber: partSheet.source_number,
      partId: selectedPartId === NOT_CHOSEN ? null : selectedPartId,
    })
  }

  return (
    <div className={styles.match}>
      <label className={styles.matchLabel}>
        Which part is this?
        <select
          aria-label={`Which part is ${partSheet.upload_file_name}?`}
          value={selectedPartId}
          onChange={(event) => setPickedPartId(event.target.value)}
        >
          <option value={NOT_CHOSEN}>Not chosen</option>
          {scoreParts.map((scorePart) => (
            <option key={scorePart.part_id} value={scorePart.part_id}>
              {scorePart.name}
            </option>
          ))}
        </select>
      </label>
      <Button
        variant="secondary"
        aria-label={`Confirm the part of ${partSheet.upload_file_name}`}
        disabled={isAlreadyConfirmed}
        onClick={confirm}
      >
        Confirm
      </Button>
      <span className={styles.hint}>
        {matchStatusText({ partSheet, hasUnsavedChange: selectedPartId !== storedPartId })}
      </span>
    </div>
  )
}
