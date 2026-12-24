/*
 * Which part of the frontend may use which, and the code that is over a limit today.
 * The structure checks in architecture.node.test.ts enforce this; the rules are in
 * docs/conventions.md, section 2.
 */

/**
 * The areas each area imports from, listed exactly. An area is a folder of `src` or one
 * feature. A new dependency is a design decision: add it here and say why in the pull request.
 * Tests follow the same list and may also use `testing`.
 */
export const ALLOWED_DEPENDENCIES: Record<string, string[]> = {
  // `main.tsx` starts the app.
  main: ['api', 'app', 'styles'],
  // Puts the pages together.
  app: ['api', 'components', 'features/confirm', 'features/jobs', 'features/review', 'lib'],
  // One folder per screen or task. A feature uses another one only if listed here.
  'features/confirm': ['api', 'components'],
  'features/export': ['api', 'components'],
  'features/jobs': ['api', 'components', 'features/export', 'features/partSheets', 'lib'],
  'features/partSheets': ['api', 'components', 'lib'],
  'features/review': ['api', 'components', 'features/export', 'lib'],
  // Shared pieces, which know nothing about features.
  components: [],
  lib: ['api'],
  api: [],
  testing: ['api'],
}

/*
 * Over a limit because the workspace redesign replaces them (draft spec:
 * https://claude.ai/artifact/RfuAngVhqoQfoPY7Jb4inp). These lists only get shorter: the checks
 * fail for an entry that is no longer needed.
 */
export const CROWDED_FOLDERS = ['features/jobs', 'features/review']
export const LONG_FILES = [
  'features/confirm/readingChoiceForm.ts',
  'features/review/ReviewWorkspace.tsx',
]
