import type { Articulation } from '../api/noteShapes.ts'

/** In the order the buttons are shown. */
export const ARTICULATION_NAMES: Readonly<Record<Articulation, string>> = {
  staccato: 'Staccato',
  tenuto: 'Tenuto',
  accent: 'Accent',
  marcato: 'Marcato',
  fermata: 'Fermata',
  breath_mark: 'Breath mark',
}

export const ARTICULATIONS = Object.keys(ARTICULATION_NAMES) as Articulation[]

/** The articulations a note or rest can have: a rest can only be held with a fermata. */
export function articulationsFor(readingKind: 'note' | 'rest'): Articulation[] {
  return readingKind === 'rest' ? ['fermata'] : ARTICULATIONS
}
