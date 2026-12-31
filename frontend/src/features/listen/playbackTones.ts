import type { Playback, PlayedLine } from '../../api/playback.ts'

/** How loud the other voices are when one voice is picked out. */
const QUIET_LEVEL = 0.25
const LOUDEST_VELOCITY = 127
const SECONDS_PER_MINUTE = 60
/** MIDI pitch 69 is the A above middle C; twelve steps double the frequency. */
const A4_MIDI_PITCH = 69
const A4_HERTZ = 440
const SEMITONES_PER_OCTAVE = 12

/** One tone for the browser to sound. */
export type Tone = {
  /** From the moment of pressing play. */
  startSeconds: number
  lengthSeconds: number
  frequencyHertz: number
  /** From 0 (silent) to 1. */
  gain: number
}

export type ListeningChoice = {
  speedPercent: number
  /** The voice line to hear above the others, or `null` to hear all alike. */
  loudLineKey: string | null
}

export type NamedLine = {
  key: string
  name: string
}

function lineKey(line: PlayedLine): string {
  return `${line.part_id}-${line.voice_number}`
}

/** Each voice line with its part's name, numbered only where a part has several. */
export function namedLines(playback: Playback): NamedLine[] {
  return playback.lines.map((line) => {
    const linesOfPart = playback.lines.filter((other) => other.part_id === line.part_id)
    const hasSeveralVoices = linesOfPart.length > 1
    const name = hasSeveralVoices ? `${line.part_name} ${line.voice_number}` : line.part_name
    return { key: lineKey(line), name }
  })
}

/** The picked voice, or `null` where an edit has taken it out of the piece. */
export function presentLineKey({
  playback,
  loudLineKey,
}: {
  playback: Playback
  loudLineKey: string | null
}): string | null {
  const isPresent = playback.lines.some((line) => lineKey(line) === loudLineKey)
  return isPresent ? loudLineKey : null
}

export function quarterNotesPerSecond({
  playback,
  speedPercent,
}: {
  playback: Playback
  speedPercent: number
}): number {
  return (playback.quarter_notes_per_minute * (speedPercent / 100)) / SECONDS_PER_MINUTE
}

function frequencyOfMidiPitch(midiPitch: number): number {
  return A4_HERTZ * 2 ** ((midiPitch - A4_MIDI_PITCH) / SEMITONES_PER_OCTAVE)
}

function levelOfLine({ line, loudLineKey }: { line: PlayedLine; loudLineKey: string | null }) {
  const isHeardInFull = loudLineKey === null || lineKey(line) === loudLineKey
  return isHeardInFull ? 1 : QUIET_LEVEL
}

/**
 * The tones still to be heard from `fromQuarter` on. A note already sounding there is heard
 * for the rest of its length.
 */
export function tonesOfPlayback({
  playback,
  choice,
  fromQuarter,
}: {
  playback: Playback
  choice: ListeningChoice
  fromQuarter: number
}): Tone[] {
  const perSecond = quarterNotesPerSecond({ playback, speedPercent: choice.speedPercent })
  const loudLineKey = presentLineKey({ playback, loudLineKey: choice.loudLineKey })
  const tones: Tone[] = []
  for (const line of playback.lines) {
    // Shared between the lines, so that more voices do not mean more noise.
    const lineGain = levelOfLine({ line, loudLineKey }) / playback.lines.length
    const notesToBeHeard = line.notes.filter((note) => note.start + note.length > fromQuarter)
    for (const note of notesToBeHeard) {
      const start = Math.max(note.start, fromQuarter)
      const end = note.start + note.length
      tones.push({
        startSeconds: (start - fromQuarter) / perSecond,
        lengthSeconds: (end - start) / perSecond,
        frequencyHertz: frequencyOfMidiPitch(note.midi_pitch),
        gain: (note.velocity / LOUDEST_VELOCITY) * lineGain,
      })
    }
  }
  return tones
}
