import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { type ReactNode, useEffect, useMemo, useState } from 'react'

import type { JobResponse, ReviewStateResponse } from '../../api/apiClient.ts'
import { fetchPlayback, type Playback } from '../../api/playback.ts'
import { ListeningContext } from '../../listening/listeningContext.ts'
import { playbackQueryKey } from '../../lib/queryKeys.ts'
import {
  measureAt,
  measureStretchOf,
  playedNoteOf,
  soundingElementIds,
} from './playbackPosition.ts'
import { PlayerContext } from './playerContext.ts'
import { useChangedPitchSound } from './useChangedPitchSound.ts'
import { usePlayback } from './usePlayback.ts'
import { usePlayKey } from './usePlayKey.ts'

/** How often the marked notes follow the sound. */
const FOLLOW_INTERVAL_MILLISECONDS = 50

type ReachedPosition = () => { playback: Playback; quarter: number } | null

/** The notes sounding now and the measure last played, looked up again while playing. */
function useFollowedPosition({
  isPlaying,
  reachedPosition,
}: {
  isPlaying: boolean
  reachedPosition: ReachedPosition
}) {
  // A text, so that the same notes as a moment ago change nothing.
  const [soundingText, setSoundingText] = useState('')
  const [measureIndex, setMeasureIndex] = useState<number | null>(null)

  useEffect(() => {
    if (!isPlaying) {
      return
    }
    function follow(): void {
      const position = reachedPosition()
      if (position === null) {
        return
      }
      setSoundingText(soundingElementIds(position).join(' '))
      const measure = measureAt(position)
      if (measure !== null) {
        setMeasureIndex(measure.measure_index)
      }
    }
    follow()
    const intervalId = window.setInterval(follow, FOLLOW_INTERVAL_MILLISECONDS)
    return () => {
      window.clearInterval(intervalId)
      setSoundingText('')
    }
  }, [isPlaying, reachedPosition])

  // The same list until other notes sound, so that the score is not marked and scrolled anew.
  const soundingIds = useMemo(
    () => (soundingText === '' ? [] : soundingText.split(' ')),
    [soundingText],
  )
  return { soundingIds, measureIndex }
}

/** What sounds when, or `undefined` while the piece cannot be played. */
function useLoadedPlayback({
  job,
  reviewState,
}: {
  job: JobResponse
  reviewState: ReviewStateResponse
}) {
  const { score_version: scoreVersion, ai_revision: aiRevision } = reviewState
  const isPlayable = job.state === 'ready_for_review'
  // Loaded before the press, because a browser allows sound only straight from one.
  const playbackQuery = useQuery({
    queryKey: playbackQueryKey({ jobId: job.id, scoreVersion, aiRevision }),
    queryFn: () => fetchPlayback(job.id),
    enabled: isPlayable,
    // The sound of the last version stays playable while the new one loads.
    placeholderData: keepPreviousData,
  })
  const playback = isPlayable ? playbackQuery.data : undefined
  return { playback, isPlayable, hasFailed: playbackQuery.isError }
}

/** The player and everything that starts, stops and follows it. */
function useListening({
  job,
  reviewState,
}: {
  job: JobResponse
  reviewState: ReviewStateResponse
}) {
  const { playback, isPlayable, hasFailed } = useLoadedPlayback({ job, reviewState })
  const { choice, isPlaying, play, stop, changeChoice, reachedPosition } = usePlayback(playback)
  const { soundingIds, measureIndex } = useFollowedPosition({ isPlaying, reachedPosition })
  const [selectedElementId, selectNote] = useState<string | null>(null)
  useChangedPitchSound({ playback, elementId: selectedElementId })
  // A piece that is being read again falls silent.
  useEffect(() => {
    if (!isPlayable) {
      stop()
    }
  }, [isPlayable, stop])

  function playOrStop(): void {
    if (isPlaying) {
      stop()
      return
    }
    const hasSelectedNote = playback !== undefined && selectedElementId !== null
    const note = hasSelectedNote ? playedNoteOf({ playback, elementId: selectedElementId }) : null
    play({ fromQuarter: note?.start ?? 0, untilQuarter: null })
  }
  usePlayKey(isPlayable ? playOrStop : null)

  function stretchOfBar(elementId: string) {
    return playback === undefined ? null : measureStretchOf({ playback, elementId })
  }

  const listening = {
    soundingElementIds: soundingIds,
    selectNote,
    canPlayBarOf: (elementId: string) => stretchOfBar(elementId) !== null,
    playBarOf: (elementId: string) => {
      const stretch = stretchOfBar(elementId)
      if (stretch !== null) {
        play(stretch)
      }
    },
  }
  const player = {
    jobId: job.id,
    scoreVersion: reviewState.score_version,
    aiRevision: reviewState.ai_revision,
    playback,
    hasFailed,
    choice,
    isPlaying,
    measureIndex,
    playOrStop,
    changeChoice,
  }
  return { listening, player: isPlayable ? player : null }
}

type ListeningProviderProps = {
  job: JobResponse
  reviewState: ReviewStateResponse
  /** The drawn score, the note box and the player bar. */
  children: ReactNode
}

/** Connects the player bar with the drawn score. */
export function ListeningProvider({ job, reviewState, children }: ListeningProviderProps) {
  const { listening, player } = useListening({ job, reviewState })
  return (
    <ListeningContext value={listening}>
      <PlayerContext value={player}>{children}</PlayerContext>
    </ListeningContext>
  )
}
