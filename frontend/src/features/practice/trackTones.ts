import type { Playback } from '../../api/playback.ts'
import {
  lineKey,
  quarterNotesPerSecond,
  type Tone,
  tonesOfPlayback,
} from '../listen/playbackTones.ts'

/** The picked voice in front of quiet others, or the picked voice on its own. */
export type TrackMix = 'loud' | 'alone'

export type TrackChoice = {
  mix: TrackMix
  speedPercent: number
  hasCountIn: boolean
}

const CLICK_SECONDS = 0.05
const CLICK_HERTZ = 1500
const CLICK_GAIN = 0.5

/** One click for every quarter note of a first bar, at the tempo of the track. */
function countInClicks({ playback, speedPercent }: { playback: Playback; speedPercent: number }): {
  clicks: Tone[]
  seconds: number
} {
  const secondsPerQuarter = 1 / quarterNotesPerSecond({ playback, speedPercent })
  const quartersInTheBar = playback.measures[0]?.length ?? 0
  const clicks: Tone[] = []
  for (let quarter = 0; quarter < quartersInTheBar; quarter += 1) {
    clicks.push({
      startSeconds: quarter * secondsPerQuarter,
      lengthSeconds: CLICK_SECONDS,
      frequencyHertz: CLICK_HERTZ,
      gain: CLICK_GAIN,
    })
  }
  return { clicks, seconds: quartersInTheBar * secondsPerQuarter }
}

function playbackOfMix({
  playback,
  pickedLineKey,
  mix,
}: {
  playback: Playback
  pickedLineKey: string
  mix: TrackMix
}): Playback {
  if (mix === 'loud') {
    return playback
  }
  return { ...playback, lines: playback.lines.filter((line) => lineKey(line) === pickedLineKey) }
}

/** Everything heard on the practice track of one voice, the count-in first. */
export function tonesOfTrack({
  playback,
  pickedLineKey,
  choice,
}: {
  playback: Playback
  pickedLineKey: string
  choice: TrackChoice
}): Tone[] {
  const { speedPercent, mix, hasCountIn } = choice
  const music = tonesOfPlayback({
    playback: playbackOfMix({ playback, pickedLineKey, mix }),
    choice: { speedPercent, loudLineKey: pickedLineKey },
    stretch: { fromQuarter: 0, untilQuarter: null },
  })
  if (!hasCountIn) {
    return music
  }
  const countIn = countInClicks({ playback, speedPercent })
  const delayedMusic = music.map((tone) => ({
    ...tone,
    startSeconds: tone.startSeconds + countIn.seconds,
  }))
  return [...countIn.clicks, ...delayedMusic]
}
