import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import type { PieceResponse } from '../../api/apiClient.ts'
import { savePieceLabels } from '../../api/library.ts'
import { Button } from '../../components/Button.tsx'
import { Notice } from '../../components/Notice.tsx'
import { LIBRARY_QUERY_KEY } from '../../lib/queryKeys.ts'
import { tagsFromText } from './tagsFromText.ts'
import styles from './Library.module.css'

const SAVE_FAILURE_MESSAGE =
  'Not saved. Check that the backend is running. A text may have at most 200 characters, ' +
  'and there may be at most 10 tags of 30 characters each.'

type PieceLabelsFormProps = {
  piece: PieceResponse
  onClose: () => void
}

/** Change what a piece is called and tagged. An emptied text goes back to what the sheet says. */
export function PieceLabelsForm({ piece, onClose }: PieceLabelsFormProps) {
  const [title, setTitle] = useState(piece.title ?? '')
  const [composer, setComposer] = useState(piece.composer ?? '')
  const [firstWords, setFirstWords] = useState(piece.first_words ?? '')
  const [tagText, setTagText] = useState(piece.tags.join(', '))
  const queryClient = useQueryClient()
  const saveMutation = useMutation({
    mutationFn: savePieceLabels,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: LIBRARY_QUERY_KEY })
      onClose()
    },
  })

  function save(event: FormEvent): void {
    event.preventDefault()
    const labels = { title, composer, first_words: firstWords, tags: tagsFromText(tagText) }
    saveMutation.mutate({ jobId: piece.job_id, labels })
  }

  const fields = [
    { label: 'Title', value: title, onChange: setTitle },
    { label: 'Composer', value: composer, onChange: setComposer },
    { label: 'First words', value: firstWords, onChange: setFirstWords },
    { label: 'Tags, separated by commas', value: tagText, onChange: setTagText },
  ]

  return (
    <form className={styles.form} aria-label="Piece details" onSubmit={save}>
      {fields.map((field) => (
        <label key={field.label} className={styles.field}>
          {field.label}
          <input
            className={styles.input}
            value={field.value}
            onChange={(event) => field.onChange(event.target.value)}
          />
        </label>
      ))}
      <div className={styles.buttons}>
        <Button variant="primary" type="submit" disabled={saveMutation.isPending}>
          {saveMutation.isPending ? 'Saving…' : 'Save'}
        </Button>
        <Button variant="secondary" disabled={saveMutation.isPending} onClick={onClose}>
          Cancel
        </Button>
      </div>
      {saveMutation.isError && (
        <Notice tone="error" role="alert">
          {SAVE_FAILURE_MESSAGE}
        </Notice>
      )}
    </form>
  )
}
