import { useEffect, useRef } from 'react'

import type { Playback } from '../../api/playback.ts'
import { playedNoteOf } from './playbackPosition.ts'
import { frequencyOfMidiPitch } from './playbackTones.ts'
import { playTones } from './tonePlayer.ts'

const SOUND_SECONDS = 0.6
const SOUND_GAIN = 0.5

type HeardNote = {
  elementId: string
  midiPitch: number
}

/** Sound the selected note when its pitch is changed, at the pitch it is played at. */
export function useChangedPitchSound({
  playback,
  elementId,
}: {
  playback: Playback | undefined
  elementId: string | null
}): void {
  const lastHeardRef = useRef<HeardNote | null>(null)

  useEffect(() => {
    if (playback === undefined || elementId === null) {
      lastHeardRef.current = null
      return
    }
    const note = playedNoteOf({ playback, elementId })
    if (note === null) {
      lastHeardRef.current = null
      return
    }
    const lastHeard = lastHeardRef.current
    const isSameNote = lastHeard?.elementId === elementId
    if (isSameNote && lastHeard.midiPitch !== note.midi_pitch) {
      const frequencyHertz = frequencyOfMidiPitch(note.midi_pitch)
      const tone = { startSeconds: 0, lengthSeconds: SOUND_SECONDS, gain: SOUND_GAIN }
      // The player closes itself when the tone ends.
      playTones({ tones: [{ ...tone, frequencyHertz }], onEnded: () => {} })
    }
    lastHeardRef.current = { elementId, midiPitch: note.midi_pitch }
  }, [playback, elementId])
}
