import { useState } from 'react'

import { Button } from '../../components/Button.tsx'
import { CheckButton } from './CheckButton.tsx'
import { type FactDraft, factOfDraft, FACT_KINDS, isFactKind } from './factDraft.ts'
import type { ReviewedScore } from './reviewedScore.ts'
import styles from './TellForm.module.css'

type TellFormProps = {
  jobId: string
  review: ReviewedScore
  barIndices: readonly number[]
  partIds: readonly string[]
}

/** Leaves room for the sentence around the words within what the server takes. */
const LONGEST_TYPED_FACT = 400
const EMPTY_DRAFT: FactDraft = { kind: 'unison', detail: '' }

/** Tells the AI something the user knows about the selected bars. */
export function TellForm(selection: TellFormProps) {
  const [isOpen, setIsOpen] = useState(false)
  const [draft, setDraft] = useState(EMPTY_DRAFT)
  const fact = factOfDraft(draft)
  const { detailLabel } = FACT_KINDS[draft.kind]

  function chooseKind(value: string): void {
    if (isFactKind(value)) {
      setDraft({ kind: value, detail: '' })
    }
  }
  return (
    <>
      <Button variant="secondary" aria-expanded={isOpen} onClick={() => setIsOpen(!isOpen)}>
        Tell the AI
      </Button>
      {isOpen && (
        <div className={styles.form}>
          <label>
            What you know{' '}
            <select value={draft.kind} onChange={(event) => chooseKind(event.target.value)}>
              {Object.entries(FACT_KINDS).map(([kind, { label }]) => (
                <option key={kind} value={kind}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          {detailLabel !== null && (
            <label>
              {detailLabel}{' '}
              <input
                value={draft.detail}
                maxLength={LONGEST_TYPED_FACT}
                onChange={(event) => setDraft({ ...draft, detail: event.target.value })}
              />
            </label>
          )}
          {fact !== null && <CheckButton {...selection} basis={fact} />}
        </div>
      )}
    </>
  )
}
