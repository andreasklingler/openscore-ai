import { Button } from '../../components/Button.tsx'
import styles from './PageButtons.module.css'

type PageButtonsProps = {
  pageNumber: number
  pageCount: number
  onShowPage: (pageNumber: number) => void
}

/** The previous and next page buttons of the uploaded sheet, and which page is shown. */
export function PageButtons({ pageNumber, pageCount, onShowPage }: PageButtonsProps) {
  return (
    <div className={styles.pageButtons}>
      <Button
        variant="secondary"
        disabled={pageNumber <= 1}
        onClick={() => onShowPage(pageNumber - 1)}
      >
        Previous page
      </Button>
      <span className={styles.pagePosition}>
        Page {pageNumber} of {pageCount}
      </span>
      <Button
        variant="secondary"
        disabled={pageNumber >= pageCount}
        onClick={() => onShowPage(pageNumber + 1)}
      >
        Next page
      </Button>
    </div>
  )
}
