import { describe, expect, it } from 'vitest'

import type { Playback } from '../../api/playback.ts'
import { elementIdsOfMeasure, measureStretchOf, soundingElementIds } from './playbackPosition.ts'

// Two bars of two quarters, the first one repeated; a note is tied into the second bar.
const PLAYBACK: Playback = {
  quarter_notes_per_minute: 60,
  measures: [
    { measure_index: 0, start: 0, length: 2 },
    { measure_index: 0, start: 2, length: 2 },
    { measure_index: 1, start: 4, length: 2 },
  ],
  lines: [
    {
      part_id: 'P1',
      part_name: 'Soprano',
      voice_number: 1,
      notes: [
        { element_ids: ['s1'], start: 0, length: 2, midi_pitch: 69, velocity: 80 },
        { element_ids: ['s1'], start: 2, length: 2, midi_pitch: 69, velocity: 80 },
        { element_ids: ['s2', 's3'], start: 4, length: 2, midi_pitch: 71, velocity: 80 },
      ],
    },
    {
      part_id: 'P2',
      part_name: 'Alto',
      voice_number: 1,
      notes: [{ element_ids: ['a1'], start: 4, length: 1, midi_pitch: 64, velocity: 80 }],
    },
  ],
}

describe('soundingElementIds', () => {
  it('names every written note of what sounds at a moment', () => {
    expect(soundingElementIds({ playback: PLAYBACK, quarter: 4.5 })).toEqual(['s2', 's3', 'a1'])
    expect(soundingElementIds({ playback: PLAYBACK, quarter: 5.5 })).toEqual(['s2', 's3'])
    expect(soundingElementIds({ playback: PLAYBACK, quarter: 6 })).toEqual([])
  })
})

describe('measureStretchOf', () => {
  it('is the first playing of the bar of the note', () => {
    expect(measureStretchOf({ playback: PLAYBACK, elementId: 's1' })).toEqual({
      fromQuarter: 0,
      untilQuarter: 2,
    })
  })

  it('has nothing for a rest, which is not played', () => {
    expect(measureStretchOf({ playback: PLAYBACK, elementId: 'rest' })).toBeNull()
  })
})

describe('elementIdsOfMeasure', () => {
  it('lists the notes starting in the bar, those of the picked voice first', () => {
    const ids = elementIdsOfMeasure({ playback: PLAYBACK, measureIndex: 1, pickedLineKey: 'P2-1' })

    expect(ids).toEqual(['a1', 's2', 'a1'])
  })
})
