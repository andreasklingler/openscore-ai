import type { NotePlace } from '../../api/review.ts'
import { ScanCutOut } from '../review/ScanCutOut.tsx'
import { useNotePlaces } from '../review/useReviewData.ts'
import { elementIdsOfMeasure } from './playbackPosition.ts'
import type { Player } from './playerContext.ts'
import styles from './PlayerBar.module.css'

const LOADING = 'Loading the scan…'
const NOT_LOADED = 'The scan could not be loaded.'

/** The place of the first of the elements that the sheet has one for. */
function firstPlaceOf({
  elementIds,
  places,
}: {
  elementIds: readonly string[]
  places: readonly NotePlace[]
}): NotePlace | null {
  for (const elementId of elementIds) {
    const place = places.find((notePlace) => notePlace.element_id === elementId)
    if (place !== undefined) {
      return place
    }
  }
  return null
}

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
  if (notePlacesQuery.data === undefined) {
    return <p className={styles.problem}>{notePlacesQuery.isError ? NOT_LOADED : LOADING}</p>
  }
  const place = firstPlaceOf({ elementIds, places: notePlacesQuery.data })
  if (place === null) {
    return <p className={styles.problem}>No scan of this bar to show.</p>
  }
  return (
    <ScanCutOut
      key={place.page_number}
      jobId={jobId}
      place={place}
      markedBox={null}
      description={`The bar on page ${place.page_number} of the uploaded sheet`}
    />
  )
}
