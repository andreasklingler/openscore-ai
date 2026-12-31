import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'

import { fetchPlayback } from '../../api/playback.ts'
import { namedLines } from '../listen/playbackTones.ts'
import type { TrackRequest } from './practiceTracks.ts'
import type { TrackChoice } from './trackTones.ts'
import type { TrackWorkerMessage } from './trackWorker.ts'

const ARCHIVE_NAME = 'practice-tracks.zip'

/** What the user ticked and set. */
export type TrackSelection = {
  voiceKeys: readonly string[]
  choice: TrackChoice
}

/** Hand the browser a file to save, as a click on a download link would. */
function saveFile({ file, name }: { file: Blob; name: string }): void {
  const url = URL.createObjectURL(file)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  URL.revokeObjectURL(url)
}

type WorkerAnswer = {
  message: TrackWorkerMessage
  onTrackDone: (doneCount: number) => void
  onArchive: (archive: Blob) => void
}

function handleWorkerMessage({ message, onTrackDone, onArchive }: WorkerAnswer): void {
  if (message.kind === 'progress') {
    onTrackDone(message.doneCount)
    return
  }
  onArchive(message.archive)
}

function makeInWorker({
  request,
  onTrackDone,
}: {
  request: TrackRequest
  onTrackDone: (doneCount: number) => void
}): Promise<Blob> {
  const worker = new Worker(new URL('./trackWorker.ts', import.meta.url), { type: 'module' })
  const archive = new Promise<Blob>((resolve, reject) => {
    worker.addEventListener('message', (event: MessageEvent<TrackWorkerMessage>) => {
      handleWorkerMessage({ message: event.data, onTrackDone, onArchive: resolve })
    })
    worker.addEventListener('error', () => reject(new Error('The tracks could not be made.')))
    worker.postMessage(request)
  })
  return archive.finally(() => worker.terminate())
}

/** Make the tracks in the background and save them when they are all there. */
export function usePracticeTracks({ jobId, semitones }: { jobId: string; semitones: number }) {
  const [doneCount, setDoneCount] = useState(0)
  const mutation = useMutation({
    // The score as it is at the click, so that an edit made just before is in the tracks.
    mutationFn: async (selection: TrackSelection) => {
      setDoneCount(0)
      const playback = await fetchPlayback(jobId, semitones)
      const voices = namedLines(playback).filter((voice) => selection.voiceKeys.includes(voice.key))
      const request = { playback, voices, choice: selection.choice }
      return makeInWorker({ request, onTrackDone: setDoneCount })
    },
    onSuccess: (archive) => saveFile({ file: archive, name: ARCHIVE_NAME }),
  })
  const { mutate: make, isPending: isMaking, isError: hasFailed, variables } = mutation
  // Of the running request, so that ticking meanwhile does not change the count.
  const trackCount = variables?.voiceKeys.length ?? 0
  return { make, isMaking, hasFailed, doneCount, trackCount }
}
