import { useEffect, useRef, useState } from 'react'

import type { Playback } from '../../api/playback.ts'
import { type ListeningChoice, quarterNotesPerSecond, tonesOfPlayback } from './playbackTones.ts'
import { playTones, type TonePlayer } from './tonePlayer.ts'

/** What is sounding now, and where in the piece it started. */
type Sounding = {
  player: TonePlayer
  /** The playback it was started from, which an edit may have replaced since. */
  playback: Playback
  fromQuarter: number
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

  function stop(): void {
    soundingRef.current?.player.stop()
    soundingRef.current = null
    setIsPlaying(false)
  }

  function start({
    playback,
    choice,
    fromQuarter,
  }: {
    playback: Playback
    choice: ListeningChoice
    fromQuarter: number
  }): void {
    stop()
    const tones = tonesOfPlayback({ playback, choice, fromQuarter })
    if (tones.length === 0) {
      return
    }
    const player = playTones({ tones, onEnded: stop })
    soundingRef.current = { player, playback, fromQuarter, speedPercent: choice.speedPercent }
    setIsPlaying(true)
  }

  function playOrStop(): void {
    if (isPlaying) {
      stop()
    } else if (playback !== undefined) {
      start({ playback, choice, fromQuarter: 0 })
    }
  }

  function changeChoice(newChoice: ListeningChoice): void {
    setChoice(newChoice)
    const sounding = soundingRef.current
    if (sounding !== null) {
      const fromQuarter = reachedQuarter(sounding)
      start({ playback: sounding.playback, choice: newChoice, fromQuarter })
    }
  }

  // Leaving the piece silences it.
  useEffect(() => () => soundingRef.current?.player.stop(), [])

  return { choice, isPlaying, playOrStop, changeChoice }
}
