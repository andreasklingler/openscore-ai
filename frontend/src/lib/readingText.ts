/** What a note or rest says, in words. */
import type { NoteReading } from '../api/review.ts'

const ALTERATION_SIGNS: Readonly<Record<number, string>> = {
  [-2]: '𝄫',
  [-1]: '♭',
  0: '',
  1: '♯',
  2: '𝄪',
}

function describeDots(dots: number): string {
  if (dots === 0) {
    return ''
  }
  if (dots === 1) {
    return ', 1 dot'
  }
  return `, ${dots} dots`
}

/** A reading in words, such as "F♯4, quarter, 1 dot". */
export function describeReading(reading: NoteReading): string {
  const { note_value: noteValue, dots } = reading.duration
  const tuplet = reading.duration.tuplet
  const tupletText = tuplet == null ? '' : `, ${tuplet.actual_notes} in ${tuplet.normal_notes}`
  const length = `${noteValue.replaceAll('_', '-')}${describeDots(dots)}${tupletText}`
  if (reading.kind === 'rest') {
    return reading.is_full_measure ? 'Rest for the whole bar' : `Rest, ${length}`
  }
  const { step, alteration, octave } = reading.pitch
  const tie = reading.tied_to_next ? ', tied to the next' : ''
  return `${step}${ALTERATION_SIGNS[alteration] ?? ''}${octave}, ${length}${tie}`
}
