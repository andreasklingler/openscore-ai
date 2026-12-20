import { JobList } from './JobList.tsx'
import { UploadForm } from './UploadForm.tsx'

/** The start page: upload a PDF and follow the progress of every upload. */
export function UploadPage() {
  return (
    <>
      <section aria-labelledby="upload-heading">
        <h2 id="upload-heading">Upload a sheet</h2>
        <UploadForm />
      </section>
      <section aria-labelledby="uploads-heading">
        <h2 id="uploads-heading">Uploads</h2>
        <JobList />
      </section>
    </>
  )
}
