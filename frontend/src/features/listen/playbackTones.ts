import type { Playback, PlayedLine } from '../../api/playback.ts'

/** How loud the other voices are when one voice is picked out. */
const QUIET_LEVEL = 0.25
const LOUDEST_VELOCITY = 127
const SECONDS_PER_MINUTE = 60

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
  // MIDI pitch 69 is the A above middle C, 440 Hz; twelve steps double the frequency.
  return 440 * 2 ** ((midiPitch - 69) / 12)
}

function levelOfLine({ line, loudLineKey }: { line: PlayedLine; loudLineKey: string | null }) {
  const isQuiet = loudLineKey !== null && lineKey(line) !== loudLineKey
  return isQuiet ? QUIET_LEVEL : 1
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
  const tones: Tone[] = []
  for (const line of playback.lines) {
    // Shared between the lines, so that all sounding together do not distort.
    const lineGain = levelOfLine({ line, loudLineKey: choice.loudLineKey }) / playback.lines.length
    for (const note of line.notes) {
      const start = Math.max(note.start, fromQuarter)
      const end = note.start + note.length
      if (end <= start) {
        continue
      }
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
