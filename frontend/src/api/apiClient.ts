import createClient from 'openapi-fetch'

import type { components, paths } from './generatedSchema.ts'

export type JobResponse = components['schemas']['JobResponse']
export type PageResponse = components['schemas']['PageResponse']
export type JobState = components['schemas']['JobState']
export type PageStatus = components['schemas']['PageStatus']
export type JobFailureReason = components['schemas']['JobFailureReason']
export type PageFailureReason = components['schemas']['PageFailureReason']
export type ReviewStateResponse = components['schemas']['ReviewStateResponse']
export type ReviewIssueResponse = components['schemas']['ReviewIssueResponse']
export type VoiceResponse = components['schemas']['VoiceResponse']
export type TranspositionResponse = components['schemas']['TranspositionResponse']
export type InstrumentChoice = components['schemas']['InstrumentChoice']
export type BoxResponse = components['schemas']['BoxResponse']
export type IssueLevel = components['schemas']['IssueLevel']
export type SuggestedActionKind = components['schemas']['SuggestedActionKind']
export type DecisionKind = components['schemas']['DecisionKind']
export type ExportFormat = components['schemas']['ExportFormat']
export type PartSheetResponse = components['schemas']['PartSheetResponse']
export type PartSheetListResponse = components['schemas']['PartSheetListResponse']
export type PartSheetPlaceResponse = components['schemas']['PartSheetPlaceResponse']
export type PlacementSuggestionResponse = components['schemas']['PlacementSuggestionResponse']
export type PageSuggestionResponse = components['schemas']['PageSuggestionResponse']
export type PagePlacementRequest = components['schemas']['PagePlacementRequest']
export type PieceResponse = components['schemas']['PieceResponse']
export type PieceLabelsRequest = components['schemas']['PieceLabelsRequest']
export type ScorePartResponse = components['schemas']['ScorePartResponse']
export type PartSheetState = components['schemas']['PartSheetState']

/**
 * The typed HTTP client for the backend API. Paths, parameters and response bodies come from
 * the generated OpenAPI types, so a backend change that breaks the frontend fails `tsc`.
 */
export const apiClient = createClient<paths>({
  // The API is served under the same origin (the Vite proxy in development).
  baseUrl: window.location.origin,
  // Look up fetch on every request instead of once, so tests can replace it.
  fetch: (request) => globalThis.fetch(request),
})
