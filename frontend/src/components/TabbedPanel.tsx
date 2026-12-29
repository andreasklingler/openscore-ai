import { type ReactNode, useId, useState } from 'react'

import { Button } from './Button.tsx'
import styles from './TabbedPanel.module.css'

export type PanelTab = {
  name: string
  content: ReactNode
}

export type PanelView = {
  tabName: string
  isOpen: boolean
}

type TabbedPanelProps = {
  /** What screen readers call the panel. */
  label: string
  /** Which tab is shown, and whether the panel is open at all. */
  view: PanelView
  onChangeView: (view: PanelView) => void
  tabs: readonly PanelTab[]
  /** Stays below whichever tab is shown. */
  footer: ReactNode
}

/**
 * A side panel that shows one of its tabs at a time and can be closed. A tab seen once is only
 * hidden afterwards, so that what was running or written on it is still there.
 */
export function TabbedPanel({ label, view, onChangeView, tabs, footer }: TabbedPanelProps) {
  const [seenNames, setSeenNames] = useState([view.tabName])
  if (!seenNames.includes(view.tabName)) {
    setSeenNames([...seenNames, view.tabName])
  }
  const idPrefix = useId()

  return (
    <>
      {!view.isOpen && (
        <div>
          <Button variant="secondary" onClick={() => onChangeView({ ...view, isOpen: true })}>
            Show panel
          </Button>
        </div>
      )}
      <aside className={styles.panel} aria-label={label} hidden={!view.isOpen}>
        <div className={styles.header}>
          <div className={styles.tabList} role="tablist">
            {tabs.map((tab) => (
              <button
                key={tab.name}
                id={`${idPrefix}-${tab.name}`}
                type="button"
                role="tab"
                className={styles.tab}
                aria-selected={tab.name === view.tabName}
                onClick={() => onChangeView({ ...view, tabName: tab.name })}
              >
                {tab.name}
              </button>
            ))}
          </div>
          <Button variant="secondary" onClick={() => onChangeView({ ...view, isOpen: false })}>
            Close panel
          </Button>
        </div>
        {tabs
          .filter((tab) => seenNames.includes(tab.name))
          .map((tab) => (
            <div
              key={tab.name}
              className={styles.content}
              role="tabpanel"
              aria-labelledby={`${idPrefix}-${tab.name}`}
              hidden={tab.name !== view.tabName}
            >
              {tab.content}
            </div>
          ))}
        <div className={styles.footer}>{footer}</div>
      </aside>
    </>
  )
}
