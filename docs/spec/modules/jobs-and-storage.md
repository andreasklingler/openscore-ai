# Module: jobs and storage

[Back to deployment](../deployment.md) · [Back to overview](../README.md)

Upload, page preparation, the job worker, and what is stored where. v1 is for
private use on one server.

## Parts and where they live

```mermaid
flowchart TD
    routes[Job routes<br/>api/]
    job_service[Job service<br/>services/]
    worker[Worker loop<br/>services/worker/worker.py]
    pipeline[Page preparation,<br/>transcription service]
    repos[Repositories<br/>storage/]
    db[(SQLite<br/>Docker volume)]
    files[(Files<br/>Docker volume)]

    routes --> job_service --> repos
    worker --> pipeline --> repos
    repos --> db
    repos --> files
```

- New layer `storage/`: repositories that load and save. Dependency direction:
  `services -> storage -> domain`. Only `storage/` knows the database. (Added
  to conventions §2.)
- SQLAlchemy rows exist only inside `storage/`. Repositories return domain
  dataclasses, or plain JSON text where the type belongs to another layer
  (the AI output, which the transcription service validates).
- JSON documents are `Text` columns, read back through Pydantic
  (`StoredScore.model_validate_json`): data from the database is boundary
  data. No SQLAlchemy `JSON` columns, which would type as `dict[str, Any]`.

## Decisions (each gets a short ADR)

| Topic | v1 choice | Why |
|---|---|---|
| Database | SQLite in a Docker volume | one private user, no extra container |
| Database access | SQLAlchemy 2 with typed models, Alembic migrations | typed, works with pyright, PostgreSQL later is a config change |
| Job queue | the jobs and pages tables themselves; one worker process | no extra service |
| Files | content-addressed in a Docker volume: `pdfs/<sha256>.pdf`, `pages/<sha256>.png` | the same file is stored once; hashes double as cache keys |
| PDF rendering | pypdfium2 (permissive license), pinned version, 200 DPI, grayscale PNG | readable for the AI, small for tokens |

Pinning the renderer matters: a new version can change image bytes, and so
the image hashes, which would make stored AI results miss and cost new calls.

## Data

| Table | Holds |
|---|---|
| `jobs` | id, upload file name, PDF hash, `JobState`, `JobFailureReason`, page count, tokens used, recovery count, created and updated times, the sheet's [part assignment](layout.md#part-assignment) as JSON, the key of its [stored survey](survey.md#in-the-worker), whether to check the parts first, whether to read overnight and its overnight recovery count, the coloured note count at the last check |
| `pages` | job id, page number (unique together), image hash, `PageStatus`, `PageFailureReason`, retry recovery count, [page layout](layout.md#stored-layout) as JSON (empty until stored) |
| `job_ai_usage` | job id, model (unique together), input tokens, output tokens, see [reading cost](#reading-cost) |
| `stored_transcriptions` | cache key (unique), AI output JSON text, schema version, provenance |
| `stored_surveys` | survey key (unique), AI output JSON text, schema version, provenance, see [sheet survey](survey.md#what-is-stored) |
| `part_sheets` | job id and source number (unique together), upload file name, PDF hash, state, failure reason, page count, matched part id, check state (`waiting` or `checking`), recovery count, the read score as stored score JSON, created and updated times, see [part sheets](#part-sheets) |
| `part_sheet_pages` | job id, source number, page number, image hash |
| `reading_choices` | job id (unique), the confirmed [reading choice](survey.md#reading-choice) as JSON |
| `score_versions` | job id, version, score format version, stored score JSON, created time, cause (`user`, `undo`, `page_retry` or empty) |
| `review_decisions` | job id, issue id, kind, version seen by the user, version produced (if accepted), accepted edits as JSON, order |

- `PageStatus`: pending, reading, ok, failed, retry_queued.
- `PageFailureReason`: refused, invalid_output, budget_exceeded,
  provider_unavailable, request_rejected, output_truncated, worker_crashed,
  internal_error (an unexpected error during a page retry).
- `JobFailureReason`: pdf_unreadable, all_pages_failed, no_music_found,
  internal_error.
- Repositories return the domain dataclasses `Job` and `JobPage` (in
  `domain/jobs/job.py`, with `JobId`, a `NewType` of `UUID`). A job has a failure
  reason exactly when it is `failed`, and so does a page.
- **Tokens used** per job are added after every AI attempt, failed ones too, so
  the sheet budget holds across crashes and retries.
- **Accepted edits** are stored as a Pydantic `StoredScoreEdit` union, so page
  retries can replay exactly what was accepted. The stored accepted edits carry
  the score format version and follow the same upgrade rules.
- **Score format version**: the score JSON carries its own version, because
  Alembic doesn't migrate JSON contents. When the format changes, an old
  version that is not valid in the new format gets a named upgrade function
  (see [score model storage](score-model.md#storage)). The page layout JSON
  carries a **layout format version** of its own, with the same rules.
- Sheet contents live only in files and these tables, never in logs.

## Reading cost

The start page shows what reading each sheet cost.

- Every AI attempt, failed ones too, adds its input and output tokens to
  `job_ai_usage` for the model it called, in the same transaction as the job's
  tokens used. Stored results add nothing. Every AI call of a job, the survey
  included, records through a sheet budget, so it is counted the same way. A
  budget records under one model, so a call to another model (the survey) needs
  its own budget with that model; all of them count toward the job's tokens used.
- `JobResponse.ai_usage` is `{input_tokens, output_tokens, cost_usd}`. The cost
  is computed when the job is read, from `OPENSCORE_LLM_MODEL_PRICES`, so it is
  an estimate at today's prices.
- `cost_usd` is null when any model the job used has no price; a partial sum is
  never shown. The page then shows the tokens and "no price set".
- `ai_usage` is null when the job used tokens that were not recorded per model
  (jobs read before this); the page then shows no cost line.
- A read sheet that needed no call shows "no new cost", a job without a call
  yet shows nothing, and a cost below a cent shows as "less than $0.01".

## Part sheets

A job's own PDF is the full score, **source 1**, and stays in `jobs` and `pages`.
Further PDFs of one singer or instrument ([v5](../roadmap/v5-part-sheets.md))
are **part sheets**, sources 2 and up, in tables of their own, so job states,
page retry and the review of the score don't depend on them.

- A source number is never used again in its job (`jobs.last_source_number`),
  so a decision taken on a removed sheet never applies to a new one.
- A part sheet has its own states: `uploaded`, `reading`, `read`, `failed`.
  Its failure reasons are the job's.
- What was read is a score of its own in the [stored score](score-model.md#storage)
  format. Its element ids are prefixed with the source (`S2-P1-pg1-m1`) and its
  provenance names the source.
- **Reading.** The worker reads a waiting sheet once its job has a score (`ready_for_review`,
  `retrying_page`), with the pipeline of the score, without survey or reading
  choice, and before it takes a new job. Each sheet has a token limit of its own
  (`sheet_token_limit`); tokens and cost count on the job. Stored AI results are reused. A
  sheet whose pages partly fail is kept with the pages that were read; a failure never
  touches the job. A sheet a crash interrupted waits again, at most as often as a job.
- **Matching.** Which part a read sheet is, the user confirms (`matched_part_id`); only a
  confirmed sheet is compared with the score. Until then the list carries a suggestion
  (`suggested_part_id`): the part whose pitches agree best, in order, with the sheet's, with a
  bonus when the name read on the sheet or the file name agrees (more for the exact part name). Nothing is suggested below a
  minimum or on a tie. The suggestion is computed when asked, not stored. A part can be chosen
  while the job is `ready_for_review` or `retrying_page`; "not chosen" clears it. Matching and
  comparison assume sheet and score are written in the same key: a part sheet transposed
  differently from the score (a horn sheet in F against a concert-pitch score) has to be
  revisited with transposing instruments (roadmap step 6).

## Worker

```mermaid
flowchart TD
    poll[Every 2 seconds:<br/>claim work]
    prepare[preparing:<br/>render pages, find layouts]
    survey[surveying:<br/>first look at one page]
    wait[awaiting_choice:<br/>user confirms the parts]
    read[transcribing:<br/>read up to 3 pages at once]
    assemble[Assemble, save version 1,<br/>set ready_for_review]
    retry[Page retry:<br/>read page, re-assemble,<br/>replay accepted edits]

    poll -- "job uploaded" --> prepare --> survey --> read --> assemble
    survey -- "check parts first" --> wait
    wait -- "choice stored" --> read
    poll -- "page retry_queued" --> retry
    poll -- "part sheet uploaded" --> sheet[Read the part sheet]
```

- **Claiming** is one conditional `UPDATE`: a job from `uploaded` to
  `preparing`, a page from `retry_queued` to `reading`, or a part sheet from
  `uploaded` to `reading`. Nothing runs twice. A queued page retry is claimed
  first, then a confirmed job, then a part sheet, then a [part sheet check](ai-solving.md#part-sheets), then an uploaded job.
- **Check parts first:** a job created with `jobs.check_parts_first` waits in
  `awaiting_choice` after the survey, when the survey found staves. A failed or
  empty survey never makes it wait. A waiting job holds no worker and is not
  recovered. Once its choice is stored in `reading_choices`, the worker moves
  it to `transcribing`.
- **Page progress:** pages start `pending`, become `reading` while their call
  runs, then `ok` or `failed`. Several pages can be `reading` at once.
- **Idempotent steps:** pages are upserted on (job, page number); saving
  version 1 and setting `ready_for_review` happen in one transaction.
- **Overnight reading** (off unless `OPENSCORE_OVERNIGHT_READING_ENABLED`): a job
  uploaded with `read_overnight` always checks the parts first. A second thread of
  the worker process, the overnight lane, claims only these jobs once confirmed,
  and reads them with [delayed requests](transcription.md); the main lane claims
  every other confirmed job. A reading cut off by a restart goes back to
  `awaiting_choice`; it may be cut off ten times before the job fails. If the lane ends on an error,
  the whole worker stops and is restarted. If the first look finds nothing to
  confirm, the job is read at once at the normal price.
- **Crash recovery** on worker start:
  - `preparing`, `surveying` and `transcribing` go back to `uploaded`. A
    stored survey and the pages already read come from stored AI results, so
    they are not paid again.
  - A page left `reading` during a retry goes back to `retry_queued`; the job
    stays `retrying_page`.
  - A part sheet left `reading` goes back to `uploaded`, or fails with
    `internal_error` at the recovery limit of a job.
  - **Recovery limit.** Each recovery of a `preparing`, `surveying` or `transcribing` job
    raises `jobs.recovery_count`; a job that would be recovered a third time
    fails with `internal_error` instead. A cut off confirmed overnight reading is
    counted in `jobs.overnight_recovery_count` instead, with a limit of ten. Each recovery of a retried page raises
    that page's retry recovery count; at the third, the page goes back to
    `failed` with `worker_crashed` and the job returns to `ready_for_review`,
    keeping its score and decisions. Queueing a new retry of the page resets
    its retry recovery count to 0. So nothing that keeps crashing the worker
    (for example out of memory) loops forever. Known trade-off: a normal
    restart (deploy, reboot) during a run also counts; fine for private use.
    The log gets the job id, page or source number and count only.
- **Unexpected errors** (not an `OpenScoreError`): the job goes to `failed`
  with reason `internal_error`; the log gets the job id and error type only.
  So a broken job never loops on restart. During a page retry only the page
  fails, with `internal_error`; see [retrying a page](review.md#retrying-a-page).
- If every page fails, the job goes to `failed` with reason
  `all_pages_failed`. If the pages that were read hold no measures at all
  (blank or non-music pages), it fails with `no_music_found`; the
  worker checks this before assembly, which requires at least one measure.
- **Pages of a failed job keep their last state.** A job that fails mid-read
  can leave pages `pending` or `reading`. They are not changed: `failed` is
  final (no retry, no review). `JobResponse` still lists every page status,
  but for a `failed` job the frontend shows the job's failure reason instead
  of page progress. The worker's claiming and crash recovery look only at
  jobs that are not `failed`, so a leftover `reading` page is never work to do.

## Page preparation

- `page_images_from_pdf(pdf_bytes, settings)` renders each page with
  pypdfium2, turns it to grayscale and crops white margins.
- `find_page_layout(page_image)` finds the systems, staves and bar lines on each
  image; the worker stores them with the page ([layout module](layout.md)).
- No straightening in v1: input is real scans. We add it only if the
  evaluation set shows it helps.

## API

| Route | Does | Returns |
|---|---|---|
| `POST /api/v1/jobs` | upload a PDF (multipart), with `check_parts_first` and `read_overnight` (default false) | `JobResponse` |
| `GET /api/v1/upload-options` | what an upload can ask for: whether overnight reading is offered | `UploadOptionsResponse` |
| `GET /api/v1/jobs` | list jobs, newest first; each with its number of scans, the coloured notes left (null before the first check) and when it last changed | `JobListResponse` |
| `GET /api/v1/jobs/{job_id}` | state, failure reason and status per page | `JobResponse` |
| `DELETE /api/v1/jobs/{job_id}` | delete a job | 204, no body |
| `POST /api/v1/jobs/{job_id}/part-sheets` | upload a part sheet (multipart), at most 30 per job, not for `failed` jobs | `PartSheetResponse` |
| `GET /api/v1/jobs/{job_id}/part-sheets` | the job's part sheets and the score's parts | `PartSheetListResponse` |
| `PUT /api/v1/jobs/{job_id}/part-sheets/{source_number}/part` | say which part of the score a read sheet is (`part_id`, or null) | `PartSheetResponse` |
| `GET /api/v1/jobs/{job_id}/part-sheets/{source_number}/pages/{page_number}/image` | one page image of a part sheet | PNG |
| `DELETE /api/v1/jobs/{job_id}/part-sheets/{source_number}` | remove one, not while it is read | 204, no body |
| `GET /api/v1/jobs/{job_id}/survey` | what the sheet survey found, 404 without one | `SurveyResponse` |
| `POST /api/v1/jobs/{job_id}/reading-choice` | store the [confirmed choice](survey.md#reading-choice) | `JobResponse` |

- Upload limits from config: 50 MB, 50 pages (first guesses). No page may be
  larger than 24 inches on a side (A2 is 23.4; also from config), so one
  rendered page can't take all of the worker's memory. Too large or not a PDF: 422 with `invalid_upload`.
  Behind the web container (Docker), requests more than 1 MB above the limit
  get 413 with `invalid_upload` from nginx before they reach the API.
- `reading-choice` answers 409 `job_state_conflict` unless the job is
  `awaiting_choice`, and 422 `invalid_request` for answers that do not fit
  together (staves not numbered from 1, all skipped, two kinds of performer).
  Its route and the survey route are in `api/uploads/reading_choice.py`.
- Uploading the same PDF again creates a new job, but every page comes from the
  stored AI results, so it costs nothing.

## Deleting a job

The start page deletes an upload after the user confirms it.

- Only a job the worker is not busy with: `uploaded`, `awaiting_choice`,
  `ready_for_review` or `failed`, with no part sheet being read.
  Anything else answers 409 `job_state_conflict`.
- The job, its pages, score versions, review decisions, reading choice and AI
  usage and part sheets are deleted in one transaction. Its PDFs and page images are removed
  too, unless another job uses the same file.
- Stored AI results (`stored_transcriptions`, `stored_surveys`) are kept: they
  belong to a page image, not to a job, so uploading the same sheet again costs
  nothing.

## Open

- How long to keep files (no limit for now).
