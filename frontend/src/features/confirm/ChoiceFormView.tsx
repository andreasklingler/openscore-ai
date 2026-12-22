import { type FormEvent, useState } from 'react'

import type { SurveyResponse } from '../../api/readingChoice.ts'
import { Button } from '../../components/Button.tsx'
import { Notice } from '../../components/Notice.tsx'
import styles from './ConfirmPage.module.css'
import { LYRICS_LANGUAGE_LABELS } from './performerKinds.ts'
import {
  type ChoiceForm,
  formFromSurvey,
  formProblem,
  requestFromForm,
  type StaffFields,
} from './readingChoiceForm.ts'
import { StaffFieldset } from './StaffFieldset.tsx'
import { useConfirmChoice } from './useConfirmData.ts'

type ChoiceFormViewProps = {
  jobId: string
  survey: SurveyResponse
}

type TextFieldName = 'title' | 'composer' | 'dateText'

const TEXT_FIELDS: readonly { name: TextFieldName; label: string }[] = [
  { name: 'title', label: 'Title' },
  { name: 'composer', label: 'Composer' },
  { name: 'dateText', label: 'Date' },
]

/** The survey's answers as a form; "Start reading" sends what the user confirmed. */
export function ChoiceFormView({ jobId, survey }: ChoiceFormViewProps) {
  const [form, setForm] = useState<ChoiceForm>(() => formFromSurvey(survey))
  const confirmMutation = useConfirmChoice(jobId)
  const problem = formProblem(form)

  function changeStaff(changed: StaffFields) {
    const staves = form.staves.map((staff) =>
      staff.staffNumber === changed.staffNumber ? changed : staff,
    )
    setForm({ ...form, staves })
  }

  function changeLyricsLanguage(value: string) {
    const language = Object.keys(LYRICS_LANGUAGE_LABELS).find(
      (key): key is keyof typeof LYRICS_LANGUAGE_LABELS => key === value,
    )
    setForm({ ...form, lyricsLanguage: language ?? null })
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    confirmMutation.mutate(requestFromForm(form))
  }

  return (
    <form className={styles.form} onSubmit={handleSubmit}>
      {TEXT_FIELDS.map(({ name, label }) => (
        <label key={name} className={styles.field}>
          {label}
          <input
            type="text"
            value={form[name]}
            maxLength={300}
            onChange={(event) => {
              setForm({ ...form, [name]: event.target.value })
            }}
          />
        </label>
      ))}
      {form.hasLyrics && (
        <label className={styles.field}>
          Language of the lyrics
          <select
            value={form.lyricsLanguage ?? ''}
            onChange={(event) => {
              changeLyricsLanguage(event.target.value)
            }}
          >
            <option value="">Not sure</option>
            {Object.entries(LYRICS_LANGUAGE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
      )}
      {form.staves.map((staff) => (
        <StaffFieldset key={staff.staffNumber} staff={staff} onChange={changeStaff} />
      ))}
      {problem !== null && <Notice tone="warning">{problem}</Notice>}
      {confirmMutation.error !== null && (
        <Notice tone="error" role="alert">
          {confirmMutation.error.message}
        </Notice>
      )}
      <div>
        <Button
          variant="primary"
          type="submit"
          isMainAction
          disabled={problem !== null || confirmMutation.isPending}
        >
          Start reading
        </Button>
      </div>
    </form>
  )
}
