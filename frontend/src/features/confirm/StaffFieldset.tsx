import { Button } from '../../components/Button.tsx'
import styles from './ConfirmPage.module.css'
import {
  INSTRUMENT_OPTIONS,
  NO_KIND_OPTION,
  performerKindOfValue,
  performerKindValue,
  VOICE_OPTIONS,
} from './performerKinds.ts'
import {
  defaultNameOfKind,
  MAXIMUM_PERFORMERS,
  type PerformerFields,
  type StaffFields,
} from './readingChoiceForm.ts'

type StaffFieldsetProps = {
  staff: StaffFields
  onChange: (staff: StaffFields) => void
}

type PerformerRowProps = {
  label: string
  performer: PerformerFields
  onChange: (performer: PerformerFields) => void
}

function PerformerRow({ label, performer, onChange }: PerformerRowProps) {
  function changeKind(value: string) {
    const performerKind = performerKindOfValue(value)
    const name = defaultNameOfKind(performerKind) ?? performer.name
    onChange({ name, performerKind })
  }

  return (
    <div className={styles.performer}>
      <label className={styles.field}>
        {label} name
        <input
          type="text"
          value={performer.name}
          maxLength={100}
          onChange={(event) => {
            onChange({ ...performer, name: event.target.value })
          }}
        />
      </label>
      <label className={styles.field}>
        {label} voice or instrument
        <select
          value={performerKindValue(performer.performerKind)}
          onChange={(event) => {
            changeKind(event.target.value)
          }}
        >
          <option value={NO_KIND_OPTION.value}>{NO_KIND_OPTION.label}</option>
          <optgroup label="Voices">
            {VOICE_OPTIONS.map((entry) => (
              <option key={entry.value} value={entry.value}>
                {entry.label}
              </option>
            ))}
          </optgroup>
          <optgroup label="Instruments">
            {INSTRUMENT_OPTIONS.map((entry) => (
              <option key={entry.value} value={entry.value}>
                {entry.label}
              </option>
            ))}
          </optgroup>
        </select>
      </label>
    </div>
  )
}

/** One staff of the sheet's first system: who is on it, and whether it is read. */
export function StaffFieldset({ staff, onChange }: StaffFieldsetProps) {
  const isShared = staff.performers.length === MAXIMUM_PERFORMERS
  const printed = staff.printedLabel === null ? '' : ` (“${staff.printedLabel}”)`

  function changePerformer(changedIndex: number, changed: PerformerFields) {
    const performers = staff.performers.map((performer, index) =>
      index === changedIndex ? changed : performer,
    )
    onChange({ ...staff, performers })
  }

  function addPerformer() {
    const added: PerformerFields = { name: '', performerKind: { kind: 'none' } }
    onChange({ ...staff, performers: [...staff.performers, added] })
  }

  function removeSecondPerformer() {
    onChange({ ...staff, performers: staff.performers.slice(0, 1), isJoined: false })
  }

  return (
    <fieldset className={styles.staff}>
      <legend>
        Staff {staff.staffNumber}
        {printed}
      </legend>
      <label className={styles.check}>
        <input
          type="checkbox"
          checked={staff.isSkipped}
          onChange={(event) => {
            onChange({ ...staff, isSkipped: event.target.checked })
          }}
        />
        Leave this staff out
      </label>
      {!staff.isSkipped && (
        <>
          {staff.performers.map((performer, index) => (
            <PerformerRow
              // The rows are the upper and the lower voice; their place is their identity.
              key={index}
              label={isShared ? (index === 0 ? 'Upper' : 'Lower') : 'Part'}
              performer={performer}
              onChange={(changed) => {
                changePerformer(index, changed)
              }}
            />
          ))}
          {isShared ? (
            <div className={styles.staffActions}>
              <label className={styles.check}>
                <input
                  type="checkbox"
                  checked={staff.isJoined}
                  onChange={(event) => {
                    onChange({ ...staff, isJoined: event.target.checked })
                  }}
                />
                Keep both in one part
              </label>
              <Button variant="secondary" onClick={removeSecondPerformer}>
                Remove lower voice
              </Button>
            </div>
          ) : (
            <div>
              <Button variant="secondary" onClick={addPerformer}>
                Split into two
              </Button>
            </div>
          )}
        </>
      )}
    </fieldset>
  )
}
