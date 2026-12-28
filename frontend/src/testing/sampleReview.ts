import type { ReviewIssueResponse, ReviewStateResponse } from '../api/apiClient.ts'

export function sampleIssue(overrides: Partial<ReviewIssueResponse> = {}): ReviewIssueResponse {
  return {
    issue_id: 'issue-note-out-of-key',
    check_name: 'out_of_key',
    level: 'element',
    target_id: 'P1-pg1-m1-v1-e2',
    page_number: 1,
    measure_index: 0,
    part_label: null,
    part_name: null,
    message: 'F#4 is not in C major.',
    box: { x0: 0.25, y0: 0.1, x1: 0.3, y1: 0.2 },
    suggested_action: 'fix',
    fix_description: 'Change to F4, quarter',
    other_fix_descriptions: [],
    is_pre_corrected: false,
    is_handled_automatically: false,
    undo_fix_index: null,
    highlight_element_ids: [],
    empty_bar_staff_indexes: [],
    part_sheet_place: null,
    ...overrides,
  }
}

export function sampleReviewState(
  overrides: Partial<ReviewStateResponse> = {},
): ReviewStateResponse {
  return {
    score_version: 1,
    title: null,
    composer: null,
    date_text: null,
    job_state: 'ready_for_review',
    open_issues: [sampleIssue()],
    decided_count: 0,
    failed_page_numbers: [],
    corrected_element_ids: [],
    is_checking_part_sheets: false,
    is_rechecking: false,
    ai_revision: '',
    ...overrides,
  }
}
