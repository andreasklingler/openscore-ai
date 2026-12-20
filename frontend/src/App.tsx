import { useEffect, useState } from 'react'

import { type BackendStatus, fetchBackendStatus } from './api/health.ts'
import styles from './App.module.css'
import { UploadPage } from './features/jobs/UploadPage.tsx'

export function App() {
  const [backendStatus, setBackendStatus] = useState<BackendStatus>('checking')

  useEffect(() => {
    void fetchBackendStatus().then(setBackendStatus)
  }, [])

  return (
    <main className={styles.page}>
      <header>
        <h1>OpenScore AI</h1>
        <p>Read handwritten music sheets, review them with LLMs, export structured data.</p>
        <p>
          Backend status: <strong>{backendStatus}</strong>
        </p>
      </header>
      <UploadPage />
    </main>
  )
}
