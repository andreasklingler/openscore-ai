import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { type ReactNode, useEffect, useState } from 'react'

import type { JobResponse, ReviewStateResponse } from '../../api/apiClient.ts'
import { fetchPlayback, type Playback } from '../../api/playback.ts'
import { ListeningContext } from '../../lib/listeningContext.ts'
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
const NO_ELEMENT_IDS: readonly string[] = []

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

  const soundingIds = soundingText === '' ? NO_ELEMENT_IDS : soundingText.split(' ')
  return { soundingText, soundingIds, measureIndex }
}

type ListeningProviderProps = {
  job: JobResponse
  reviewState: ReviewStateResponse
  /** The drawn score, the note box and the player bar. */
  children: ReactNode
}

/** Connects the player bar with the drawn score, once the piece can be played. */
export function ListeningProvider({ job, reviewState, children }: ListeningProviderProps) {
  const { id: jobId } = job
  const { score_version: scoreVersion, ai_revision: aiRevision } = reviewState
  const isPlayable = job.state === 'ready_for_review'
  // Loaded before the press, because a browser allows sound only straight from one.
  const playbackQuery = useQuery({
    queryKey: playbackQueryKey({ jobId, scoreVersion, aiRevision }),
    queryFn: () => fetchPlayback(jobId),
    enabled: isPlayable,
    // The sound of the last version stays playable while the new one loads.
    placeholderData: keepPreviousData,
  })
  const playback = playbackQuery.data
  const { choice, isPlaying, play, stop, changeChoice, reachedPosition } = usePlayback(playback)
  const { soundingText, soundingIds, measureIndex } = useFollowedPosition({
    isPlaying,
    reachedPosition,
  })
  const [startElementId, setStartElementId] = useState<string | null>(null)
  useChangedPitchSound({ playback, elementId: startElementId })

  function playOrStop(): void {
    if (isPlaying) {
      stop()
      return
    }
    const hasStartNote = playback !== undefined && startElementId !== null
    const startNote = hasStartNote ? playedNoteOf({ playback, elementId: startElementId }) : null
    play({ fromQuarter: startNote?.start ?? 0, untilQuarter: null })
  }
  usePlayKey(playOrStop)

  function stretchOfBar(elementId: string) {
    return playback === undefined ? null : measureStretchOf({ playback, elementId })
  }

  const listening = {
    // Keeps the same list until other notes sound, so that the score is not marked anew.
    soundingElementIds: soundingText === '' ? NO_ELEMENT_IDS : soundingIds,
    chooseStartNote: setStartElementId,
    canPlayBarOf: (elementId: string) => stretchOfBar(elementId) !== null,
    playBarOf: (elementId: string) => {
      const stretch = stretchOfBar(elementId)
      if (stretch !== null) {
        play(stretch)
      }
    },
  }
  const player = {
    jobId,
    scoreVersion,
    aiRevision,
    playback,
    hasFailed: playbackQuery.isError,
    choice,
    isPlaying,
    measureIndex,
    playOrStop,
    changeChoice,
  }

  return (
    <ListeningContext value={listening}>
      <PlayerContext value={isPlayable ? player : null}>{children}</PlayerContext>
    </ListeningContext>
  )
}
