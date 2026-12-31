import { useCallback, useEffect, useRef, useState } from 'react'

import type { Playback } from '../../api/playback.ts'
import {
  type ListeningChoice,
  quarterNotesPerSecond,
  type Stretch,
  tonesOfPlayback,
} from './playbackTones.ts'
import { playTones, type TonePlayer } from './tonePlayer.ts'

/** What is sounding now, and which stretch of the piece it is. */
type Sounding = Stretch & {
  player: TonePlayer
  /** The playback it was started from, which an edit may have replaced since. */
  playback: Playback
  speedPercent: number
}

function reachedQuarter({ player, playback, fromQuarter, speedPercent }: Sounding): number {
  const perSecond = quarterNotesPerSecond({ playback, speedPercent })
  return fromQuarter + player.elapsedSeconds() * perSecond
}

/**
 * Play and stop a piece. A new voice or speed is heard at once, from the place reached;
 * a changed score is heard from the next start.
 */
export function usePlayback(playback: Playback | undefined) {
  const [choice, setChoice] = useState<ListeningChoice>({ speedPercent: 100, loudLineKey: null })
  const [isPlaying, setIsPlaying] = useState(false)
  const soundingRef = useRef<Sounding | null>(null)

  const stop = useCallback((): void => {
    soundingRef.current?.player.stop()
    soundingRef.current = null
    setIsPlaying(false)
  }, [])

  function start({
    playback,
    choice,
    stretch,
  }: {
    playback: Playback
    choice: ListeningChoice
    stretch: Stretch
  }): void {
    stop()
    const tones = tonesOfPlayback({ playback, choice, stretch })
    if (tones.length === 0) {
      return
    }
    const player = playTones({ tones, onEnded: stop })
    soundingRef.current = { ...stretch, player, playback, speedPercent: choice.speedPercent }
    setIsPlaying(true)
  }

  /** Play a stretch of the piece as it is now. */
  function play(stretch: Stretch): void {
    if (playback !== undefined) {
      start({ playback, choice, stretch })
    }
  }

  function changeChoice(newChoice: ListeningChoice): void {
    setChoice(newChoice)
    const sounding = soundingRef.current
    if (sounding !== null) {
      const fromQuarter = reachedQuarter(sounding)
      const stretch = { fromQuarter, untilQuarter: sounding.untilQuarter }
      start({ playback: sounding.playback, choice: newChoice, stretch })
    }
  }

  /** What is sounding and how far it has come, or `null` in silence. */
  const reachedPosition = useCallback(() => {
    const sounding = soundingRef.current
    if (sounding === null) {
      return null
    }
    return { playback: sounding.playback, quarter: reachedQuarter(sounding) }
  }, [])

  // Leaving the piece silences it.
  useEffect(() => () => soundingRef.current?.player.stop(), [])

  return { choice, isPlaying, play, stop, changeChoice, reachedPosition }
}
