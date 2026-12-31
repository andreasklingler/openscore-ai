import type { Playback } from '../../api/playback.ts'
import type { NamedLine } from '../listen/playbackTones.ts'
import { mp3OfSamples } from './mp3.ts'
import { SAMPLES_PER_SECOND, samplesOfTones } from './synthesis.ts'
import { type TrackChoice, tonesOfTrack } from './trackTones.ts'
import { type ZippedFile, zipOfFiles } from './zip.ts'

/** A voice's name as a file name, numbered so that the tracks keep the order of the score. */
export function trackFileName({ name, position }: { name: string; position: number }): string {
  const safeName = name.replaceAll(/[\\/:*?"<>|]/g, ' ').trim()
  return `${String(position).padStart(2, '0')} ${safeName}.mp3`
}

export type TrackRequest = {
  playback: Playback
  voices: readonly NamedLine[]
  choice: TrackChoice
}

/** One MP3 for each voice, all in one ZIP; `onTrackDone` hears how many are ready. */
export function makePracticeTracks({
  request,
  onTrackDone,
}: {
  request: TrackRequest
  onTrackDone: (doneCount: number) => void
}): Blob {
  const { playback, voices, choice } = request
  const files: ZippedFile[] = []
  for (const [index, voice] of voices.entries()) {
    const tones = tonesOfTrack({ playback, pickedLineKey: voice.key, choice })
    const samples = samplesOfTones(tones)
    const content = mp3OfSamples({ samples, samplesPerSecond: SAMPLES_PER_SECOND })
    files.push({ name: trackFileName({ name: voice.name, position: index + 1 }), content })
    onTrackDone(files.length)
  }
  return zipOfFiles(files)
}
