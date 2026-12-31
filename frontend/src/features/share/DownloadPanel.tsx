import { useState } from 'react'

import { Button } from '../../components/Button.tsx'
import { Notice } from '../../components/Notice.tsx'
import { ExportLinks } from '../export/ExportLinks.tsx'
import { PracticeTracksForm } from '../practice/PracticeTracksForm.tsx'
import styles from './Share.module.css'
import { TransposeCard } from './TransposeCard.tsx'
import { useOpenIssues, useVoices } from './useShareData.ts'
import { VoiceSheetsForm } from './VoiceSheetsForm.tsx'

type DownloadTab = 'score' | 'voiceSheets' | 'practiceTracks'

const TAB_LABELS: Readonly<Record<DownloadTab, string>> = {
  score: 'Score',
  voiceSheets: 'Voice sheets',
  practiceTracks: 'Practice tracks',
}

const TABS_IN_ORDER: readonly DownloadTab[] = ['score', 'voiceSheets', 'practiceTracks']

type DownloadPanelProps = {
  jobId: string
}

/** Everything that can be downloaded from a piece: the score, and a sheet or track per voice. */
export function DownloadPanel({ jobId }: DownloadPanelProps) {
  const [shownTab, setShownTab] = useState<DownloadTab>('score')
  // Applies to everything downloaded from here; the stored score stays as the sheet has it.
  const [semitones, setSemitones] = useState(0)
  const voicesQuery = useVoices(jobId)
  const openIssuesQuery = useOpenIssues(jobId)
  const loadError = voicesQuery.error ?? openIssuesQuery.error

  return (
    <>
      <div className={styles.tabs}>
        {TABS_IN_ORDER.map((tab) => (
          <Button
            key={tab}
            variant={tab === shownTab ? 'primary' : 'secondary'}
            aria-pressed={tab === shownTab}
            onClick={() => setShownTab(tab)}
          >
            {TAB_LABELS[tab]}
          </Button>
        ))}
      </div>
      <TransposeCard jobId={jobId} semitones={semitones} onChange={setSemitones} />
      {shownTab === 'score' && (
        <div className={styles.card}>
          <h2 className={styles.heading}>Full score</h2>
          <ExportLinks jobId={jobId} semitones={semitones} />
        </div>
      )}
      {shownTab === 'practiceTracks' && <PracticeTracksForm jobId={jobId} semitones={semitones} />}
      {shownTab === 'voiceSheets' && loadError !== null && (
        <Notice tone="error" role="alert">
          {loadError.message}
        </Notice>
      )}
      {shownTab === 'voiceSheets' && voicesQuery.data && openIssuesQuery.data && (
        <VoiceSheetsForm
          jobId={jobId}
          voices={voicesQuery.data}
          openIssues={openIssuesQuery.data}
          semitones={semitones}
        />
      )}
    </>
  )
}
