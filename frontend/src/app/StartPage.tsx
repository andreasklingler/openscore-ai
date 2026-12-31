import { BackendStatusIndicator } from './BackendStatusIndicator.tsx'
import { AppHeader } from '../components/AppHeader.tsx'
import { UploadPage } from '../features/jobs/UploadPage.tsx'
import { Library } from '../features/library/Library.tsx'
import styles from './StartPage.module.css'
import { useBackendStatus } from './useBackendStatus.ts'

const INTRODUCTION =
  'Upload a scanned PDF. The AI reads each page, rule checks flag doubtful notes, and you can review every fix before you export.'

/** The start page: top bar with the backend status, introduction, upload form and the uploads. */
export function StartPage() {
  const backendStatus = useBackendStatus()

  return (
    <>
      <AppHeader isWordmarkLink={false}>
        <BackendStatusIndicator backendStatus={backendStatus} />
      </AppHeader>
      <main className={styles.page}>
        <div className={styles.introduction}>
          <h1 className={styles.heading}>OpenScore AI</h1>
          <p className={styles.lead}>{INTRODUCTION}</p>
        </div>
        <UploadPage pieceList={<Library />} />
      </main>
    </>
  )
}
