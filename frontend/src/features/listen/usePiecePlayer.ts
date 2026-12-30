import { useEffect, useRef, useState } from 'react'

import { fetchPlayback } from '../../api/playback.ts'
import { tonesOfPlayback } from './playbackTones.ts'
import { playTones, type TonePlayer } from './tonePlayer.ts'

const AS_WRITTEN = { speedPercent: 100, loudLineKey: null }
const WHOLE_PIECE = { fromQuarter: 0, untilQuarter: null }

/**
 * Play whole pieces from the start, one at a time, where no score is shown. Voice and speed are
 * chosen on the piece's own screen.
 */
export function usePiecePlayer() {
  const [playingJobId, setPlayingJobId] = useState<string | null>(null)
  const [failedJobId, setFailedJobId] = useState<string | null>(null)
  const playerRef = useRef<TonePlayer | null>(null)
  // The piece asked for last, so that one that loads late does not start over it.
  const wantedJobIdRef = useRef<string | null>(null)

  function stop(): void {
    wantedJobIdRef.current = null
    playerRef.current?.stop()
    playerRef.current = null
    setPlayingJobId(null)
  }

  async function play(jobId: string): Promise<void> {
    stop()
    setFailedJobId(null)
    setPlayingJobId(jobId)
    wantedJobIdRef.current = jobId
    try {
      const playback = await fetchPlayback(jobId)
      if (wantedJobIdRef.current !== jobId) {
        return
      }
      const tones = tonesOfPlayback({ playback, choice: AS_WRITTEN, stretch: WHOLE_PIECE })
      if (tones.length === 0) {
        stop()
        return
      }
      playerRef.current = playTones({ tones, onEnded: stop })
    } catch {
      stop()
      setFailedJobId(jobId)
    }
  }

  function playOrStop(jobId: string): void {
    if (playingJobId === jobId) {
      stop()
    } else {
      void play(jobId)
    }
  }

  // Leaving the page silences the piece, also one that is still loading.
  useEffect(
    () => () => {
      wantedJobIdRef.current = null
      playerRef.current?.stop()
    },
    [],
  )

  return { playingJobId, failedJobId, playOrStop }
}
