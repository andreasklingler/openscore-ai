/* Makes the tracks off the page's thread, so that the app stays usable meanwhile. */
import { makePracticeTracks, type TrackRequest } from './practiceTracks.ts'

/** What the worker says: how many tracks are ready, and at last the ZIP with all of them. */
export type TrackWorkerMessage =
  { kind: 'progress'; doneCount: number } | { kind: 'done'; archive: Blob }

addEventListener('message', (event: MessageEvent<TrackRequest>) => {
  const archive = makePracticeTracks({
    request: event.data,
    onTrackDone: (doneCount) => {
      postMessage({ kind: 'progress', doneCount } satisfies TrackWorkerMessage)
    },
  })
  postMessage({ kind: 'done', archive } satisfies TrackWorkerMessage)
})
