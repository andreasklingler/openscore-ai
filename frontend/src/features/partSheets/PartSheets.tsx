import { useState } from 'react'

import { Button } from '../../components/Button.tsx'
import { PartSheetPanel } from './PartSheetPanel.tsx'
import styles from './PartSheets.module.css'

type PartSheetsProps = {
  jobId: string
}

/** The part sheets of a job behind a button, so the job list asks for them only when wanted. */
export function PartSheets({ jobId }: PartSheetsProps) {
  const [isOpen, setIsOpen] = useState(false)
  return (
    <div className={styles.panel}>
      <div>
        <Button variant="secondary" aria-expanded={isOpen} onClick={() => setIsOpen(!isOpen)}>
          Part sheets (optional)
        </Button>
      </div>
      {isOpen && <PartSheetPanel jobId={jobId} />}
    </div>
  )
}
