/*
 * The code that is over a limit today, for architecture.node.test.ts. The rules are in
 * docs/conventions.md, section 2.
 */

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
