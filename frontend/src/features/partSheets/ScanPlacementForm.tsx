import { useState } from 'react'

import type { PagePlacementRequest, PlacementSuggestionResponse } from '../../api/apiClient.ts'
import { Button } from '../../components/Button.tsx'
import { PageChoiceFields } from './PageChoiceFields.tsx'
import {
  isPossibleChoice,
  type PageChoice,
  pagePlacement,
  suggestedPageChoice,
} from './pageChoice.ts'
import styles from './PartSheets.module.css'

type ScanPlacementFormProps = {
  suggestion: PlacementSuggestionResponse
  isAdding: boolean
  onAdd: (request: { scoreVersion: number; pages: PagePlacementRequest[] }) => void
}

/** The pages of a scan, preset to the suggestion, to adapt and add to the score. */
export function ScanPlacementForm({ suggestion, isAdding, onAdd }: ScanPlacementFormProps) {
  const scoreBarCount = suggestion.score_bar_count
  const [choices, setChoices] = useState(() =>
    suggestion.pages.map((page) => suggestedPageChoice({ page, scoreBarCount })),
  )
  const included = choices.filter((choice) => choice.isIncluded)
  const canAdd =
    included.length > 0 && included.every((choice) => isPossibleChoice({ choice, scoreBarCount }))

  function changeChoice(changed: PageChoice) {
    setChoices(
      choices.map((choice) => (choice.pageNumber === changed.pageNumber ? changed : choice)),
    )
  }

  return (
    <div className={styles.placement}>
      <p className={styles.hint}>
        The score has {scoreBarCount} bars. Bars you corrected keep your notes.
      </p>
      {choices.map((choice) => (
        <PageChoiceFields key={choice.pageNumber} choice={choice} onChange={changeChoice} />
      ))}
      <div>
        <Button
          variant="primary"
          disabled={!canAdd || isAdding}
          onClick={() =>
            onAdd({ scoreVersion: suggestion.score_version, pages: included.map(pagePlacement) })
          }
        >
          {isAdding ? 'Adding…' : 'Add to score'}
        </Button>
      </div>
    </div>
  )
}
