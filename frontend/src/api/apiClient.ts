import createClient from 'openapi-fetch'

import type { components, paths } from './generatedSchema.ts'

export type JobResponse = components['schemas']['JobResponse']
export type PageResponse = components['schemas']['PageResponse']
export type JobState = components['schemas']['JobState']
export type PageStatus = components['schemas']['PageStatus']
export type JobFailureReason = components['schemas']['JobFailureReason']
export type PageFailureReason = components['schemas']['PageFailureReason']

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
