import type { JobResponse, PageResponse } from '../api/apiClient.ts'

export function samplePage(overrides: Partial<PageResponse> = {}): PageResponse {
  return { page_number: 1, status: 'pending', failure_reason: null, ...overrides }
}

export function sampleJob(overrides: Partial<JobResponse> = {}): JobResponse {
  return {
    id: '7d1f3c52-2b8e-4a39-9f43-6c1e0b5f2a10',
    upload_file_name: 'sample-melody.pdf',
    state: 'transcribing',
    failure_reason: null,
    page_count: 2,
    created_at: '2026-12-20T12:00:00Z',
    updated_at: '2026-12-20T12:00:05Z',
    ai_usage: null,
    has_reading_choice: false,
    scan_count: 1,
    coloured_note_count: null,
    last_changed_at: '2026-12-20T12:00:05Z',
    pages: [
      samplePage({ page_number: 1, status: 'ok' }),
      samplePage({ page_number: 2, status: 'reading' }),
    ],
    ...overrides,
  }
}
