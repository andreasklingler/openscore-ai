import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import { fetchUploadOptions } from '../../api/uploadOptions.ts'
import { UploadForm } from './UploadForm.tsx'
import styles from './UploadPage.module.css'

type UploadPageProps = {
  /** Every piece, shown under the upload form. */
  pieceList: ReactNode
}

/** The start page: upload a PDF as a new piece and see every piece. */
export function UploadPage({ pieceList }: UploadPageProps) {
  const options = useQuery({ queryKey: ['uploadOptions'], queryFn: fetchUploadOptions })
  return (
    <>
      <section className={styles.section} aria-labelledby="upload-heading">
        <h2 id="upload-heading" className={styles.heading}>
          New piece
        </h2>
        <UploadForm offersOvernightReading={options.data?.offers_overnight_reading} />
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
