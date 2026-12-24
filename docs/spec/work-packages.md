# Work packages

[Back to overview](README.md)

The spec split into packages. **One package = one feature = one PR**, aiming
for under 400 changed lines including tests. Each package names the spec pages
it implements; its PR is reviewed against them.

## Order

Packages in the same wave can run in parallel. Each package needs only
packages from earlier waves; the table lists exactly which. Numbers follow the
waves, except packages added later, which take the next free number.

```mermaid
flowchart TD
    w1[Wave 1<br/>01 Foundation, 02 Domain types]
    w2[Wave 2<br/>03 Views, 04 Database, 05 File store,<br/>07 LLM client, 09 Assembly]
    w3[Wave 3<br/>06 Stored score, 08 Exporter, 10 Upload and worker,<br/>11 Transcription stage, 12 Review types]
    w4[Wave 4<br/>13 Stored transcriptions, 14 Rule checks,<br/>15 Frontend shell, 16 Docker, 18 Evaluation comparison,<br/>25 Recovery limit]
    w5[Wave 5<br/>17 Worker transcription]
    w6[Wave 6<br/>19 Review state API, 26 Evaluation runner]
    w7[Wave 7<br/>20 Review decisions, 21 Review screen: view]
    w8[Wave 8<br/>22 Page retry, 24 Export download]
    w9[Wave 9<br/>23 Review screen: decide, 27 Design tokens]
    w10[Wave 10<br/>28 Shared components]
    w11[Wave 11<br/>29 Start page look, 30 Review screen look]

    w1 --> w2 --> w3 --> w4 --> w5 --> w6 --> w7 --> w8 --> w9 --> w10 --> w11
```

## Packages

| # | Package | Implements | Needs |
|---|---|---|---|
| 01 | **Backend foundation**: `pydantic-settings` config, `OpenScoreError` and the one exception handler with the JSON error shape, logging setup | conventions §3 | none |
| 02 | **Domain types**: score model (`Score` down to `Note`/`Rest`, `Pitch`, `Duration`, signatures, `Provenance`, `ElementId` with format check), page types (`TranscribedPage`, `PageMeasure`, `FailedPage`), enums `JobState`, `PageStatus`, `PageFailureReason` | [score model module](modules/score-model.md#v1-types), [conversion and assembly](modules/transcription.md#conversion-and-assembly) | none |
| 03 | **Score views**: `effective_signatures`, `timed_events`, `ScorePosition` | [derived views](modules/score-model.md#derived-views) | 02 |
| 04 | **Database base**: SQLAlchemy 2 and Alembic on SQLite, `jobs` and `pages` tables and repositories, domain `Job`, `JobPage`, `JobId` and `JobFailureReason`, ADRs 0001 (database) and 0002 (queue) | [jobs and storage](modules/jobs-and-storage.md#data) | 01, 02 |
| 05 | **File store**: content-addressed PDFs and page images in the data volume, ADR (next free number from 0003) | [decisions](modules/jobs-and-storage.md#decisions-each-gets-a-short-adr) | 01 |
| 06 | **Stored score**: `StoredScore`, `stored_score_from_score` and back, score format version, `score_versions` table and repository | [score model storage](modules/score-model.md#storage), [data](modules/jobs-and-storage.md#data) | 02, 04 |
| 07 | **LLM client**: `LlmClient` protocol, `LlmRequest`/`LlmResponse`, OpenAI provider, errors with usage | [LLM client interface](modules/transcription.md#llm-client-interface) | 01 |
| 08 | **Exporter**: `music21_export.py` with `musicxml_from_score` and `midi_from_score` (`MidiSettings`), id check, round-trip tests | [export module](modules/export.md) | 01, 02, 03 |
| 09 | **Page assembly**: `assemble_score_from_pages` | [conversion and assembly](modules/transcription.md#conversion-and-assembly) | 02 |
| 10 | **Upload and worker**: `POST/GET /api/v1/jobs`, page preparation with pypdfium2 (ADR), worker loop with job claiming, `preparing` recovery, `internal_error` | [worker](modules/jobs-and-storage.md#worker), [upload](stages/1-upload.md) | 04, 05 |
| 11 | **Transcription stage**: output schema, prompt v1, retry loop with `SheetBudget`, `transcribed_page_from_ai_output` | [transcription module](modules/transcription.md) | 02, 07 |
| 12 | **Review types and fixes**: `ReviewIssue`, `IssueId`, `ScoreEdit` union, `apply_suggested_fix`, `ReviewDecision`, `ReviewLayer` protocol | [issues and fixes](modules/rule-checks.md#issues-and-fixes), [review layers](modules/score-model.md#review-layers) | 03 |
| 13 | **Stored transcriptions**: `stored_transcriptions` table, cache key, repository returning JSON text | [what is stored](modules/transcription.md#what-is-stored) | 04, 11 |
| 14 | **Rule checks**: `RuleCheckLayer`, `RuleCheckSettings`, `CheckContext`/`PartViews`, `staff_position`, the six v1 checks | [rule checks module](modules/rule-checks.md) | 12 |
| 15 | **Frontend shell**: generated API types, TanStack Query, upload page, job list with page progress | [upload](stages/1-upload.md), conventions §4 | 10 |
| 16 | **Docker**: images and compose for API, worker, frontend; data volume; `.env.example` | [deployment](deployment.md) | 10 |
| 17 | **Worker transcription**: worker reads pages one at a time, tokens per job, page progress, assembly, saves version 1, `transcribing` recovery, a job-independent `transcribe_sheet_pages` that the worker wraps (the evaluation runner uses it too), budget, `all_pages_failed` and `no_music_found` handling | [transcription stage](stages/3-transcription.md), [worker](modules/jobs-and-storage.md#worker) | 06, 09, 10, 13, 25 |
| 18 | **Evaluation comparison**: `ComparedEvent`/`ComparedVoiceLine`/`ComparedScore`, `compared_score_from_score`, `compare_scores`, answer-key reader (`compared_score_from_answer_key`) | [evaluation module](modules/evaluation.md#comparison-level) | 03 |
| 26 | **Evaluation runner**: command-line run over the evaluation set, rule checks, report | [evaluation module](modules/evaluation.md) | 14, 17, 18 |
| 19 | **Review state API**: `GET /review`, page image and MusicXML routes, `ReviewIssueResponse`, page issues from failed pages, issue order | [review API](modules/review.md#api) | 06, 08, 14, 17 |
| 20 | **Review decisions**: `POST /decisions` with optimistic lock and error codes, `review_decisions` table with `StoredScoreEdit`, finish. `StoredScoreEdit` goes in its own module, `app/storage/formats/stored_score_edit.py`. Also split `app/storage/formats/stored_score.py` (about 500 lines after WP06) into the Pydantic models and the `StoredScore` <-> `Score` conversions | [applying a decision](modules/review.md#applying-a-decision), [finishing](modules/review.md#finishing) | 19 |
| 21 | **Review screen, view**: page image and Verovio side by side, highlights, issue list, wide and narrow layout | [the screen](modules/review.md#the-screen) | 15, 19 |
| 22 | **Page retry**: retry route, `retry_queued` claiming (recovery of interrupted retries comes from WP25), reset the page retry recovery count when a retry is queued, a crash after the page read but before the job leaves `retrying_page` must not leave the job stuck, replay of accepted edits, `page_retry_token_limit` | [retrying a page](modules/review.md#retrying-a-page) | 17, 20, 25 |
| 23 | **Review screen, decide**: Accept/Keep/Retry buttons, keyboard, finish with warning | [the screen](modules/review.md#the-screen), [finishing](modules/review.md#finishing) | 20, 21, 22 |
| 24 | **Export download**: export route, download buttons on the job list | [export API](modules/export.md#api) | 08, 15, 20 |
| 25 | **Recovery limit**: `jobs.recovery_count` column and migration, counted on every recovery, `internal_error` after 2 recoveries, the per-page retry recovery count and `worker_crashed`; WP17 and WP22 use them for their recovery paths | [worker](modules/jobs-and-storage.md#worker) | 10 |
| 27 | **Design tokens and base styles**: `@fontsource` fonts, `styles/tokens.css`, `styles/base.css` replacing `index.css`, today's colour literals replaced by tokens, the no-colour-literal test | [design tokens](visual-design.md#design-tokens) | 15 |
| 28 | **Shared components**: `AppHeader`, `Button`, `ButtonLink`, `Kbd`, `ProgressBar`, `Notice` | [shared components](visual-design.md#shared-components) | 27 |
| 29 | **Start page look**: top bar with backend status, intro, drop zone with drag and drop, job cards with `StatusBadge`, `PageChip` and progress | [start page](visual-design.md#start-page) | 24, 28 |
| 30 | **Review screen look**: top bar with back link and decided progress, title row, issue sidebar with finish block, pane headers, current issue bar | [review screen](visual-design.md#review-screen) | 23, 28 |

Sheets and answer keys for the evaluation can be collected any time.

v2 packages (26 and 31 to 49) are in [v2 work packages](roadmap/v2-work-packages.md).

Added later:

| # | Package | Implements | Needs |
|---|---|---|---|
| 82 | **PDF export**: `pdf_export.py` with `pdf_from_musicxml` (Verovio, Typst), `pdf` on the export route, third download button | [export module](modules/export.md#pdf) | 24, 72 |

## How a package is done

1. Read the spec pages it implements. If something is unclear or wrong, ask
   the spec keeper before coding around it.
2. One branch (`<type>/wpNN-<short-topic>`, usually `feat`), one PR with code and tests, a
   Conventional Commit title naming the package
   (`feat: add domain types (WP02)`).
3. Before merging: the code-reviewer agent reviews the PR against the
   conventions **and** the package's spec pages, and every finding is fixed or
   answered.
4. Review agent reports no open must-fix finding, CI green, review
   conversations resolved: Claude squash-merges the PR and deletes the
   branch.

## Spec changes

- The spec keeper owns `docs/spec/` (conventions §7).
- When implementation shows the spec is wrong, the developer raises it with
  the keeper. They agree on the change first. It then goes into the spec,
  either in the feature PR or in a small `docs:` PR by the keeper.
- Changes to what the product does go to Andreas before the spec changes.
