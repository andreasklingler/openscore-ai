import type { PageChoice } from './pageChoice.ts'
import styles from './PartSheets.module.css'

type PageChoiceFieldsProps = {
  choice: PageChoice
  onChange: (choice: PageChoice) => void
}

/** What one page of a scan is and which bars it covers. */
export function PageChoiceFields({ choice, onChange }: PageChoiceFieldsProps) {
  const page = `page ${choice.pageNumber}`
  return (
    <fieldset className={styles.page}>
      <legend>
        <label>
          <input
            type="checkbox"
            checked={choice.isIncluded}
            onChange={(event) => onChange({ ...choice, isIncluded: event.target.checked })}
          />{' '}
          Page {choice.pageNumber}
        </label>
      </legend>
      <label className={styles.matchLabel}>
        It has
        <select
          aria-label={`What ${page} has`}
          value={choice.kind}
          onChange={(event) =>
            onChange({ ...choice, kind: event.target.value === 'replaces' ? 'replaces' : 'adds' })
          }
        >
          <option value="replaces">a better version of bars</option>
          <option value="adds">bars the score does not have</option>
        </select>
      </label>
      <label className={styles.matchLabel}>
        {choice.kind === 'replaces' ? 'From bar' : 'Before bar'}
        <input
          className={styles.barNumber}
          type="number"
          min={1}
          aria-label={`Bar where ${page} starts`}
          value={choice.fromBar}
          onChange={(event) => onChange({ ...choice, fromBar: event.target.valueAsNumber })}
        />
      </label>
      {choice.kind === 'replaces' && (
        <label className={styles.matchLabel}>
          Bars it replaces
          <input
            className={styles.barNumber}
            type="number"
            min={0}
            aria-label={`Bars ${page} replaces`}
            value={choice.replacedBarCount}
            onChange={(event) =>
              onChange({ ...choice, replacedBarCount: event.target.valueAsNumber })
            }
          />
        </label>
      )}
    </fieldset>
  )
}
