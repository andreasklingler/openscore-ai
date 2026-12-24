import type { PageResponse } from '../../api/apiClient.ts'
import { PAGE_FAILURE_REASON_LABELS, PAGE_STATUS_LABELS } from '../../lib/jobLabels.ts'
import { PAGE_CHIP_TONES } from './jobStatusTones.ts'
import styles from './PageChip.module.css'

type PageChipProps = {
  page: PageResponse
}

function describePage(page: PageResponse): string {
  const statusLabel = PAGE_STATUS_LABELS[page.status]
  if (page.failure_reason === null) {
    return statusLabel
  }
  return `${statusLabel}: ${PAGE_FAILURE_REASON_LABELS[page.failure_reason]}`
}

/** One page's list entry with its status in words, e.g. "Page 2: Reading". */
export function PageChip({ page }: PageChipProps) {
  return (
    <li className={styles.chip} data-tone={PAGE_CHIP_TONES[page.status]}>
      Page {page.page_number}: {describePage(page)}
    </li>
  )
}
