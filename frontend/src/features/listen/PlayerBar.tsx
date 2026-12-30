import { keepPreviousData, useQuery } from '@tanstack/react-query'

import type { JobResponse, ReviewStateResponse } from '../../api/apiClient.ts'
import { fetchPlayback } from '../../api/playback.ts'
import { Button } from '../../components/Button.tsx'
import { playbackQueryKey } from '../../lib/queryKeys.ts'
import { namedLines, presentLineKey } from './playbackTones.ts'
import styles from './PlayerBar.module.css'
import { usePlayback } from './usePlayback.ts'
import { usePlayKey } from './usePlayKey.ts'

const SPEED_PERCENTS = [50, 60, 70, 80, 90, 100, 110, 125]
const ALL_VOICES = ''

type PlayerBarProps = {
  job: JobResponse
  reviewState: ReviewStateResponse
}

/** The player under the score, once the piece can be played. */
export function PlayerBar({ job, reviewState }: PlayerBarProps) {
  if (job.state !== 'ready_for_review') {
    return null
  }
  return (
    <PlayerControls
      jobId={job.id}
      scoreVersion={reviewState.score_version}
      aiRevision={reviewState.ai_revision}
    />
  )
}

type PlayerControlsProps = {
  jobId: string
  scoreVersion: number
  aiRevision: string
}

/** Play or stop the piece, pick out one voice and change the speed. */
function PlayerControls({ jobId, scoreVersion, aiRevision }: PlayerControlsProps) {
  // Loaded before the press, because a browser allows sound only straight from one.
  const playbackQuery = useQuery({
    queryKey: playbackQueryKey({ jobId, scoreVersion, aiRevision }),
    queryFn: () => fetchPlayback(jobId),
    // The sound of the last version stays playable while the new one loads.
    placeholderData: keepPreviousData,
  })
  const { choice, isPlaying, playOrStop, changeChoice } = usePlayback(playbackQuery.data)
  usePlayKey(playOrStop)
  const playback = playbackQuery.data
  const lines = playback === undefined ? [] : namedLines(playback)
  const loudLineKey =
    playback === undefined ? null : presentLineKey({ playback, loudLineKey: choice.loudLineKey })
  const canPlayOrStop = isPlaying || playbackQuery.data !== undefined

  return (
    <div className={styles.playerBar} role="group" aria-label="Listen">
      <Button variant="secondary" disabled={!canPlayOrStop} onClick={playOrStop}>
        {isPlaying ? 'Stop' : 'Play'}
      </Button>
      <label>
        Louder{' '}
        <select
          className={styles.select}
          value={loudLineKey ?? ALL_VOICES}
          onChange={(event) => {
            const value = event.target.value
            const pickedLineKey = value === ALL_VOICES ? null : value
            changeChoice({ ...choice, loudLineKey: pickedLineKey })
          }}
        >
          <option value={ALL_VOICES}>All voices alike</option>
          {lines.map((line) => (
            <option key={line.key} value={line.key}>
              {line.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Speed{' '}
        <select
          className={styles.select}
          value={choice.speedPercent}
          onChange={(event) =>
            changeChoice({ ...choice, speedPercent: Number(event.target.value) })
          }
        >
          {SPEED_PERCENTS.map((percent) => (
            <option key={percent} value={percent}>
              {percent} %
            </option>
          ))}
        </select>
      </label>
      {playbackQuery.isError && (
        <span className={styles.problem}>The sound could not be loaded.</span>
      )}
    </div>
  )
}
