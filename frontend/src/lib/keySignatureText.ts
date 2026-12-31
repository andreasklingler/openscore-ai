/** The most sharps or flats a key signature has. */
export const MAXIMUM_ACCIDENTALS = 7

/** `2 sharps`, `1 flat` or `no sharps or flats`. */
export function keySignatureText(fifths: number): string {
  if (fifths === 0) {
    return 'no sharps or flats'
  }
  const count = Math.abs(fifths)
  const sign = fifths > 0 ? 'sharp' : 'flat'
  return `${count} ${sign}${count === 1 ? '' : 's'}`
}
