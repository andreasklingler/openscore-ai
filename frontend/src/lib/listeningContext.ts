import { createContext } from 'react'

/** What the drawn score and the note box know about, and ask of, the player. */
export type Listening = {
  /** The notes to be heard at this moment. */
  soundingElementIds: readonly string[]
  /** Where Play starts: the selected note, or `null` for the top of the piece. */
  chooseStartNote: (elementId: string | null) => void
  /** False for a rest and for a piece that is not ready to be played. */
  canPlayBarOf: (elementId: string) => boolean
  playBarOf: (elementId: string) => void
}

/** Where there is no player, nothing sounds and nothing can be played. */
export const ListeningContext = createContext<Listening>({
  soundingElementIds: [],
  chooseStartNote: () => {},
  canPlayBarOf: () => false,
  playBarOf: () => {},
})
