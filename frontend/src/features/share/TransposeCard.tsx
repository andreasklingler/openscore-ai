import { Notice } from '../../components/Notice.tsx'
import { keySignatureText } from '../../lib/keySignatureText.ts'
import styles from './Share.module.css'
import { TRANSPOSITION_CHOICES } from './transpositionChoices.ts'
import { useTransposition } from './useShareData.ts'

type TransposeCardProps = {
  jobId: string
  semitones: number
  onChange: (semitones: number) => void
}

/** Move the whole piece up or down, and see the new key and who gets out of range. */
export function TransposeCard({ jobId, semitones, onChange }: TransposeCardProps) {
  const { data: preview, error } = useTransposition({ jobId, semitones })

  return (
    <div className={styles.card}>
      <h2 className={styles.heading}>Transpose</h2>
      <label className={styles.field}>
        Whole piece
        <select value={semitones} onChange={(event) => onChange(Number(event.target.value))}>
          {TRANSPOSITION_CHOICES.map((choice) => (
            <option key={choice.semitones} value={choice.semitones}>
              {choice.label}
            </option>
          ))}
        </select>
      </label>
      {preview !== undefined && (
        <p>
          Key: {keySignatureText(preview.key_before)} becomes {keySignatureText(preview.key_after)}.
        </p>
      )}
      {preview?.warnings.map((warning) => (
        <Notice key={warning} tone="warning">
          {warning}
        </Notice>
      ))}
      {error !== null && (
        <Notice tone="error" role="alert">
          {error.message}
        </Notice>
      )}
    </div>
  )
}
