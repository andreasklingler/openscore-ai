import { useEffect, useState } from 'react'

import type { JobResponse } from '../../api/apiClient.ts'
import { Notice } from '../../components/Notice.tsx'
import { JobList } from '../jobs/JobList.tsx'
import { useJobs } from '../jobs/useJobs.ts'
import { usePiecePlayer } from '../listen/usePiecePlayer.ts'
import { filtersOfEntry, matchesSearch, type LibraryEntry } from './pieceFilter.ts'
import { PieceFilters } from './PieceFilters.tsx'
import { PieceHeading } from './PieceHeading.tsx'
import { isPlayable } from './isPlayable.ts'
import { usePieces } from './usePieces.ts'
import styles from './Library.module.css'

const LOAD_FAILURE_MESSAGE = 'Titles and tags could not be loaded.'

/** Every piece, found by a search and filters. */
export function Library() {
  const [search, setSearch] = useState('')
  const [toggledFilters, setToggledFilters] = useState<ReadonlySet<string>>(new Set())
  const jobs = useJobs().data ?? []
  const { pieceByJobId, hasLoadFailed } = usePieces(jobs)
  const player = usePiecePlayer()

  function entryOfJob(job: JobResponse): LibraryEntry {
    return { job, piece: pieceByJobId.get(job.id) }
  }

  const filters = [...new Set(jobs.flatMap((job) => filtersOfEntry(entryOfJob(job))))]
  // A filter whose last piece changed has no button any more, so it must not filter.
  const chosenFilters = new Set(filters.filter((filter) => toggledFilters.has(filter)))

  function isShown(job: JobResponse): boolean {
    const entry = entryOfJob(job)
    const filtersOfJob = filtersOfEntry(entry)
    const passesFilters = [...chosenFilters].every((filter) => filtersOfJob.includes(filter))
    return passesFilters && matchesSearch(entry, search)
  }

  function hasStopButton(job: JobResponse): boolean {
    const hasHeading = pieceByJobId.has(job.id)
    const isOnScreen = hasHeading && isShown(job)
    return isPlayable(job) && isOnScreen
  }

  // A piece is stopped on its card, so it falls silent once no card can do that any more.
  const isStoppable = jobs.some((job) => job.id === player.playingJobId && hasStopButton(job))
  const isUnstoppable = player.playingJobId !== null && !isStoppable
  const { stop } = player
  useEffect(() => {
    if (isUnstoppable) {
      stop()
    }
  }, [isUnstoppable, stop])

  function toggleFilter(filter: string): void {
    const nextFilters = new Set(chosenFilters)
    if (nextFilters.has(filter)) {
      nextFilters.delete(filter)
    } else {
      nextFilters.add(filter)
    }
    setToggledFilters(nextFilters)
  }

  function renderHeading(job: JobResponse) {
    const piece = pieceByJobId.get(job.id)
    if (piece === undefined) {
      return undefined
    }
    const listening = {
      isPlaying: player.playingJobId === job.id,
      hasFailed: player.failedJobId === job.id,
      playOrStop: () => player.playOrStop(job.id),
    }
    return <PieceHeading job={job} piece={piece} listening={listening} />
  }

  return (
    <div className={styles.library}>
      {jobs.length > 0 && (
        <PieceFilters
          search={search}
          onSearchChange={setSearch}
          filters={filters}
          chosenFilters={chosenFilters}
          onFilterToggle={toggleFilter}
        />
      )}
      {hasLoadFailed && (
        <Notice tone="error" role="alert">
          {LOAD_FAILURE_MESSAGE}
        </Notice>
      )}
      <JobList selectJobs={(allJobs) => allJobs.filter(isShown)} renderHeading={renderHeading} />
    </div>
  )
}
