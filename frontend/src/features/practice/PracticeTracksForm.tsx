import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { fetchPlayback, type Playback } from '../../api/playback.ts'
import { Button } from '../../components/Button.tsx'
import { Notice } from '../../components/Notice.tsx'
import { namedLines } from '../listen/playbackTones.ts'
import styles from './PracticeTracksForm.module.css'
import type { TrackChoice } from './trackTones.ts'
import { usePracticeTracks } from './usePracticeTracks.ts'

const SPEED_PERCENTS = [50, 60, 70, 80, 90, 100, 110, 125]
const DEFAULT_CHOICE: TrackChoice = { mix: 'loud', speedPercent: 100, hasCountIn: true }

/** One MP3 for every voice of a piece, for rehearsing at home. */
export function PracticeTracksForm({ jobId }: { jobId: string }) {
  // Fetched when the form is opened, so the tracks are of the score as it is now.
  const playbackQuery = useQuery({
    queryKey: ['jobs', jobId, 'practice-playback'],
    queryFn: () => fetchPlayback(jobId),
    gcTime: 0,
  })
  if (playbackQuery.isError) {
    return (
      <Notice tone="error" role="alert">
        The sound could not be loaded: {playbackQuery.error.message}
      </Notice>
    )
  }
  if (playbackQuery.data === undefined) {
    return <p>Loading the voices…</p>
  }
  return <TrackChoices playback={playbackQuery.data} />
}

function TrackChoices({ playback }: { playback: Playback }) {
  const voices = namedLines(playback)
  // Kept as what the user unticked, so that a voice is ticked until then.
  const [leftOutKeys, setLeftOutKeys] = useState<readonly string[]>([])
  const [choice, setChoice] = useState(DEFAULT_CHOICE)
  const tracks = usePracticeTracks()
  const chosenVoices = voices.filter((voice) => !leftOutKeys.includes(voice.key))

  function chooseVoice({ key, isChosen }: { key: string; isChosen: boolean }) {
    const otherKeys = leftOutKeys.filter((leftOutKey) => leftOutKey !== key)
    setLeftOutKeys(isChosen ? otherKeys : [...otherKeys, key])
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
              checked={!leftOutKeys.includes(voice.key)}
              onChange={(event) => chooseVoice({ key: voice.key, isChosen: event.target.checked })}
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
          Making the tracks: {tracks.doneCount} of {chosenVoices.length} ready.
        </p>
      ) : (
        <Button
          variant="primary"
          isMainAction
          disabled={chosenVoices.length === 0}
          onClick={() => tracks.make({ playback, voices: chosenVoices, choice })}
        >
          Make practice tracks
        </Button>
      )}
    </div>
  )
}
