import type { BarChange, HistoryEntry } from '../../api/review.ts'
import { ARTICULATION_NAMES } from '../../lib/articulationText.ts'
import { describeReading } from '../../lib/readingText.ts'

const AUTHOR_TEXTS: Readonly<Record<HistoryEntry['author'], string>> = {
  user: 'You',
  accepted_fix: 'Accepted suggestion',
  undo: 'You took a change back',
  page_retry: 'Page read again',
  scan: 'Added scan',
  unknown: 'Change',
  automatic: 'Changed by the app',
}

export function describeAuthor(author: HistoryEntry['author']): string {
  return AUTHOR_TEXTS[author]
}

/** Such as "Soprano, bar 12", with the voice where a part has a second one. */
export function describeBar(change: BarChange): string {
  const voice = change.voice_number === 1 ? '' : `, voice ${change.voice_number}`
  return `${change.part_name}, bar ${change.bar_name}${voice}`
}

/** The words of each verse; from the second on with the verse's number. */
function versesText(syllables: readonly string[]): string {
  const texts = syllables.map((syllable, index) => {
    const number = index === 0 ? '' : ` ${index + 1}:`
    return syllable === '' ? '' : `${number} “${syllable}”`
  })
  return texts.join('')
}

/** The notes of a bar in words, each with its marks and syllable. */
export function describeNotes(notes: BarChange['before']): string {
  if (notes.length === 0) {
    return 'nothing'
  }
  const texts = notes.map(({ reading, syllable, further_syllables, articulations }) => {
    const syllableText = versesText([syllable, ...further_syllables])
    const marks = articulations.map((mark) => `, ${ARTICULATION_NAMES[mark].toLowerCase()}`)
    return `${describeReading(reading)}${marks.join('')}${syllableText}`
  })
  return texts.join(' · ')
}
