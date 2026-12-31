import { describe, expect, it, vi } from 'vitest'

import { makePracticeTracks, trackFileName } from './practiceTracks.ts'
import { samplesOfTones, SAMPLES_PER_SECOND } from './synthesis.ts'

const NOTE = { element_ids: ['a'], start: 0, length: 1, midi_pitch: 69, velocity: 127 }

describe('makePracticeTracks', () => {
  it('packs one MP3 for each voice and says how far it is', async () => {
    const playback = {
      quarter_notes_per_minute: 120,
      measures: [{ measure_index: 0, start: 0, length: 1 }],
      measure_element_ids: [['a']],
      lines: [{ part_id: 'P1', part_name: 'Soprano', voice_number: 1, notes: [NOTE] }],
    }
    const onTrackDone = vi.fn()

    const archive = makePracticeTracks({
      request: {
        playback,
        voices: [{ key: 'P1-1', name: 'Soprano' }],
        choice: { mix: 'loud', speedPercent: 100, hasCountIn: false },
      },
      onTrackDone,
    })

    const text = new TextDecoder().decode(await archive.arrayBuffer())
    expect(text).toContain('01 Soprano.mp3')
    expect(onTrackDone).toHaveBeenCalledExactlyOnceWith(1)
  })
})

describe('samplesOfTones', () => {
  it('turns the track down instead of cutting off what is too loud', () => {
    const tone = { startSeconds: 0, lengthSeconds: 1, frequencyHertz: 1, gain: 1 }

    const samples = samplesOfTones([tone, tone, tone])

    // A wave of one cycle a second is at its peak after a quarter of a second.
    expect(samples[SAMPLES_PER_SECOND / 4]).toBeCloseTo(1)
    expect(samples[SAMPLES_PER_SECOND / 12]).toBeCloseTo(1 / 3)
  })
})

describe('trackFileName', () => {
  it('numbers the voices and leaves out what a file name cannot hold', () => {
    expect(trackFileName({ name: 'Horn in F/E', position: 3 })).toBe('03 Horn in F E.mp3')
  })
})
