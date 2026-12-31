import { describe, expect, it } from 'vitest'

import type { Playback } from '../../api/playback.ts'
import { tonesOfTrack } from './trackTones.ts'

const NOTE = { element_ids: ['a'], start: 0, length: 2, midi_pitch: 69, velocity: 127 }

const PLAYBACK: Playback = {
  quarter_notes_per_minute: 60,
  measures: [{ measure_index: 0, start: 0, length: 2 }],
  measure_element_ids: [['a', 'b']],
  lines: [
    { part_id: 'P1', part_name: 'Soprano', voice_number: 1, notes: [NOTE] },
    { part_id: 'P2', part_name: 'Alto', voice_number: 1, notes: [{ ...NOTE, midi_pitch: 81 }] },
  ],
}

describe('tonesOfTrack', () => {
  it('has the picked voice in front of the others', () => {
    const choice = { mix: 'loud', speedPercent: 100, hasCountIn: false } as const

    const tones = tonesOfTrack({ playback: PLAYBACK, pickedLineKey: 'P2-1', choice })

    expect(tones.map((tone) => [tone.frequencyHertz, tone.gain])).toEqual([
      [440, 0.125],
      [880, 0.5],
    ])
  })

  it('counts a bar of three eighths in eighths', () => {
    const choice = { mix: 'alone', speedPercent: 100, hasCountIn: true } as const
    const playback = { ...PLAYBACK, measures: [{ measure_index: 0, start: 0, length: 1.5 }] }

    const tones = tonesOfTrack({ playback, pickedLineKey: 'P1-1', choice })

    expect(tones.map((tone) => tone.startSeconds)).toEqual([0, 0.5, 1, 1.5])
  })

  it('counts one bar in before the voice alone', () => {
    const choice = { mix: 'alone', speedPercent: 50, hasCountIn: true } as const

    const tones = tonesOfTrack({ playback: PLAYBACK, pickedLineKey: 'P1-1', choice })

    expect(tones.map((tone) => [tone.startSeconds, tone.frequencyHertz])).toEqual([
      [0, 1500],
      [2, 1500],
      [4, 440],
    ])
  })
})
