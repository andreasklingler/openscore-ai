import type { Articulation } from '../../api/noteShapes.ts'
import { ARTICULATION_NAMES, ARTICULATIONS } from '../../lib/articulationText.ts'
import styles from './NoteBox.module.css'

type ArticulationButtonsProps = {
  chosen: readonly Articulation[]
  /** A rest takes only a fermata. */
  isRest: boolean
  onToggle: (articulation: Articulation) => void
}

/** The marks on a note; a pressed button is a mark it has. */
export function ArticulationButtons({ chosen, isRest, onToggle }: ArticulationButtonsProps) {
  const offered = ARTICULATIONS.filter((articulation) => !isRest || articulation === 'fermata')
  return (
    <div role="group" aria-label="Marks on the note" className={styles.marks}>
      {offered.map((articulation) => (
        <button
          key={articulation}
          type="button"
          className={styles.mark}
          aria-pressed={chosen.includes(articulation)}
          onClick={(event) => {
            // A focused button would keep Enter to itself instead of the note.
            event.currentTarget.blur()
            onToggle(articulation)
          }}
        >
          {ARTICULATION_NAMES[articulation]}
        </button>
      ))}
    </div>
  )
}
