import type { Tone } from './playbackTones.ts'

/** Fade in and out, so that tones do not click. */
export const ATTACK_SECONDS = 0.02
export const RELEASE_SECONDS = 0.05

export type TonePlayer = {
  /** Seconds since playing started. */
  elapsedSeconds: () => number
  /** Silence everything; `onEnded` is not called. */
  stop: () => void
}

type ToneRequest = {
  context: AudioContext
  tone: Tone
  output: AudioNode
}

/** Returns the oscillator, which tells when its tone has ended. */
function soundTone({ context, tone, output }: ToneRequest): OscillatorNode {
  const start = context.currentTime + tone.startSeconds
  const end = start + tone.lengthSeconds
  const oscillator = context.createOscillator()
  oscillator.type = 'triangle'
  oscillator.frequency.value = tone.frequencyHertz
  const volume = context.createGain()
  volume.gain.setValueAtTime(0, start)
  volume.gain.linearRampToValueAtTime(tone.gain, start + ATTACK_SECONDS)
  volume.gain.setValueAtTime(tone.gain, Math.max(start + ATTACK_SECONDS, end - RELEASE_SECONDS))
  volume.gain.linearRampToValueAtTime(0, end)
  oscillator.connect(volume).connect(output)
  oscillator.start(start)
  oscillator.stop(end)
  return oscillator
}

/**
 * Sound `tones`, which must not be empty, and call `onEnded` after the last one. Call it
 * from a click or key press: browsers allow sound only then. Where the tones are only known
 * later, create the `context` during the click and hand it over.
 */
export function playTones({
  tones,
  onEnded,
  context = new AudioContext(),
}: {
  tones: readonly Tone[]
  onEnded: () => void
  context?: AudioContext
}): TonePlayer {
  const startedAt = context.currentTime
  // Chords can add up to more than full volume; the compressor keeps them from distorting.
  const output = context.createDynamicsCompressor()
  output.connect(context.destination)
  const soundedTones = tones.map((tone) => ({
    oscillator: soundTone({ context, tone, output }),
    endSeconds: tone.startSeconds + tone.lengthSeconds,
  }))
  const lastToEnd = soundedTones.reduce((latest, sounded) =>
    sounded.endSeconds > latest.endSeconds ? sounded : latest,
  )
  let isStopped = false
  function stop(): void {
    if (!isStopped) {
      isStopped = true
      void context.close()
    }
  }
  lastToEnd.oscillator.addEventListener('ended', () => {
    if (!isStopped) {
      stop()
      onEnded()
    }
  })
  return { elapsedSeconds: () => context.currentTime - startedAt, stop }
}
