import { createContext } from 'react'

import type { Playback } from '../../api/playback.ts'
import type { ListeningChoice } from './playbackTones.ts'

/** What the player bar shows and does. */
export type Player = {
  jobId: string
  scoreVersion: number
  aiRevision: string
  playback: Playback | undefined
  hasFailed: boolean
  choice: ListeningChoice
  isPlaying: boolean
  /** The measure being played, or the last one played. */
  measureIndex: number | null
  playOrStop: () => void
  changeChoice: (choice: ListeningChoice) => void
}

/** `null` while the piece cannot be played. */
export const PlayerContext = createContext<Player | null>(null)
