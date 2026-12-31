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

export function lineKey(line: PlayedLine): string {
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

export function frequencyOfMidiPitch(midiPitch: number): number {
  return A4_HERTZ * 2 ** ((midiPitch - A4_MIDI_PITCH) / SEMITONES_PER_OCTAVE)
}

function levelOfLine({ line, loudLineKey }: { line: PlayedLine; loudLineKey: string | null }) {
  const isHeardInFull = loudLineKey === null || lineKey(line) === loudLineKey
  return isHeardInFull ? 1 : QUIET_LEVEL
}

/** A stretch of the piece, in quarter notes from its start. */
export type Stretch = {
  fromQuarter: number
  /** `null` plays to the end. */
  untilQuarter: number | null
}

function isHeardBetween({
  note,
  fromQuarter,
  untilQuarter,
}: {
  note: { start: number; length: number }
  fromQuarter: number
  untilQuarter: number
}): boolean {
  const endsAfterTheStart = note.start + note.length > fromQuarter
  const startsBeforeTheEnd = note.start < untilQuarter
  return endsAfterTheStart && startsBeforeTheEnd
}

/** The tones of a stretch. A note sounding across one of its ends is heard only inside it. */
export function tonesOfPlayback({
  playback,
  choice,
  stretch,
}: {
  playback: Playback
  choice: ListeningChoice
  stretch: Stretch
}): Tone[] {
  const { fromQuarter } = stretch
  const untilQuarter = stretch.untilQuarter ?? Number.POSITIVE_INFINITY
  const perSecond = quarterNotesPerSecond({ playback, speedPercent: choice.speedPercent })
  const loudLineKey = presentLineKey({ playback, loudLineKey: choice.loudLineKey })
  const tones: Tone[] = []
  for (const line of playback.lines) {
    // Shared between the lines, so that more voices do not mean more noise.
    const lineGain = levelOfLine({ line, loudLineKey }) / playback.lines.length
    const notesToBeHeard = line.notes.filter((note) =>
      isHeardBetween({ note, fromQuarter, untilQuarter }),
    )
    for (const note of notesToBeHeard) {
      const start = Math.max(note.start, fromQuarter)
      const end = Math.min(note.start + note.length, untilQuarter)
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
