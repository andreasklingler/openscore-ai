import { useMutation, useQuery } from '@tanstack/react-query'

import { fetchJob } from '../../api/jobs.ts'
import {
  confirmReadingChoice,
  fetchSurvey,
  type ReadingChoiceRequest,
} from '../../api/readingChoice.ts'

/** The job and what its first look found. */
export function useConfirmData(jobId: string) {
  const jobQuery = useQuery({ queryKey: ['confirm', jobId, 'job'], queryFn: () => fetchJob(jobId) })
  const surveyQuery = useQuery({
    queryKey: ['confirm', jobId, 'survey'],
    queryFn: () => fetchSurvey(jobId),
    // The form starts from the first answer; a refetch must not suggest it changed.
    staleTime: Infinity,
  })
  return { jobQuery, surveyQuery }
}

/** Send the confirmed choice and go back to the uploads, where the reading shows. */
export function useConfirmChoice(jobId: string) {
  return useMutation({
    mutationFn: (choice: ReadingChoiceRequest) => confirmReadingChoice({ jobId, choice }),
    onSuccess: () => {
      window.location.assign('/')
    },
  })
}
