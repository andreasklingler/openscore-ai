import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'

import type { TrackRequest } from './practiceTracks.ts'
import type { TrackWorkerMessage } from './trackWorker.ts'

const ARCHIVE_NAME = 'practice-tracks.zip'

/** Hand the browser a file to save, as a click on a download link would. */
function saveFile({ file, name }: { file: Blob; name: string }): void {
  const url = URL.createObjectURL(file)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  URL.revokeObjectURL(url)
}

function makeInWorker({
  request,
  onTrackDone,
}: {
  request: TrackRequest
  onTrackDone: (doneCount: number) => void
}): Promise<Blob> {
  const worker = new Worker(new URL('./trackWorker.ts', import.meta.url), { type: 'module' })
  return new Promise<Blob>((resolve, reject) => {
    worker.addEventListener('message', (event: MessageEvent<TrackWorkerMessage>) => {
      if (event.data.kind === 'progress') {
        onTrackDone(event.data.doneCount)
        return
      }
      resolve(event.data.archive)
      worker.terminate()
    })
    worker.addEventListener('error', () => {
      reject(new Error('The tracks could not be made.'))
      worker.terminate()
    })
    worker.postMessage(request)
  })
}

/** Make the tracks in the background and save them when they are all there. */
export function usePracticeTracks() {
  const [doneCount, setDoneCount] = useState(0)
  const mutation = useMutation({
    mutationFn: (request: TrackRequest) => {
      setDoneCount(0)
      return makeInWorker({ request, onTrackDone: setDoneCount })
    },
    onSuccess: (archive) => saveFile({ file: archive, name: ARCHIVE_NAME }),
  })
  const { mutate: make, isPending: isMaking, isError: hasFailed } = mutation
  return { make, isMaking, hasFailed, doneCount }
}
