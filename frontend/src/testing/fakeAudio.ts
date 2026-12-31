import { vi } from 'vitest'

export type FakeTone = {
  frequencyHertz: number
  startSeconds: number
  endSeconds: number
}

export type FakeAudio = {
  /** Every tone sounded, in the order it was scheduled. */
  tones: FakeTone[]
  closedContextCount: number
  /** Move the clock of the audio context on. */
  advanceSeconds: (seconds: number) => void
  /** Let every scheduled tone finish. */
  endTones: () => void
}

/** Replace `AudioContext`, which the test environment does not have, with one that records. */
export function stubAudioContext(): FakeAudio {
  let currentTime = 0
  const endListeners: (() => void)[] = []
  const fakeAudio: FakeAudio = {
    tones: [],
    closedContextCount: 0,
    advanceSeconds: (seconds) => {
      currentTime += seconds
    },
    endTones: () => {
      for (const listener of endListeners.splice(0)) {
        listener()
      }
    },
  }

  function createOscillator() {
    const tone: FakeTone = { frequencyHertz: 0, startSeconds: 0, endSeconds: 0 }
    fakeAudio.tones.push(tone)
    return {
      type: 'sine',
      frequency: {
        set value(frequencyHertz: number) {
          tone.frequencyHertz = frequencyHertz
        },
      },
      connect: <Node>(node: Node) => node,
      start: (time: number) => {
        tone.startSeconds = time
      },
      stop: (time: number) => {
        tone.endSeconds = time
      },
      addEventListener: (_name: 'ended', listener: () => void) => {
        endListeners.push(listener)
      },
    }
  }

  class FakeAudioContext {
    destination = {}

    get currentTime() {
      return currentTime
    }

    createOscillator = createOscillator

    createDynamicsCompressor = () => ({ connect: <Node>(node: Node) => node })

    createGain = () => ({
      gain: { setValueAtTime: vi.fn(), linearRampToValueAtTime: vi.fn() },
      connect: <Node>(node: Node) => node,
    })

    close = async () => {
      fakeAudio.closedContextCount += 1
    }
  }

  vi.stubGlobal('AudioContext', FakeAudioContext)
  return fakeAudio
}
