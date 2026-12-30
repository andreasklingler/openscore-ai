import type { Tone } from './playbackTones.ts'

/** Fade in and out, so that tones do not click. */
const ATTACK_SECONDS = 0.02
const RELEASE_SECONDS = 0.05

export type TonePlayer = {
  /** Seconds since playing started. */
  elapsedSeconds: () => number
  /** Silence everything; `onEnded` is not called. */
  stop: () => void
}

function soundTone({ context, tone }: { context: AudioContext; tone: Tone }): OscillatorNode {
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
  oscillator.connect(volume).connect(context.destination)
  oscillator.start(start)
  oscillator.stop(end)
  return oscillator
}

/**
 * Sound `tones`, which must not be empty, and call `onEnded` after the last one. Call it
 * from a click or key press: browsers allow sound only then.
 */
export function playTones({
  tones,
  onEnded,
}: {
  tones: readonly Tone[]
  onEnded: () => void
}): TonePlayer {
  const context = new AudioContext()
  const startedAt = context.currentTime
  let lastOscillator: OscillatorNode | null = null
  let lastEndSeconds = 0
  for (const tone of tones) {
    const oscillator = soundTone({ context, tone })
    const endSeconds = tone.startSeconds + tone.lengthSeconds
    if (endSeconds > lastEndSeconds) {
      lastOscillator = oscillator
      lastEndSeconds = endSeconds
    }
  }
  let isStopped = false
  function stop(): void {
    if (!isStopped) {
      isStopped = true
      void context.close()
    }
  }
  lastOscillator?.addEventListener('ended', () => {
    if (!isStopped) {
      stop()
      onEnded()
    }
  })
  return { elapsedSeconds: () => context.currentTime - startedAt, stop }
}
