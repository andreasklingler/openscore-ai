import { JobList } from './JobList.tsx'
import { UploadForm } from './UploadForm.tsx'
import styles from './UploadPage.module.css'

/** The start page: upload a PDF and follow the progress of every upload. */
export function UploadPage() {
  return (
    <>
      <section className={styles.section} aria-labelledby="upload-heading">
        <h2 id="upload-heading" className={styles.heading}>
          Upload a sheet
        </h2>
        <UploadForm />
      </section>
      <section className={styles.section} aria-labelledby="uploads-heading">
        <h2 id="uploads-heading" className={styles.heading}>
          Uploads
        </h2>
        <JobList />
      </section>
    </>
  )
}
