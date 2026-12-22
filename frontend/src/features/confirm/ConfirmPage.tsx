import { pageImageUrl } from '../../api/review.ts'
import { AppHeader } from '../../components/AppHeader.tsx'
import { Notice } from '../../components/Notice.tsx'
import { ChoiceFormView } from './ChoiceFormView.tsx'
import styles from './ConfirmPage.module.css'
import { useConfirmData } from './useConfirmData.ts'

type ConfirmPageProps = {
  jobId: string
}

/**
 * The confirm step of one job: its first page beside what the first look at the sheet found,
 * for the user to correct before the sheet is read.
 */
export function ConfirmPage({ jobId }: ConfirmPageProps) {
  const { jobQuery, surveyQuery } = useConfirmData(jobId)
  const job = jobQuery.data
  const loadError = jobQuery.error ?? surveyQuery.error
  const isWaiting = job?.state === 'awaiting_choice' && !job.has_reading_choice

  return (
    <>
      <AppHeader isWordmarkLink>
        <a href="/">Back to uploads</a>
      </AppHeader>
      <main className={styles.page}>
        <h1 className={styles.heading}>Check the parts</h1>
        {loadError !== null && (
          <Notice tone="error" role="alert">
            {loadError.message}
          </Notice>
        )}
        {job !== undefined && !isWaiting && (
          <Notice tone="info">This sheet is not waiting to be checked.</Notice>
        )}
        {isWaiting && surveyQuery.data !== undefined && (
          <div className={styles.columns}>
            <img
              className={styles.image}
              src={pageImageUrl({ jobId, pageNumber: 1 })}
              alt="Page 1 of the uploaded sheet"
            />
            <ChoiceFormView jobId={jobId} survey={surveyQuery.data} />
          </div>
        )}
      </main>
    </>
  )
}
