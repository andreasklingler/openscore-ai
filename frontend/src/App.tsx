import styles from './App.module.css'
import { UploadPage } from './features/jobs/UploadPage.tsx'
import { useBackendStatus } from './useBackendStatus.ts'

export function App() {
  const backendStatus = useBackendStatus()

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
