import type { MouseEvent } from 'react'

import type { SpannerKind } from '../../api/noteSigns.ts'
import styles from './NoteBox.module.css'
import type { SpannerAction } from './noteQueueTypes.ts'
import { SPANNER_KINDS } from './useSpanners.ts'

const NAMES: Readonly<Record<SpannerKind, string>> = {
  slur: 'Slur (S)',
  crescendo: 'Crescendo (<)',
  diminuendo: 'Diminuendo (>)',
}

type SpannerButtonsProps = {
  /** The kinds that start at the note. */
  chosen: readonly SpannerKind[]
  onAction: (action: SpannerAction['action']) => void
}

/** Slurs and hairpins from the note; a pressed button is one that starts there. */
export function SpannerButtons({ chosen, onAction }: SpannerButtonsProps) {
  function act(event: MouseEvent<HTMLButtonElement>, action: SpannerAction['action']): void {
    // A focused button would keep Enter to itself instead of the note.
    event.currentTarget.blur()
    onAction(action)
  }

  return (
    <div role="group" aria-label="Slurs and hairpins" className={styles.marks}>
      {SPANNER_KINDS.map((kind) => (
        <button
          key={kind}
          type="button"
          className={styles.mark}
          aria-pressed={chosen.includes(kind)}
          onClick={(event) => act(event, kind)}
        >
          {NAMES[kind]}
        </button>
      ))}
      {chosen.length > 0 && (
        <>
          <button type="button" className={styles.mark} onClick={(e) => act(e, 'shorter')}>
            Shorter
          </button>
          <button type="button" className={styles.mark} onClick={(e) => act(e, 'longer')}>
            Longer
          </button>
        </>
      )}
    </div>
  )
}
