import type { PageResponse } from '../../api/apiClient.ts'
import { PAGE_FAILURE_REASON_LABELS, PAGE_STATUS_LABELS } from './jobLabels.ts'
import styles from './PageProgress.module.css'

type PageProgressProps = {
  pages: readonly PageResponse[]
}

function describePage(page: PageResponse): string {
  const statusLabel = PAGE_STATUS_LABELS[page.status]
  if (page.failure_reason === null) {
    return statusLabel
  }
  return `${statusLabel}: ${PAGE_FAILURE_REASON_LABELS[page.failure_reason]}`
}

/** One small badge per page with its status, e.g. "Page 2: Reading". */
export function PageProgress({ pages }: PageProgressProps) {
  return (
    <ol className={styles.pages} aria-label="Pages">
      {pages.map((page) => (
        <li key={page.page_number} className={styles.page} data-status={page.status}>
          Page {page.page_number}: {describePage(page)}
        </li>
      ))}
    </ol>
  )
}
