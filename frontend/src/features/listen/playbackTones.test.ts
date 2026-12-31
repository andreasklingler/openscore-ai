import { describe, expect, it } from 'vitest'

import type { Playback } from '../../api/playback.ts'
import { namedLines, presentLineKey, tonesOfPlayback } from './playbackTones.ts'

const A_QUARTER = { element_ids: ['a'], start: 0, length: 1, midi_pitch: 69, velocity: 127 }
const HIGH_HALF = { element_ids: ['b'], start: 1, length: 2, midi_pitch: 81, velocity: 127 }

const PLAYBACK: Playback = {
  quarter_notes_per_minute: 60,
  measures: [],
  measure_element_ids: [],
  lines: [
    { part_id: 'P1', part_name: 'Soprano', voice_number: 1, notes: [A_QUARTER] },
    { part_id: 'P2', part_name: 'Alto', voice_number: 1, notes: [HIGH_HALF] },
  ],
}

describe('tonesOfPlayback', () => {
  it('times the notes by the tempo and the speed', () => {
    const tones = tonesOfPlayback({
      playback: PLAYBACK,
      choice: { speedPercent: 50, loudLineKey: null },
      stretch: { fromQuarter: 0, untilQuarter: null },
    })

    expect(tones).toEqual([
      { startSeconds: 0, lengthSeconds: 2, frequencyHertz: 440, gain: 0.5 },
      { startSeconds: 2, lengthSeconds: 4, frequencyHertz: 880, gain: 0.5 },
    ])
  })

  it('quietens every voice but the picked one', () => {
    const tones = tonesOfPlayback({
      playback: PLAYBACK,
      choice: { speedPercent: 100, loudLineKey: 'P2-1' },
      stretch: { fromQuarter: 0, untilQuarter: null },
    })

    expect(tones.map((tone) => tone.gain)).toEqual([0.125, 0.5])
  })

  it('starts in the middle with the rest of a sounding note', () => {
    const tones = tonesOfPlayback({
      playback: PLAYBACK,
      choice: { speedPercent: 100, loudLineKey: null },
      stretch: { fromQuarter: 2, untilQuarter: null },
    })

    expect(tones).toEqual([{ startSeconds: 0, lengthSeconds: 1, frequencyHertz: 880, gain: 0.5 }])
  })
})

describe('presentLineKey', () => {
  it('drops a picked voice that the piece no longer has', () => {
    expect(presentLineKey({ playback: PLAYBACK, loudLineKey: 'P2-1' })).toBe('P2-1')
    expect(presentLineKey({ playback: PLAYBACK, loudLineKey: 'P2-2' })).toBeNull()
  })
})

describe('namedLines', () => {
  it('numbers the voices only of a part that has several', () => {
    const secondVoice = { part_id: 'P1', part_name: 'Soprano', voice_number: 2, notes: [] }
    const playback = { ...PLAYBACK, lines: [...PLAYBACK.lines, secondVoice] }

    expect(namedLines(playback).map((line) => line.name)).toEqual([
      'Soprano 1',
      'Alto',
      'Soprano 2',
    ])
  })
})
