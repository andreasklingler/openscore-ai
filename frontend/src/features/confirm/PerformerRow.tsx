import type { InstrumentKey } from '../../api/readingChoice.ts'
import styles from './ConfirmPage.module.css'
import {
  INSTRUMENT_KEY_LABELS,
  INSTRUMENT_OPTIONS,
  KEYS_OF_INSTRUMENT,
  NO_KIND_OPTION,
  performerKindOfValue,
  performerKindValue,
  VOICE_OPTIONS,
} from './performerKinds.ts'
import { type PerformerFields, performerWithKind } from './readingChoiceForm.ts'

type PerformerRowProps = {
  label: string
  performer: PerformerFields
  onChange: (performer: PerformerFields) => void
}

/** Name and voice or instrument of one performer on a staff. */
export function PerformerRow({ label, performer, onChange }: PerformerRowProps) {
  function changeKind(value: string) {
    onChange(performerWithKind({ performer, performerKind: performerKindOfValue(value) }))
  }

  const { performerKind } = performer
  const instrumentKeys =
    performerKind.kind === 'instrument' ? KEYS_OF_INSTRUMENT[performerKind.instrument] : undefined

  function changeInstrumentKey(value: string) {
    const instrumentKey = instrumentKeys?.find((key: InstrumentKey) => key === value) ?? null
    onChange({ ...performer, instrumentKey })
  }

  return (
    <div className={styles.performer}>
      <label className={styles.field}>
        {label} name
        <input
          type="text"
          value={performer.name}
          maxLength={100}
          onChange={(event) => {
            onChange({ ...performer, name: event.target.value })
          }}
        />
      </label>
      <label className={styles.field}>
        {label} voice or instrument
        <select
          value={performerKindValue(performer.performerKind)}
          onChange={(event) => {
            changeKind(event.target.value)
          }}
        >
          <option value={NO_KIND_OPTION.value}>{NO_KIND_OPTION.label}</option>
          <optgroup label="Voices">
            {VOICE_OPTIONS.map((entry) => (
              <option key={entry.value} value={entry.value}>
                {entry.label}
              </option>
            ))}
          </optgroup>
          <optgroup label="Instruments">
            {INSTRUMENT_OPTIONS.map((entry) => (
              <option key={entry.value} value={entry.value}>
                {entry.label}
              </option>
            ))}
          </optgroup>
        </select>
      </label>
      {instrumentKeys !== undefined && (
        <label className={styles.field}>
          {label} instrument key
          <select
            value={performer.instrumentKey ?? ''}
            onChange={(event) => {
              changeInstrumentKey(event.target.value)
            }}
          >
            <option value="">Not given</option>
            {instrumentKeys.map((key) => (
              <option key={key} value={key}>
                {INSTRUMENT_KEY_LABELS[key]}
              </option>
            ))}
          </select>
        </label>
      )}
    </div>
  )
}
