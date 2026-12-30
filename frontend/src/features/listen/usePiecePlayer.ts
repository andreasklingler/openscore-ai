import { useCallback, useEffect, useRef, useState } from 'react'

import { fetchPlayback, type Playback } from '../../api/playback.ts'
import { tonesOfPlayback } from './playbackTones.ts'
import { playTones, type TonePlayer } from './tonePlayer.ts'

const AS_WRITTEN = { speedPercent: 100, loudLineKey: null }
const WHOLE_PIECE = { fromQuarter: 0, untilQuarter: null }

/** One press of a play button. Its audio is opened during the press, as browsers demand. */
type PlayRequest = {
  jobId: string
  context: AudioContext
  /** Missing while the piece is still loading. */
  player: TonePlayer | null
}

function silence({ player, context }: PlayRequest): void {
  if (player === null) {
    void context.close()
  } else {
    player.stop()
  }
}

/**
 * Play whole pieces from the start, one at a time, where no score is shown. Voice and speed are
 * chosen on the piece's own screen.
 */
export function usePiecePlayer() {
  const [playingJobId, setPlayingJobId] = useState<string | null>(null)
  const [failedJobId, setFailedJobId] = useState<string | null>(null)
  // The latest press; what loads for an earlier one is dropped.
  const requestRef = useRef<PlayRequest | null>(null)

  const stop = useCallback((): void => {
    if (requestRef.current !== null) {
      silence(requestRef.current)
      requestRef.current = null
    }
    setPlayingJobId(null)
  }, [])

  function sound({ request, playback }: { request: PlayRequest; playback: Playback }): void {
    const tones = tonesOfPlayback({ playback, choice: AS_WRITTEN, stretch: WHOLE_PIECE })
    if (tones.length === 0) {
      stop()
      return
    }
    request.player = playTones({ tones, onEnded: stop, context: request.context })
  }

  async function play(jobId: string): Promise<void> {
    stop()
    setFailedJobId(null)
    setPlayingJobId(jobId)
    const request: PlayRequest = { jobId, context: new AudioContext(), player: null }
    requestRef.current = request
    let playback: Playback
    try {
      playback = await fetchPlayback(jobId)
    } catch {
      if (requestRef.current === request) {
        stop()
        setFailedJobId(jobId)
      }
      return
    }
    if (requestRef.current === request) {
      sound({ request, playback })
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
  useEffect(() => stop, [stop])

  return { playingJobId, failedJobId, playOrStop, stop }
}
