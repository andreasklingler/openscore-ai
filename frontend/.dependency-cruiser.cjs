// Which part of the frontend may use which, see docs/conventions.md, section 2.
// An area is a folder of `src` or one feature. A new dependency is a design decision: add it
// here and say why in the pull request.

/** The areas each area may import from, besides itself. */
const ALLOWED_AREAS = {
  // `main.tsx` starts the app.
  'main\\.tsx$': ['api', 'app', 'styles'],
  // Puts the pages together.
  'app/': [
    'api',
    'components',
    'features/confirm',
    'features/jobs',
    'features/library',
    'features/piece',
    'features/share',
    'lib',
  ],
  // One folder per screen or task. A feature uses another one only if listed here.
  // Checks the user starts on selected bars; their proposals read like history entries.
  'features/checks/': ['api', 'components', 'features/history', 'lib'],
  'features/confirm/': ['api', 'components', 'lib'],
  'features/export/': ['api', 'components'],
  // The history of a score's changes, shown beside it.
  'features/history/': ['api', 'components', 'lib'],
  'features/jobs/': ['api', 'components', 'features/export', 'features/partSheets', 'lib'],
  // The list of pieces with what each is found by; it shows the job cards.
  'features/library/': ['api', 'components', 'features/jobs', 'features/listen', 'lib'],
  // Playing the score.
  'features/listen/': ['api', 'components', 'features/review', 'lib', 'listening'],
  // What the drawn score and the note box know of the player, so that they need not import it.
  'listening/': [],
  // Practice tracks use the listening sound.
  'features/practice/': ['api', 'components', 'features/listen', 'lib'],
  'features/partSheets/': ['api', 'components', 'features/scanPlacement', 'lib'],
  'features/scanPlacement/': ['api', 'components', 'lib'],
  // Whose handwriting a piece is in.
  'features/writer/': ['api', 'components', 'lib'],
  // The screen of one piece: its score with the panel beside it.
  'features/piece/': [
    'api',
    'components',
    'features/checks',
    'features/history',
    'features/listen',
    'features/partSheets',
    'features/review',
    'features/writer',
    'lib',
  ],
  'features/review/': ['api', 'components', 'features/export', 'lib', 'listening'],
  // Everything that can be downloaded from a piece.
  'features/share/': ['api', 'components', 'features/export', 'features/practice', 'lib'],
  // Shared pieces, which know nothing about features.
  'components/': [],
  'lib/': ['api'],
  'api/': [],
  'testing/': ['api'],
}

const TEST_FILE = '(\\.test\\.[cm]?[jt]sx?|testSetup\\.ts)$'

module.exports = {
  allowed: [
    // Within one area.
    { from: { path: '^src/(features/[^/]+)/' }, to: { path: '^src/$1/' } },
    {
      from: { path: '^src/(app|components|lib|listening|api|testing)/' },
      to: { path: '^src/$1/' },
    },
    // Tests may also use the test helpers.
    { from: { path: TEST_FILE }, to: { path: '^src/testing/' } },
    ...Object.entries(ALLOWED_AREAS)
      .filter(([, areas]) => areas.length > 0)
      .map(([area, areas]) => ({
        from: { path: `^src/${area}` },
        to: { path: `^src/(${areas.join('|')})/` },
      })),
  ],
  allowedSeverity: 'error',
  forbidden: [
    {
      name: 'no-circular-files',
      severity: 'error',
      from: {},
      to: { circular: true },
    },
    {
      name: 'no-circular-folders',
      severity: 'error',
      scope: 'folder',
      // The test helpers are left out: tests of `api` use them, and they build on `api`.
      from: { pathNot: '^src/testing' },
      to: { circular: true, pathNot: '^src/testing' },
    },
    {
      name: 'shared-areas-know-no-features',
      severity: 'error',
      from: { path: '^src/(components|lib|listening|api)/' },
      to: { path: '^src/features/' },
    },
  ],
  options: {
    includeOnly: '^src/',
    // The project's TypeScript 7 has no API dependency-cruiser can use, so SWC reads the files.
    // SWC does not report an import inside a type, `typeof import('...')`; review catches those.
    parser: 'swc',
    // Also follow imports of types only.
    tsPreCompilationDeps: true,
    tsConfig: { fileName: 'tsconfig.app.json' },
  },
}
