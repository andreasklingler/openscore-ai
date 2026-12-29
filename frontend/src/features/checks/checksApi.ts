import type { components } from '../../api/generatedSchema.ts'
import { apiClient } from '../../api/apiClient.ts'
import { apiRequestErrorFromResponseBody } from '../../api/apiRequestError.ts'

export type CheckEstimate = components['schemas']['CheckEstimateResponse']
export type CheckProgress = components['schemas']['CheckProgressResponse']
export type Proposal = components['schemas']['ProposalResponse']
export type Checks = components['schemas']['ChecksResponse']

/** Bars as drawn, counted from 0, and the voices; no voices means all of them. */
export type CheckSelection = {
  jobId: string
  barIndices: readonly number[]
  partIds: readonly string[]
  /** Set to compare the bars with this part sheet instead of checking their doubts. */
  sheetSourceNumber: number | null
}

function selectionBody({ barIndices, partIds, sheetSourceNumber }: CheckSelection) {
  return {
    bar_indices: [...barIndices],
    part_ids: [...partIds],
    sheet_source_number: sheetSourceNumber,
  }
}

/** How many bars a check would judge, and about what it costs. */
export async function estimateCheck(selection: CheckSelection): Promise<CheckEstimate> {
  const { data, error } = await apiClient.POST('/api/v1/jobs/{job_id}/checks/estimate', {
    params: { path: { job_id: selection.jobId } },
    body: selectionBody(selection),
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

/** Start a check, which runs on in the background. */
export async function startCheck(selection: CheckSelection): Promise<CheckProgress> {
  const { data, error } = await apiClient.POST('/api/v1/jobs/{job_id}/checks', {
    params: { path: { job_id: selection.jobId } },
    body: selectionBody(selection),
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

/** The running or last check and the open proposals. */
export async function fetchChecks(jobId: string): Promise<Checks> {
  const { data, error } = await apiClient.GET('/api/v1/jobs/{job_id}/checks', {
    params: { path: { job_id: jobId } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
  return data
}

export async function cancelCheck(jobId: string): Promise<void> {
  const { error } = await apiClient.POST('/api/v1/jobs/{job_id}/checks/cancel', {
    params: { path: { job_id: jobId } },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

export type ProposalAnswer = {
  jobId: string
  proposalIds: readonly number[]
}

/** Change the score as proposed. */
export async function acceptProposals({ jobId, proposalIds }: ProposalAnswer): Promise<void> {
  const { error } = await apiClient.POST('/api/v1/jobs/{job_id}/proposals/accept', {
    params: { path: { job_id: jobId } },
    body: { proposal_ids: [...proposalIds] },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}

/** Keep the score; the same change is not proposed again. */
export async function rejectProposals({ jobId, proposalIds }: ProposalAnswer): Promise<void> {
  const { error } = await apiClient.POST('/api/v1/jobs/{job_id}/proposals/reject', {
    params: { path: { job_id: jobId } },
    body: { proposal_ids: [...proposalIds] },
  })
  if (error !== undefined) {
    throw apiRequestErrorFromResponseBody(error)
  }
}
