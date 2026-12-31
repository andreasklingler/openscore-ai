import { useState } from 'react'

import type { ReviewIssueResponse, VoiceResponse } from '../../api/apiClient.ts'
import {
  voiceSheetArchiveUrl,
  voiceSheetUrl,
  type InstrumentSheet,
  type VoiceSheetOptions,
} from '../../api/voiceSheets.ts'
import { ButtonLink } from '../../components/ButtonLink.tsx'
import { Notice } from '../../components/Notice.tsx'
import { doubtWarnings } from './doubtfulVoices.ts'
import { InstrumentSheetFields } from './InstrumentSheetFields.tsx'
import { SheetOption } from './SheetOption.tsx'
import styles from './Share.module.css'

type LayoutOptions = Omit<VoiceSheetOptions, 'semitones'>

const DEFAULT_LAYOUT: LayoutOptions = {
  combine_long_rests: true,
  turn_pages_at_rests: true,
  put_shared_staff_on_one_sheet: false,
}

type VoiceSheetsFormProps = {
  jobId: string
  voices: readonly VoiceResponse[]
  openIssues: readonly ReviewIssueResponse[]
  semitones: number
}

/** Choose the voices and how their sheets are printed, then download one PDF for each. */
export function VoiceSheetsForm({ jobId, voices, openIssues, semitones }: VoiceSheetsFormProps) {
  // Kept as what the user unticked, so that a voice is ticked until then.
  const [leftOutIds, setLeftOutIds] = useState<readonly string[]>([])
  const [layout, setLayout] = useState(DEFAULT_LAYOUT)
  const [instrumentSheet, setInstrumentSheet] = useState<InstrumentSheet | null>(null)
  const options = { ...layout, semitones }
  const chosenVoices = voices.filter((voice) => !leftOutIds.includes(voice.part_id))
  const chosenPartIds = chosenVoices.map((voice) => voice.part_id)
  const hasSharedStaff = voices.some((voice) => voice.shares_staff_with !== null)

  function chooseVoice(partId: string, isChosen: boolean) {
    const otherIds = leftOutIds.filter((leftOutId) => leftOutId !== partId)
    setLeftOutIds(isChosen ? otherIds : [...otherIds, partId])
  }

  function setOption(name: keyof LayoutOptions, isWanted: boolean) {
    setLayout({ ...layout, [name]: isWanted })
  }

  return (
    <div className={styles.card}>
      <h2 className={styles.heading}>A sheet for every voice</h2>
      <ul className={styles.voices} aria-label="Voices">
        {voices.map((voice) => (
          <li key={voice.part_id} className={styles.voice}>
            <SheetOption
              label={voice.name}
              isChecked={chosenPartIds.includes(voice.part_id)}
              onChange={(isChosen) => chooseVoice(voice.part_id, isChosen)}
            />
            <a
              href={voiceSheetUrl({ jobId, partId: voice.part_id, options })}
              target="_blank"
              rel="noreferrer"
              aria-label={`Look at the sheet of ${voice.name}`}
            >
              Look at it
            </a>
          </li>
        ))}
      </ul>
      <SheetOption
        label="Combine long rests"
        isChecked={options.combine_long_rests}
        onChange={(isWanted) => setOption('combine_long_rests', isWanted)}
      />
      <SheetOption
        label="Turn pages at a rest"
        isChecked={options.turn_pages_at_rests}
        onChange={(isWanted) => setOption('turn_pages_at_rests', isWanted)}
      />
      {hasSharedStaff && (
        <SheetOption
          label="Voices that share a staff on one sheet"
          isChecked={options.put_shared_staff_on_one_sheet}
          onChange={(isWanted) => setOption('put_shared_staff_on_one_sheet', isWanted)}
        />
      )}
      <InstrumentSheetFields
        voices={voices}
        instrumentSheet={instrumentSheet}
        onChange={setInstrumentSheet}
      />
      {doubtWarnings({ voices, chosenVoices, openIssues }).map((warning) => (
        <Notice key={warning} tone="warning">
          {warning}
        </Notice>
      ))}
      {chosenPartIds.length === 0 ? (
        <p>Tick at least one voice.</p>
      ) : (
        <ButtonLink
          variant="primary"
          isMainAction
          href={voiceSheetArchiveUrl({
            jobId,
            partIds: chosenPartIds,
            options,
            instrumentSheet,
          })}
          download
        >
          Download voice sheets
        </ButtonLink>
      )}
    </div>
  )
}
