import type { PieceResponse } from '../../api/apiClient.ts'
import { INSTRUMENT_LABELS } from '../../lib/instrumentLabels.ts'

const VOICE_INITIALS: Record<PieceResponse['voice_types'][number], string> = {
  soprano: 'S',
  alto: 'A',
  tenor: 'T',
  bass: 'B',
}

/** The choir voices as musicians write them, e.g. `SATB`; empty without voices. */
export function describeChoir(piece: PieceResponse): string {
  return piece.voice_types.map((voiceType) => VOICE_INITIALS[voiceType]).join('')
}

/** The names of the instruments, e.g. `Organ`. */
export function instrumentNames(piece: PieceResponse): string[] {
  return piece.instruments.map((instrument) => INSTRUMENT_LABELS[instrument])
}

/** Who performs the piece, after the composer, e.g. `Bruckner · SATB, organ`. */
export function describeComposerAndVoices(piece: PieceResponse): string {
  const choir = describeChoir(piece)
  const performers = [choir, ...instrumentNames(piece).map((name) => name.toLowerCase())]
  const performerText = performers.filter((performer) => performer !== '').join(', ')
  return [piece.composer, performerText].filter(Boolean).join(' · ')
}
