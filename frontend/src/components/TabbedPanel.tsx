import { type ReactNode, useId, useState } from 'react'

import { Button } from './Button.tsx'
import styles from './TabbedPanel.module.css'

export type PanelTab = {
  name: string
  content: ReactNode
}

type TabbedPanelProps = {
  /** What screen readers call the panel. */
  label: string
  /** At least one; the first one is shown first. */
  tabs: readonly [PanelTab, ...PanelTab[]]
  /** Stays below whichever tab is shown. */
  footer: ReactNode
}

/** A side panel that shows one of its tabs at a time and can be closed. */
export function TabbedPanel({ label, tabs, footer }: TabbedPanelProps) {
  const [isOpen, setIsOpen] = useState(true)
  const [shownName, setShownName] = useState(tabs[0].name)
  const idPrefix = useId()
  const shownTab = tabs.find((tab) => tab.name === shownName) ?? tabs[0]

  if (!isOpen) {
    return (
      <div>
        <Button variant="secondary" onClick={() => setIsOpen(true)}>
          Show panel
        </Button>
      </div>
    )
  }
  return (
    <aside className={styles.panel} aria-label={label}>
      <div className={styles.header}>
        <div className={styles.tabList} role="tablist">
          {tabs.map((tab) => (
            <button
              key={tab.name}
              id={`${idPrefix}-${tab.name}`}
              type="button"
              role="tab"
              className={styles.tab}
              aria-selected={tab.name === shownTab.name}
              onClick={() => setShownName(tab.name)}
            >
              {tab.name}
            </button>
          ))}
        </div>
        <Button variant="secondary" onClick={() => setIsOpen(false)}>
          Close panel
        </Button>
      </div>
      <div
        className={styles.content}
        role="tabpanel"
        aria-labelledby={`${idPrefix}-${shownTab.name}`}
      >
        {shownTab.content}
      </div>
      <div className={styles.footer}>{footer}</div>
    </aside>
  )
}
