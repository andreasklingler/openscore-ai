import { useEffect, useState } from 'react'

import { type BackendStatus, fetchBackendStatus } from './api/health.ts'

export function App() {
  const [backendStatus, setBackendStatus] = useState<BackendStatus>('checking')

  useEffect(() => {
    void fetchBackendStatus().then(setBackendStatus)
  }, [])

  return (
    <main>
      <h1>OpenScore AI</h1>
      <p>Read handwritten music sheets, review them with LLMs, export structured data.</p>
      <p>
        Backend status: <strong>{backendStatus}</strong>
      </p>
    </main>
  )
}
