import styles from './Share.module.css'

type SheetOptionProps = {
  label: string
  isChecked: boolean
  onChange: (isChecked: boolean) => void
}

/** One thing the user can tick, on its own line. */
export function SheetOption({ label, isChecked, onChange }: SheetOptionProps) {
  return (
    <label className={styles.option}>
      <input
        type="checkbox"
        checked={isChecked}
        onChange={(event) => onChange(event.target.checked)}
      />
      {label}
    </label>
  )
}
