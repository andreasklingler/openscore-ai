import { type ReactNode, useId } from 'react'

import styles from './ReviewPane.module.css'

type ReviewPaneProps = {
  title: string
  /** Controls shown in the pane's header beside the title, such as the page buttons. */
  headerControls?: ReactNode
  children: ReactNode
}

/** One of the two views of the review screen: a header with its title, then its content. */
export function ReviewPane({ title, headerControls, children }: ReviewPaneProps) {
  const headingId = useId()
  return (
    <section className={styles.pane} aria-labelledby={headingId}>
      <div className={styles.header}>
        <h2 id={headingId} className={styles.title}>
          {title}
        </h2>
        {headerControls}
      </div>
      <div className={styles.content}>{children}</div>
    </section>
  )
}
