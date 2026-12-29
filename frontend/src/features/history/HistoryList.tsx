import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { fetchHistory, type HistoryEntry } from '../../api/review.ts'
import { historyQueryKey } from '../../lib/queryKeys.ts'
import styles from './HistoryList.module.css'
import { describeAuthor, describeBar, describeNotes } from './historyText.ts'

type HistoryListProps = {
  jobId: string
  scoreVersion: number
}

const TIME_FORMAT = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

/** The changes of the score, loaded only once the list is opened. */
export function HistoryList({ jobId, scoreVersion }: HistoryListProps) {
  const [isOpen, setIsOpen] = useState(false)
  return (
    <details className={styles.history} onToggle={(event) => setIsOpen(event.currentTarget.open)}>
      <summary className={styles.heading}>History</summary>
      {isOpen && <HistoryEntries jobId={jobId} scoreVersion={scoreVersion} />}
    </details>
  )
}

function HistoryEntries({ jobId, scoreVersion }: HistoryListProps) {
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
    <ol className={styles.entries}>
      {historyQuery.data.map((entry) => (
        <HistoryItem key={entry.version} entry={entry} />
      ))}
    </ol>
  )
}

function HistoryItem({ entry }: { entry: HistoryEntry }) {
  return (
    <li className={styles.entry}>
      <strong>{describeAuthor(entry.author)}</strong>{' '}
      <time dateTime={entry.made_at}>{TIME_FORMAT.format(new Date(entry.made_at))}</time>
      {entry.changes.map((change, index) => (
        // Bar names can repeat, e.g. an unnumbered pickup bar; the list never reorders.
        <dl key={index}>
          <dt>{describeBar(change)}</dt>
          <dd>Before: {describeNotes(change.before)}</dd>
          <dd>After: {describeNotes(change.after)}</dd>
        </dl>
      ))}
    </li>
  )
}
