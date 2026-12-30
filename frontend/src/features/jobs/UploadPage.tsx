import type { ReactNode } from 'react'

import { UploadForm } from './UploadForm.tsx'
import styles from './UploadPage.module.css'

type UploadPageProps = {
  /** Every piece, shown under the upload form. */
  pieceList: ReactNode
}

/** The start page: upload a PDF as a new piece and see every piece. */
export function UploadPage({ pieceList }: UploadPageProps) {
  return (
    <>
      <section className={styles.section} aria-labelledby="upload-heading">
        <h2 id="upload-heading" className={styles.heading}>
          New piece
        </h2>
        <UploadForm />
      </section>
      <section className={styles.section} aria-labelledby="uploads-heading">
        <h2 id="uploads-heading" className={styles.heading}>
          Pieces
        </h2>
        {pieceList}
      </section>
    </>
  )
}
