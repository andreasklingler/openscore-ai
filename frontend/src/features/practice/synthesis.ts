import type { Tone } from '../listen/playbackTones.ts'

/*
 * The sound of the tracks, computed sample by sample: the same soft triangle wave as the
 * player. The browser's own offline rendering took half a minute for one track.
 */

export const SAMPLES_PER_SECOND = 44100
/** So that the last note is not cut off. */
const SILENCE_AT_THE_END_SECONDS = 0.5
/** Fade in and out, so that tones do not click. */
const ATTACK_SECONDS = 0.02
const RELEASE_SECONDS = 0.05

/** A triangle wave between -1 and 1 that starts at 0; `cycles` counts its periods. */
function triangleWave(cycles: number): number {
  const shifted = cycles + 0.25
  return 1 - 4 * Math.abs(shifted - Math.floor(shifted) - 0.5)
}

function addTone({ samples, tone }: { samples: Float32Array; tone: Tone }): void {
  const first = Math.round(tone.startSeconds * SAMPLES_PER_SECOND)
  const count = Math.round(tone.lengthSeconds * SAMPLES_PER_SECOND)
  for (let index = 0; index < count; index += 1) {
    const seconds = index / SAMPLES_PER_SECOND
    const fadeIn = seconds / ATTACK_SECONDS
    const fadeOut = (tone.lengthSeconds - seconds) / RELEASE_SECONDS
    const volume = tone.gain * Math.min(1, fadeIn, fadeOut)
    const position = first + index
    samples[position] =
      (samples[position] ?? 0) + volume * triangleWave(seconds * tone.frequencyHertz)
  }
}

/** Turn the whole track down if chords add up to more than full volume. */
function keepWithinFullVolume(samples: Float32Array): void {
  let loudest = 1
  for (const sample of samples) {
    loudest = Math.max(loudest, Math.abs(sample))
  }
  for (let index = 0; index < samples.length; index += 1) {
    samples[index] = (samples[index] ?? 0) / loudest
  }
}

/** The tones as one channel of sound, with samples from -1 to 1. */
export function samplesOfTones(tones: readonly Tone[]): Float32Array {
  let lastEndSeconds = 0
  for (const tone of tones) {
    lastEndSeconds = Math.max(lastEndSeconds, tone.startSeconds + tone.lengthSeconds)
  }
  const seconds = lastEndSeconds + SILENCE_AT_THE_END_SECONDS
  const samples = new Float32Array(Math.ceil(seconds * SAMPLES_PER_SECOND))
  for (const tone of tones) {
    addTone({ samples, tone })
  }
  keepWithinFullVolume(samples)
  return samples
}
