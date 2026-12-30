import { useState } from 'react'

import type { JobResponse, PieceResponse } from '../../api/apiClient.ts'
import { Button } from '../../components/Button.tsx'
import { PieceLabelsForm } from './PieceLabelsForm.tsx'
import { describeComposerAndVoices } from './pieceText.ts'
import styles from './Library.module.css'

/** The card's own play button. */
export type CardListening = {
  isPlaying: boolean
  hasFailed: boolean
  playOrStop: () => void
}

type PieceHeadingProps = {
  job: JobResponse
  piece: PieceResponse
  listening: CardListening
}

/** What a card says on top: title, composer, voices, first words and tags, all changeable. */
export function PieceHeading({ job, piece, listening }: PieceHeadingProps) {
  const [isEditing, setIsEditing] = useState(false)
  const composerAndVoices = describeComposerAndVoices(piece)
  const isPlayable = job.state === 'ready_for_review'

  return (
    <div className={styles.heading}>
      <span className={styles.title}>{piece.title ?? job.upload_file_name}</span>
      {composerAndVoices !== '' && <span className={styles.details}>{composerAndVoices}</span>}
      {piece.first_words !== null && <span className={styles.firstWords}>{piece.first_words}</span>}
      {piece.tags.length > 0 && (
        <ul className={styles.tags} aria-label="Tags">
          {piece.tags.map((tag) => (
            <li key={tag} className={styles.tag}>
              {tag}
            </li>
          ))}
        </ul>
      )}
      {piece.title !== null && <span className={styles.details}>{job.upload_file_name}</span>}
      <div className={styles.buttons}>
        {isPlayable && (
          <Button
            variant="secondary"
            aria-label={`${listening.isPlaying ? 'Stop' : 'Listen to'} ${job.upload_file_name}`}
            onClick={listening.playOrStop}
          >
            {listening.isPlaying ? 'Stop' : '▶ Listen'}
          </Button>
        )}
        {!isEditing && (
          <Button
            variant="secondary"
            aria-label={`Edit details of ${job.upload_file_name}`}
            onClick={() => setIsEditing(true)}
          >
            Edit details
          </Button>
        )}
      </div>
      {listening.hasFailed && (
        <span className={styles.problem}>The sound could not be loaded.</span>
      )}
      {isEditing && <PieceLabelsForm piece={piece} onClose={() => setIsEditing(false)} />}
    </div>
  )
}
