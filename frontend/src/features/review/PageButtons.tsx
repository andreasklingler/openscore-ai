import { Button } from '../../components/Button.tsx'
import styles from './PageButtons.module.css'

type PageButtonsProps = {
  pageNumber: number
  pageCount: number
  onShowPage: (pageNumber: number) => void
}

/**
 * The previous and next page buttons of the uploaded sheet, and which page is shown. The buttons
 * show arrows to fit the pane header; their names stay "Previous page" and "Next page".
 */
export function PageButtons({ pageNumber, pageCount, onShowPage }: PageButtonsProps) {
  return (
    <div className={styles.pageButtons}>
      <Button
        variant="secondary"
        disabled={pageNumber <= 1}
        aria-label="Previous page"
        title="Previous page"
        onClick={() => onShowPage(pageNumber - 1)}
      >
        ←
      </Button>
      <span className={styles.pagePosition}>
        Page {pageNumber} of {pageCount}
      </span>
      <Button
        variant="secondary"
        disabled={pageNumber >= pageCount}
        aria-label="Next page"
        title="Next page"
        onClick={() => onShowPage(pageNumber + 1)}
      >
        →
      </Button>
    </div>
  )
}
