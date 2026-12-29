import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { type BarChange, fetchHistory, type HistoryEntry } from '../../api/review.ts'
import { historyQueryKey } from '../../lib/queryKeys.ts'
import styles from './HistoryList.module.css'
import { describeAuthor, describeBar, describeNotes } from './historyText.ts'
import { usePutBack } from './usePutBack.ts'

type HistoryListProps = {
  jobId: string
  scoreVersion: number
  /** Whether the score can be changed now. */
  canChange: boolean
  prepareChange: () => Promise<number>
}

const TIME_FORMAT = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

/** A bar that one side of the change does not have cannot be put back. */
function isBarInBoth(change: BarChange): boolean {
  return change.before.length > 0 && change.after.length > 0
}

/** The changes of the score, loaded only once the list is opened. */
export function HistoryList(props: HistoryListProps) {
  const [isOpen, setIsOpen] = useState(false)
  return (
    <details className={styles.history} onToggle={(event) => setIsOpen(event.currentTarget.open)}>
      <summary className={styles.heading}>History</summary>
      {isOpen && <HistoryEntries {...props} />}
    </details>
  )
}

function HistoryEntries({ jobId, scoreVersion, canChange, prepareChange }: HistoryListProps) {
  const putBack = usePutBack({ jobId, prepareChange })
  const historyQuery = useQuery({
    queryKey: historyQueryKey({ jobId, scoreVersion }),
    queryFn: () => fetchHistory(jobId),
    placeholderData: keepPreviousData,
  })
  if (historyQuery.isError) {
    return (
      <p role="alert">
        The history could not be loaded.{' '}
        <button type="button" onClick={() => void historyQuery.refetch()}>
          Retry
        </button>
      </p>
    )
  }
  if (historyQuery.data === undefined) {
    return <p>Loading…</p>
  }
  if (historyQuery.data.length === 0) {
    return <p>No changes yet.</p>
  }
  return (
    <>
      {putBack.errorMessage !== null && <p role="alert">{putBack.errorMessage}</p>}
      <ol className={styles.entries}>
        {historyQuery.data.map((entry) => (
          <HistoryItem
            key={entry.version}
            entry={entry}
            isPutBackDisabled={!canChange || putBack.isPending}
            onPutBack={(voiceId) =>
              putBack.putBack({
                voiceId,
                changedInVersion: entry.version,
                // What the app changes holds only for the version it was listed on.
                listedOnVersion: entry.author === 'automatic' ? entry.version - 1 : null,
              })
            }
          />
        ))}
      </ol>
    </>
  )
}

type HistoryItemProps = {
  entry: HistoryEntry
  isPutBackDisabled: boolean
  onPutBack: (voiceId: string) => void
}

function HistoryItem({ entry, isPutBackDisabled, onPutBack }: HistoryItemProps) {
  return (
    <li className={styles.entry}>
      <strong>{describeAuthor(entry.author)}</strong>{' '}
      {/* What the app changes while showing the score has no moment of its own. */}
      {entry.made_at !== null && (
        <time dateTime={entry.made_at}>{TIME_FORMAT.format(new Date(entry.made_at))}</time>
      )}
      {entry.changes.map((change, index) => (
        // Bar names can repeat, e.g. an unnumbered pickup bar; the list never reorders.
        <dl key={index}>
          <dt>{describeBar(change)}</dt>
          <dd>Before: {describeNotes(change.before)}</dd>
          <dd>After: {describeNotes(change.after)}</dd>
          {isBarInBoth(change) && (
            <dd>
              <button
                type="button"
                aria-label={`Put back ${describeBar(change)}`}
                disabled={isPutBackDisabled}
                onClick={() => onPutBack(change.voice_id)}
              >
                Put back
              </button>
            </dd>
          )}
        </dl>
      ))}
    </li>
  )
}
