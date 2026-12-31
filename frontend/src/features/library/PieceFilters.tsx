import styles from './Library.module.css'

type PieceFiltersProps = {
  search: string
  onSearchChange: (search: string) => void
  filters: string[]
  chosenFilters: ReadonlySet<string>
  onFilterToggle: (filter: string) => void
}

/** The search box and one button per filter; a piece must pass every chosen one. */
export function PieceFilters({
  search,
  onSearchChange,
  filters,
  chosenFilters,
  onFilterToggle,
}: PieceFiltersProps) {
  return (
    <div className={styles.filters}>
      <label className={styles.field}>
        Search title, composer, first words
        <input
          type="search"
          className={styles.input}
          value={search}
          onChange={(event) => onSearchChange(event.target.value)}
        />
      </label>
      {filters.length > 0 && (
        <div role="group" aria-label="Filters" className={styles.chips}>
          {filters.map((filter) => (
            <button
              key={filter}
              type="button"
              className={styles.chip}
              aria-pressed={chosenFilters.has(filter)}
              onClick={() => onFilterToggle(filter)}
            >
              {filter}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
