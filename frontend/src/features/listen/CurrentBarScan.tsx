import { ScanCutOut } from '../review/ScanCutOut.tsx'
import { useNotePlaces } from '../review/useReviewData.ts'
import { elementIdsOfMeasure } from './playbackPosition.ts'
import type { Player } from './playerContext.ts'
import styles from './PlayerBar.module.css'

/** The scan of the measure being played, as far as the sheet has it. */
export function CurrentBarScan({ player }: { player: Player }) {
  const { jobId, scoreVersion, aiRevision, playback, choice } = player
  const notePlacesQuery = useNotePlaces({ jobId, scoreVersion, aiRevision })
  if (playback === undefined) {
    return null
  }
  const elementIds = elementIdsOfMeasure({
    playback,
    measureIndex: player.measureIndex ?? 0,
    pickedLineKey: choice.loudLineKey,
  })
  const places = notePlacesQuery.data ?? []
  const [place] = elementIds.flatMap(
    (elementId) => places.find((notePlace) => notePlace.element_id === elementId) ?? [],
  )
  if (place === undefined) {
    return <p className={styles.problem}>No scan of this bar to show.</p>
  }
  return <ScanCutOut key={place.page_number} jobId={jobId} place={place} isNoteMarked={false} />
}
