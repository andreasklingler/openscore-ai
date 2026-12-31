import { useQuery } from '@tanstack/react-query'

import { fetchPlayback } from '../../api/playback.ts'
import { Notice } from '../../components/Notice.tsx'
import { practiceVoicesQueryKey } from '../../lib/queryKeys.ts'
import { namedLines } from '../listen/playbackTones.ts'
import { TrackChoices } from './TrackChoices.tsx'

/** One MP3 for every voice of a piece, for rehearsing at home. */
export function PracticeTracksForm({ jobId, semitones }: { jobId: string; semitones: number }) {
  // For the list of voices; the tracks fetch the score again at the click.
  const playbackQuery = useQuery({
    queryKey: practiceVoicesQueryKey(jobId),
    queryFn: () => fetchPlayback(jobId),
  })
  if (playbackQuery.isError) {
    return (
      <Notice tone="error" role="alert">
        The sound could not be loaded: {playbackQuery.error.message}
      </Notice>
    )
  }
  if (playbackQuery.data === undefined) {
    return <p>Loading the voices…</p>
  }
  return (
    <TrackChoices jobId={jobId} semitones={semitones} voices={namedLines(playbackQuery.data)} />
  )
}
