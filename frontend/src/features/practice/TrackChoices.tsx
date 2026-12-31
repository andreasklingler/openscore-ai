import { useState } from 'react'

import { Button } from '../../components/Button.tsx'
import { Notice } from '../../components/Notice.tsx'
import type { NamedLine } from '../listen/playbackTones.ts'
import styles from './PracticeTracksForm.module.css'
import type { TrackChoice } from './trackTones.ts'
import { usePracticeTracks } from './usePracticeTracks.ts'

const SPEED_PERCENTS = [50, 60, 70, 80, 90, 100, 110, 125]
const DEFAULT_CHOICE: TrackChoice = { mix: 'loud', speedPercent: 100, hasCountIn: true }

type TrackChoicesProps = {
  jobId: string
  semitones: number
  voices: readonly NamedLine[]
}

/** Tick the voices, choose the sound and make the tracks. */
export function TrackChoices({ jobId, semitones, voices }: TrackChoicesProps) {
  // Kept as what the user unticked, so that a voice is ticked until then.
  const [leftOutKeys, setLeftOutKeys] = useState<readonly string[]>([])
  const [choice, setChoice] = useState(DEFAULT_CHOICE)
  const tracks = usePracticeTracks({ jobId, semitones })
  const voiceKeys = voices.map((voice) => voice.key).filter(isChosen)

  function isChosen(voiceKey: string): boolean {
    return !leftOutKeys.includes(voiceKey)
  }

  function chooseVoice({ key, isTicked }: { key: string; isTicked: boolean }) {
    const otherKeys = leftOutKeys.filter((leftOutKey) => leftOutKey !== key)
    setLeftOutKeys(isTicked ? otherKeys : [...otherKeys, key])
  }

  return (
    <div className={styles.card}>
      <h2 className={styles.heading}>A track for every voice</h2>
      <fieldset className={styles.group}>
        <legend>Voices</legend>
        {voices.map((voice) => (
          <label key={voice.key} className={styles.option}>
            <input
              type="checkbox"
              checked={isChosen(voice.key)}
              onChange={(event) => chooseVoice({ key: voice.key, isTicked: event.target.checked })}
            />
            {voice.name}
          </label>
        ))}
      </fieldset>
      <fieldset className={styles.group}>
        <legend>On each track</legend>
        <label className={styles.option}>
          <input
            type="radio"
            name="mix"
            checked={choice.mix === 'loud'}
            onChange={() => setChoice({ ...choice, mix: 'loud' })}
          />
          That voice loud, the others quiet
        </label>
        <label className={styles.option}>
          <input
            type="radio"
            name="mix"
            checked={choice.mix === 'alone'}
            onChange={() => setChoice({ ...choice, mix: 'alone' })}
          />
          That voice alone
        </label>
      </fieldset>
      <label className={styles.option}>
        Speed
        <select
          className={styles.select}
          value={choice.speedPercent}
          onChange={(event) => setChoice({ ...choice, speedPercent: Number(event.target.value) })}
        >
          {SPEED_PERCENTS.map((percent) => (
            <option key={percent} value={percent}>
              {percent} %
            </option>
          ))}
        </select>
      </label>
      <label className={styles.option}>
        <input
          type="checkbox"
          checked={choice.hasCountIn}
          onChange={(event) => setChoice({ ...choice, hasCountIn: event.target.checked })}
        />
        One bar of count-in
      </label>
      {tracks.hasFailed && (
        <Notice tone="error" role="alert">
          The tracks could not be made.
        </Notice>
      )}
      {tracks.isMaking ? (
        <p role="status">
          Making the tracks: {tracks.doneCount} of {tracks.trackCount} ready.
        </p>
      ) : (
        <Button
          variant="primary"
          isMainAction
          disabled={voiceKeys.length === 0}
          onClick={() => tracks.make({ voiceKeys, choice })}
        >
          Make practice tracks
        </Button>
      )}
    </div>
  )
}
