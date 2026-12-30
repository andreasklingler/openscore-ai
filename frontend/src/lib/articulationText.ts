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
