/** The moves offered, from the highest down; 0 is the piece as on the sheet. */
export const TRANSPOSITION_CHOICES: readonly { semitones: number; label: string }[] = [
  { semitones: 6, label: 'Six semitones up' },
  { semitones: 5, label: 'A fourth up' },
  { semitones: 4, label: 'A major third up' },
  { semitones: 3, label: 'A minor third up' },
  { semitones: 2, label: 'A tone up' },
  { semitones: 1, label: 'A semitone up' },
  { semitones: 0, label: 'As on the sheet' },
  { semitones: -1, label: 'A semitone down' },
  { semitones: -2, label: 'A tone down' },
  { semitones: -3, label: 'A minor third down' },
  { semitones: -4, label: 'A major third down' },
  { semitones: -5, label: 'A fourth down' },
  { semitones: -6, label: 'Six semitones down' },
]
