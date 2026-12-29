import { type MouseEvent, useEffect, useEffectEvent } from 'react'

import { usePartSheets } from '../partSheets/usePartSheets.ts'
import type { BarSelection } from '../review/barSelection.ts'
import styles from './ReviewWorkspace.module.css'

type SelectionBarProps = {
  jobId: string
  selection: BarSelection
  /** The voices the selection is limited to; empty for all of them. */
  partIds: readonly string[]
  onChangePartIds: (partIds: readonly string[]) => void
  onClear: () => void
}

function describeBars({ firstBar, lastBar }: BarSelection): string {
  return firstBar === lastBar ? `Bar ${firstBar + 1}` : `Bars ${firstBar + 1}–${lastBar + 1}`
}

/** What is selected, at the bottom of the score, with the part names to limit it to voices. */
export function SelectionBar({
  jobId,
  selection,
  partIds,
  onChangePartIds,
  onClear,
}: SelectionBarProps) {
  const parts = usePartSheets(jobId).data?.score_parts ?? []
  const clearOnEscape = useEffectEvent((event: KeyboardEvent) => {
    if (event.key === 'Escape') {
      onClear()
    }
  })
  useEffect(() => {
    window.addEventListener('keydown', clearOnEscape)
    return () => window.removeEventListener('keydown', clearOnEscape)
  }, [])

  /** A click limits to one part; Ctrl-click (Cmd on a Mac) adds or takes away one. */
  function choosePart({ partId, event }: { partId: string; event: MouseEvent }): void {
    const isAdding = event.ctrlKey || event.metaKey
    if (!isAdding) {
      onChangePartIds([partId])
      return
    }
    const isChosen = partIds.includes(partId)
    onChangePartIds(isChosen ? partIds.filter((id) => id !== partId) : [...partIds, partId])
  }

  return (
    <section className={styles.selectionBar} aria-label="Selection">
      <strong>{describeBars(selection)}</strong>
      <span>{partIds.length === 0 ? 'all voices' : 'only'}</span>
      {parts.map((part) => (
        <button
          key={part.part_id}
          type="button"
          className={styles.partChip}
          aria-pressed={partIds.includes(part.part_id)}
          onClick={(event) => choosePart({ partId: part.part_id, event })}
        >
          {part.name}
        </button>
      ))}
      <button type="button" className={styles.partChip} onClick={onClear}>
        Clear
      </button>
    </section>
  )
}
