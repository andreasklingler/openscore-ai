import { type FormEvent, useId, useState } from 'react'

import type { WriterOverview } from '../../api/writer.ts'
import { Button } from '../../components/Button.tsx'
import styles from './WriterForm.module.css'

// As long as the server stores a name.
const WRITER_NAME_MAX_LENGTH = 100

type WriterFormProps = {
  overview: WriterOverview
  isSaving: boolean
  onSave: (change: { writer: string; checksHabits: boolean }) => void
}

/** The name field, the writer's habits and the switch for checking them. */
export function WriterForm({ overview, isSaving, onSave }: WriterFormProps) {
  const storedName = overview.writer ?? ''
  const [name, setName] = useState(storedName)
  const namesId = useId()

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    onSave({ writer: name, checksHabits: overview.checks_habits })
  }

  return (
    <form className={styles.form} onSubmit={handleSubmit}>
      <label className={styles.field}>
        Whose handwriting is this?
        <input
          className={styles.input}
          list={namesId}
          maxLength={WRITER_NAME_MAX_LENGTH}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
      </label>
      <datalist id={namesId}>
        {overview.known_writers.map((knownName) => (
          <option key={knownName} value={knownName} />
        ))}
      </datalist>
      {name.trim() !== storedName && (
        <Button type="submit" variant="secondary" disabled={isSaving}>
          Save name
        </Button>
      )}
      {overview.habits.length > 0 && (
        <>
          <ul className={styles.habits}>
            {overview.habits.map((habit) => (
              <li key={habit}>{habit}</li>
            ))}
          </ul>
          <label className={styles.switch}>
            <input
              type="checkbox"
              checked={overview.checks_habits}
              disabled={isSaving}
              onChange={(event) =>
                onSave({ writer: storedName, checksHabits: event.target.checked })
              }
            />
            Show notes that fit these and cannot be measured
          </label>
        </>
      )}
    </form>
  )
}
