import { Button } from '../../components/Button.tsx'
import styles from './ConfirmPage.module.css'
import { PerformerRow } from './PerformerRow.tsx'
import { MAXIMUM_PERFORMERS, type PerformerFields, type StaffFields } from './readingChoiceForm.ts'

type StaffFieldsetProps = {
  staff: StaffFields
  onChange: (staff: StaffFields) => void
}

function rowLabel({ isShared, index }: { isShared: boolean; index: number }): string {
  if (!isShared) {
    return 'Part'
  }
  return index === 0 ? 'Upper' : 'Lower'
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
      {!staff.isSkipped && staff.staffNumber > 1 && (
        <label className={styles.check}>
          <input
            type="checkbox"
            checked={staff.isJoinedToStaffAbove}
            onChange={(event) => {
              onChange({ ...staff, isJoinedToStaffAbove: event.target.checked })
            }}
          />
          Same instrument as the staff above (piano, organ)
        </label>
      )}
      {!staff.isSkipped && !staff.isJoinedToStaffAbove && (
        <>
          {staff.performers.map((performer, index) => (
            <PerformerRow
              // The rows are the upper and the lower voice; their place is their identity.
              key={index}
              label={rowLabel({ isShared, index })}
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
