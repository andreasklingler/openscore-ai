import { useEffect, useState } from 'react'

type Health = { status: string }

function App() {
  const [backend, setBackend] = useState<string>('checking…')

  useEffect(() => {
    fetch('/api/health')
      .then((res) => (res.ok ? (res.json() as Promise<Health>) : Promise.reject(res.status)))
      .then((data) => setBackend(data.status))
      .catch(() => setBackend('unreachable'))
  }, [])

  return (
    <main>
      <h1>OpenScore AI</h1>
      <p>Read handwritten sheets, review them with LLMs, export structured data.</p>
      <p>
        Backend status: <strong>{backend}</strong>
      </p>
    </main>
  )
}

export default App
