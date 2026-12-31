import type { InstrumentChoice } from '../../api/apiClient.ts'

/** The instruments a voice can be written for, as the list names them. */
export const INSTRUMENT_LABELS: Readonly<Record<InstrumentChoice, string>> = {
  flute: 'Flute',
  oboe: 'Oboe',
  clarinet_in_b_flat: 'Clarinet in B♭',
  alto_saxophone: 'Alto saxophone',
  tenor_saxophone: 'Tenor saxophone',
  horn_in_f: 'Horn in F',
  trumpet_in_b_flat: 'Trumpet in B♭',
  trombone: 'Trombone',
  bassoon: 'Bassoon',
  violin: 'Violin',
  viola: 'Viola',
  cello: 'Cello',
  double_bass: 'Double bass',
}

export function isInstrumentChoice(value: string): value is InstrumentChoice {
  return value in INSTRUMENT_LABELS
}
