import { Mp3Encoder } from '@breezystack/lamejs'

const KILOBITS_PER_SECOND = 96
/** The number of samples of one MP3 frame. */
const SAMPLES_PER_FRAME = 1152
const LOUDEST_SAMPLE = 32767

function toWholeNumberSamples(samples: Float32Array): Int16Array {
  return Int16Array.from(samples, (sample) => Math.max(-1, Math.min(1, sample)) * LOUDEST_SAMPLE)
}

/** Sound in one channel, with samples from -1 to 1, as the bytes of an MP3 file. */
export function mp3OfSamples({
  samples,
  samplesPerSecond,
}: {
  samples: Float32Array
  samplesPerSecond: number
}): Uint8Array<ArrayBuffer> {
  const encoder = new Mp3Encoder(1, samplesPerSecond, KILOBITS_PER_SECOND)
  const wholeNumbers = toWholeNumberSamples(samples)
  const pieces: Uint8Array[] = []
  for (let start = 0; start < wholeNumbers.length; start += SAMPLES_PER_FRAME) {
    const frame = wholeNumbers.subarray(start, start + SAMPLES_PER_FRAME)
    pieces.push(encoder.encodeBuffer(frame))
  }
  pieces.push(encoder.flush())
  const bytes = new Uint8Array(pieces.reduce((length, piece) => length + piece.length, 0))
  let offset = 0
  for (const piece of pieces) {
    bytes.set(piece, offset)
    offset += piece.length
  }
  return bytes
}
