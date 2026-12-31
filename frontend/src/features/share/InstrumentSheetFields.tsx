import type { VoiceResponse } from '../../api/apiClient.ts'
import type { InstrumentSheet } from '../../api/voiceSheets.ts'
import { INSTRUMENT_LABELS, isInstrumentChoice } from './instrumentChoices.ts'
import styles from './Share.module.css'

type InstrumentSheetFieldsProps = {
  voices: readonly VoiceResponse[]
  instrumentSheet: InstrumentSheet | null
  onChange: (instrumentSheet: InstrumentSheet | null) => void
}

/** Optionally one more sheet: a voice, then the instrument to write it for. */
export function InstrumentSheetFields({
  voices,
  instrumentSheet,
  onChange,
}: InstrumentSheetFieldsProps) {
  const rewritableVoices = voices.filter((voice) => voice.can_change_instrument)

  function chooseVoice(partId: string) {
    if (partId === '') {
      onChange(null)
      return
    }
    onChange({ partId, instrument: instrumentSheet?.instrument ?? 'clarinet_in_b_flat' })
  }

  function chooseInstrument(value: string) {
    if (instrumentSheet !== null && isInstrumentChoice(value)) {
      onChange({ ...instrumentSheet, instrument: value })
    }
  }

  return (
    <>
      <label className={styles.field}>
        Also write one voice for another instrument
        <select
          value={instrumentSheet?.partId ?? ''}
          onChange={(event) => chooseVoice(event.target.value)}
        >
          <option value="">None</option>
          {rewritableVoices.map((voice) => (
            <option key={voice.part_id} value={voice.part_id}>
              {voice.name}
            </option>
          ))}
        </select>
      </label>
      {instrumentSheet !== null && (
        <label className={styles.field}>
          Instrument
          <select
            value={instrumentSheet.instrument}
            onChange={(event) => chooseInstrument(event.target.value)}
          >
            {Object.entries(INSTRUMENT_LABELS).map(([instrument, label]) => (
              <option key={instrument} value={instrument}>
                {label}
              </option>
            ))}
          </select>
        </label>
      )}
    </>
  )
}
