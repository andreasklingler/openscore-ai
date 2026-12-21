import type { ReactNode } from 'react'
import styles from './AppHeader.module.css'

const WORDMARK = 'OpenScore AI'

type AppHeaderProps = {
  /** True on every screen but the start page: the wordmark then links back to `/`. */
  isWordmarkLink: boolean
  /** The screen's own content, shown after the wordmark (backend status, back link, progress). */
  children?: ReactNode
}

/** The top bar of every screen: the wordmark, then the screen's own content. */
export function AppHeader({ isWordmarkLink, children }: AppHeaderProps) {
  return (
    <header className={styles.header}>
      {isWordmarkLink ? (
        <a className={styles.wordmark} href="/">
          {WORDMARK}
        </a>
      ) : (
        <span className={styles.wordmark}>{WORDMARK}</span>
      )}
      <div className={styles.content}>{children}</div>
    </header>
  )
}
