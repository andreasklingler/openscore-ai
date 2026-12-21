import type { PageResponse } from '../../api/apiClient.ts'
import { PageChip } from './PageChip.tsx'
import styles from './PageProgress.module.css'

type PageProgressProps = {
  pages: readonly PageResponse[]
}

/** One chip per page with its status, e.g. "Page 2: Reading". */
export function PageProgress({ pages }: PageProgressProps) {
  return (
    <ol className={styles.pages} aria-label="Pages">
      {pages.map((page) => (
        <PageChip key={page.page_number} page={page} />
      ))}
    </ol>
  )
}
