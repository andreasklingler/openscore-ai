import type {
  Instrument,
  InstrumentKey,
  LyricsLanguage,
  VoiceType,
} from '../../api/readingChoice.ts'

// Records keyed by the generated union types: a new backend value fails `tsc` until it has a label.

export const VOICE_LABELS: Record<VoiceType, string> = {
  soprano: 'Soprano',
  alto: 'Alto',
  tenor: 'Tenor',
  bass: 'Bass',
}

export const INSTRUMENT_LABELS: Record<Instrument, string> = {
  piccolo: 'Piccolo',
  flute: 'Flute',
  recorder: 'Recorder',
  oboe: 'Oboe',
  english_horn: 'English horn',
  clarinet: 'Clarinet',
  bass_clarinet: 'Bass clarinet',
  bassoon: 'Bassoon',
  contrabassoon: 'Contrabassoon',
  saxophone: 'Saxophone',
  horn: 'Horn',
  trumpet: 'Trumpet',
  flugelhorn: 'Flugelhorn',
  trombone: 'Trombone',
  euphonium: 'Euphonium',
  tuba: 'Tuba',
  timpani: 'Timpani',
  percussion: 'Percussion',
  harp: 'Harp',
  guitar: 'Guitar',
  piano: 'Piano',
  harpsichord: 'Harpsichord',
  organ: 'Organ',
  harmonium: 'Harmonium',
  celesta: 'Celesta',
  accordion: 'Accordion',
  violin: 'Violin',
  viola: 'Viola',
  cello: 'Cello',
  double_bass: 'Double bass',
  other: 'Other instrument',
}

export const INSTRUMENT_KEY_LABELS: Record<InstrumentKey, string> = {
  c: 'In C',
  d: 'In D',
  e_flat: 'In E♭ (Es)',
  e: 'In E',
  f: 'In F',
  g: 'In G',
  a: 'In A',
  b_flat: 'In B♭ (B)',
}

/**
 * The keys offered for the instruments that transpose by key. A copy of the backend's table in
 * `instrument_transposition.py`, plus "In C" where that means "as written".
 */
export const KEYS_OF_INSTRUMENT: Partial<Record<Instrument, readonly InstrumentKey[]>> = {
  clarinet: ['b_flat', 'a', 'c', 'd', 'e_flat'],
  bass_clarinet: ['b_flat', 'a'],
  trumpet: ['b_flat', 'c', 'd', 'e_flat', 'e', 'f', 'g', 'a'],
  horn: ['f', 'e_flat', 'd', 'e', 'c', 'g', 'a', 'b_flat'],
  flugelhorn: ['b_flat'],
  saxophone: ['e_flat', 'b_flat'],
}

export const LYRICS_LANGUAGE_LABELS: Record<LyricsLanguage, string> = {
  german: 'German',
  latin: 'Latin',
  english: 'English',
  italian: 'Italian',
  french: 'French',
  other: 'Other',
}

/** What a performer is: a choir voice, an instrument or neither. */
export type PerformerKind =
  | { kind: 'voice'; voiceType: VoiceType }
  | { kind: 'instrument'; instrument: Instrument }
  | { kind: 'none' }

/** The value a performer kind has in the select, e.g. `voice:alto`. */
export function performerKindValue(performerKind: PerformerKind): string {
  if (performerKind.kind === 'voice') {
    return `voice:${performerKind.voiceType}`
  }
  if (performerKind.kind === 'instrument') {
    return `instrument:${performerKind.instrument}`
  }
  return ''
}

export type PerformerKindOption = {
  value: string
  label: string
  performerKind: PerformerKind
}

function option(performerKind: PerformerKind, label: string): PerformerKindOption {
  return { value: performerKindValue(performerKind), label, performerKind }
}

function keysOf<Key extends string>(labels: Record<Key, string>): Key[] {
  // Object.keys types its result as string[]; the guard narrows it back without a cast.
  return Object.keys(labels).filter((key): key is Key => key in labels)
}

export const VOICE_OPTIONS: readonly PerformerKindOption[] = keysOf(VOICE_LABELS).map((voiceType) =>
  option({ kind: 'voice', voiceType }, VOICE_LABELS[voiceType]),
)

export const INSTRUMENT_OPTIONS: readonly PerformerKindOption[] = keysOf(INSTRUMENT_LABELS).map(
  (instrument) => option({ kind: 'instrument', instrument }, INSTRUMENT_LABELS[instrument]),
)

export const NO_KIND_OPTION = option({ kind: 'none' }, 'Not set')

/** The kind a select value stands for; an unknown value is no kind. */
export function performerKindOfValue(value: string): PerformerKind {
  const match = [...VOICE_OPTIONS, ...INSTRUMENT_OPTIONS].find((entry) => entry.value === value)
  return match?.performerKind ?? NO_KIND_OPTION.performerKind
}
