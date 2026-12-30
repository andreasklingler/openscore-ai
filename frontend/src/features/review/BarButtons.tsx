import type { BarAction } from '../../api/barChanges.ts'
import styles from './NoteBox.module.css'

const BUTTONS: readonly { action: BarAction; label: string }[] = [
  { action: 'insert_before', label: 'Add a bar before' },
  { action: 'insert_after', label: 'Add a bar after' },
  { action: 'remove', label: 'Remove this bar' },
]

/** The note's bar, in every part. */
export function BarButtons({ onChange }: { onChange: (action: BarAction) => void }) {
  return (
    <div role="group" aria-label="Bars" className={styles.marks}>
      {BUTTONS.map(({ action, label }) => (
        <button
          key={action}
          type="button"
          className={styles.mark}
          onClick={(event) => {
            // A focused button would keep Enter to itself.
            event.currentTarget.blur()
            onChange(action)
          }}
        >
          {label}
        </button>
      ))}
    </div>
  )
}
