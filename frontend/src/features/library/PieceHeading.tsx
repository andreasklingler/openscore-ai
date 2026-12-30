import { useState } from 'react'

import type { JobResponse, PieceResponse } from '../../api/apiClient.ts'
import { Button } from '../../components/Button.tsx'
import { PieceLabelsForm } from './PieceLabelsForm.tsx'
import { describeComposerAndVoices } from './pieceText.ts'
import styles from './Library.module.css'

type PieceHeadingProps = {
  job: JobResponse
  piece: PieceResponse
}

/** What a card says on top: title, composer, voices, first words and tags, all changeable. */
export function PieceHeading({ job, piece }: PieceHeadingProps) {
  const [isEditing, setIsEditing] = useState(false)
  const composerAndVoices = describeComposerAndVoices(piece)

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
      {isEditing ? (
        <PieceLabelsForm piece={piece} onClose={() => setIsEditing(false)} />
      ) : (
        <div>
          <Button
            variant="secondary"
            aria-label={`Edit details of ${job.upload_file_name}`}
            onClick={() => setIsEditing(true)}
          >
            Edit details
          </Button>
        </div>
      )}
    </div>
  )
}
