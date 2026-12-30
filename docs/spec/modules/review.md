# Module: review

[Back to human review stage](../stages/5-human-review.md) · [Back to overview](../README.md)

The review screen in the browser, the API behind it, and the review service
that applies decisions. Issue, fix and decision types come from the
[rule checks module](rule-checks.md).

## Parts and where they live

```mermaid
flowchart TD
    screen[Review screen<br/>frontend features/review/]
    api[Review routes<br/>api/]
    service[Review service<br/>services/]
    domain[Rule checks and<br/>apply_suggested_fix<br/>domain/]
    exporter[MusicXML exporter<br/>exporters/]
    worker[Worker: page retry<br/>transcription service]
    storage[(Score versions,<br/>decisions)]

    screen --> api --> service
    service --> domain
    service --> exporter
    service --> storage
    service -- "retry page" --> worker
```

## The screen

```mermaid
flowchart TD
    subgraph screen[Review screen]
        image[Page image<br/>with highlight box]
        rendered[Rendered score<br/>Verovio, note highlighted]
        issue[Current issue<br/>message and suggestion]
        buttons[Accept / Keep<br/>or Retry page]
        list[Issue list<br/>open count]
    end
```

- Wide screens: the rendered score, and beside it a panel that can be closed, with the
  tabs Doubts (current issue, its buttons, the page image, the issue list), Scans and
  History. Narrow screens: the panel below the score. Look and exact layout:
  [visual design](../visual-design.md#review-screen).
- Selecting an issue scrolls both views to it and highlights it:
  - on the image, from the box in the issue response (relative coordinates,
    so any image size works). Page issues outline the whole page; score issues
    highlight nothing;
  - in the rendered score, by element id; measure issues highlight the whole
    measure. In a score with several parts, only the notes and rests of the
    part's bar are highlighted (listed in `highlight_element_ids`), because
    Verovio draws one measure across all parts.
- The suggestion is shown in words ("Change to F#4, quarter"). An issue with
  other fixes has one "Instead: ..." button for each; `A` accepts the
  suggested one.
- Element and measure issues offer **Accept** (only if there is a suggested
  fix) and **Keep**. Page issues offer only **Retry page**.
- After each decision the next open issue is selected.
- Keyboard: `A` accept, `K` keep, `N` / `P` next and previous issue. The page
  image has alt text ("Page 3 of the uploaded sheet").

### Element ids in the drawing

The MusicXML exporter writes our element ids as `id` attributes on `<note>`
and `<measure>`. Verovio (rendered with `svgHtml5: true`) keeps them as
`data-id` on the drawn notes, rests and measures, so the screen highlights an
element with `[data-id="<element id>"]`. Confirmed by a spike (2026-12-20)
with music21 10.5 and Verovio 6.5.

## API

All under `/api/v1/jobs/{job_id}`. Request and response models are Pydantic
and the frontend types are generated from the OpenAPI schema
(`openapi-typescript`). Server state in the frontend uses TanStack Query.

| Route | Needs job state | Does | Returns |
|---|---|---|---|
| `GET /review` | ready_for_review, retrying_page | current version, checks re-run, decided issues hidden | `ReviewStateResponse` |
| `GET /pages/{page_number}/image` | any after preparing | the page image | PNG |
| `GET /score.musicxml?version=` | ready_for_review, retrying_page | that score version, for Verovio | MusicXML |
| `GET /history` | any | the changes among the last 50 saved versions, newest first | `HistoryResponse` |
| `POST /history/put-back` | ready_for_review | make one bar of one voice what it was before a change, as a correction of the user | 204 |
| `POST /decisions` | ready_for_review | accept or keep one issue | `ReviewStateResponse` |
| `POST /pages/{page_number}/retry` | ready_for_review | queue a failed page to be read again by the worker; also allowed after a budget failure, with its own `page_retry_token_limit` | 202, `JobResponse` |

- A route called in the wrong job state answers 409 `job_state_conflict`.
- The two file routes use an explicit `response_class` instead of a Pydantic
  `response_model` (documented exception to conventions §3). The version in
  the URL keeps the browser from showing a cached old score.
- `GET /score.musicxml` requires `version`; a version the job doesn't have
  answers 404 `not_found`. `GET /pages/{page_number}/image` answers 409 while
  the job is `uploaded` or `preparing`; a failed job keeps its page images.
- `ReviewStateResponse`: `score_version`, `job_state`, open issues as
  `ReviewIssueResponse`s, decided count, failed page numbers, and the current
  version's `title`, `composer` and `date_text` (each nullable; WP43).
- A page whose status is not `ok` (failed, `retry_queued`, or `reading`
  during a retry) counts as missing from the score. Missing pages are the
  failed page numbers: they go to the rule checks as `failed_page_numbers`
  and each gets one `transcription_failed` page issue.
- A page with staves whose part is only a guess gets one `guessed_part` issue
  at score level, naming the page. It asks the user to check the parts and can
  be kept.
- A job whose sheet survey failed, or did not fit the sheet, gets one
  `survey_not_used` score issue without a page
  ([survey](survey.md#applied-to-the-score)).
- `ReviewIssueResponse` adds what the screen needs to the domain issue. Built by
  `review_issue_response_from_issue(issue, score)`, a named, tested
  conversion. Fields: `issue_id`, `check_name`, `level`, `target_id`,
  `page_number`, `measure_index` (from the position; the exact offset is only
  used for sorting and is not sent), `message`, `box` (from the target's
  provenance; none for page and score issues and for a part target),
  `suggested_action` (`fix`, `retry_page` or none), `fix_description` and
  `other_fix_descriptions`. A fix's edits are never sent.
- `part_label` (v3, WP74) is the part and voice the issue is about (`Alto`,
  `S/A voice 2`, `Organ staff 2, voice 3`), from `part_and_voice_of_issue`
  (`domain/review/handling/issue_place.py`); none for page and score issues and in a
  score of one part with one voice. The issue list shows it before page and
  measure.
- `part_name` (WP41, WP49) is the name of the part the issue is about,
  `null` for a page or score issue and in a score of one part. Where the open
  issues name two or more parts, the issue list offers "Part" to show one:
  its issues and those about no part; next and previous stay within them, and
  all issues show again once the part has none left.
- Issues are not stored. They are found by the rule checks and the
  [note head check](note-head-check.md) on the current version. The last check of
  each job is kept in memory and run again only when something it reads changes,
  because on a long score it takes seconds. Only score versions and decisions are
  stored.

### Types and errors

- `ScoreVersion`: NewType of int, increasing per job. Assembly makes version
  1; every accepted fix and every page retry makes the next one.
- `ReviewDecisionRequest`: `issue_id`, `kind`, `score_version` (the version the
  user was looking at) and optionally `fix_index` (1 or more for one of the
  other fixes). The decision stores the edits applied, not the index, so a
  replay after a page retry cannot pick a different fix.
- The service looks the issue up in the check of that version, running the
  checks only if the kept check is out of date, and waiting for them however
  long they take. The fix always comes from the server's issue, never from the
  browser.
- A review state is answered within about a second. If a new check takes longer,
  the answer has `is_rechecking` true, the page issues and automatic corrections
  of the current version, and the earlier check's other issues for unchanged
  bars, without their fixes. The screen asks again until the check is done.

| Situation | Error code | HTTP |
|---|---|---|
| `score_version` is not the current one, or a save lost a race | `score_version_conflict` | 409 |
| issue not open (unknown or already decided) | `issue_not_open` | 409 |
| accept on an issue without a suggested fix | `no_suggested_fix` | 422 |
| a page issue sent to `/decisions` | `use_page_retry` | 422 |
| retry of a page that is not `failed` | `page_not_failed` | 409 |

- Saving a new version is conditional on the current version, in one
  transaction with the decision (optimistic lock).
- The domain's `StaleEditError` is mapped by the service to
  `ScoreVersionConflictError` (an `OpenScoreError`); the domain never imports
  `core/`.

## Fewer cases

The review should ask only what the user has to decide. Before the issues are sorted:

- **Automatic corrections** (`domain/review/corrections/automatic/automatic_corrections.py`) are worked out from the stored score on every review, rendering and export; the stored version keeps what was read. Today: a key read wrong at a page start, where a transposing instrument shows that the key did not change (`page_key_slip`). Every note on that page whose sign matches the wrong key gets the right one, also a written accidental that happens to match it. Notes the user put there by accepting a fix stay. Undoing it is accepting its fix.
- **Handled issues** (`is_pre_corrected` or `is_settled`) are listed apart under "Handled automatically" and are not counted: corrected bars, the page key, and ties into another line or space, which no export contains. A tie into the same line with another accidental stays a case.
- **Confirmed doubts** are dropped (`confirmed_doubts.py`): a "hard to read" or note head issue whose pitch is read in two other places at the same moment, unless a fix changes the note value, goes to another octave or sounds in more places. A real mistake can be hidden this way when the other parts double the wrong pitch. A dropped doubt is therefore still listed under "Handled automatically".
- **Words from part sheets** are listed there too, one entry per sheet with the bars it filled (`part_sheets/reviewing/review_layer.py`).
- **Part sheet lines** that differ in at least 4 places and 30 % of their notes and rests are one issue (`part_sheets/reviewing/line_grouping.py`).

## Twin passages

Two voices that sing the same melody, and a passage that comes again, should
read the same. The check finds notes read one step off this way, with no AI
call. It changes nothing: it colours the note and offers the other reading.

- A passage is two or more bars in a row with at least eight note pairs. Bars
  match when the rhythm is the same and no two notes are more than one step
  apart (octaves aside); in a repeat, lines that differ by more are left out
  while at least two thirds of the bar's notes still fit. Over the whole
  passage at least three fifths of the pairs are the same note.
- A note the user has put into the score by a fix or a correction is not
  doubted, but still speaks for or against its twins.
- A repeat is judged on all voices together, so a voice read badly in the
  repeat is still found when the others show that it is a repeat.
- A note is doubted when more places on the sheet speak against it than for it.
  One against one doubts both. A note copied into two parts is one place.
- Bars with a chord in the line are not compared.

## Applying a decision

```mermaid
sequenceDiagram
    participant Screen
    participant Service as Review service
    participant Domain
    participant Storage

    Screen->>Service: decision, score version
    Service->>Storage: load score and decisions
    Service->>Domain: find the issue in the kept or a new check
    alt accept
        Service->>Domain: apply_suggested_fix
        Domain-->>Service: new Score
        Service->>Storage: save new version and decision
        Service->>Domain: run checks again
    else keep
        Service->>Storage: save decision only
        Note over Service: the score is unchanged: reuse the issues found
    end
    Service->>Service: add page issues, hide decided, sort
    Service-->>Screen: ReviewStateResponse
```

## Retrying a page

```mermaid
flowchart TD
    retry[Retry page]
    state[Job state:<br/>retrying_page]
    read[Worker reads the page again]
    assemble[Assemble all pages]
    replay[Replay accepted fixes<br/>in their original order]
    save[Save as new version]
    back[Job state:<br/>ready_for_review]

    retry --> state --> read --> assemble --> replay --> save --> back
```

- **Queueing** is one transaction: the job moves from `ready_for_review` to
  `retrying_page` (conditional update) and the page from `failed` to
  `retry_queued` (conditional update), its failure reason cleared and its
  retry recovery count reset to 0. The route answers 202 with the job.
- **Claiming:** the worker runs a queued page retry before any uploaded job,
  because the user is waiting on the review screen. Claiming moves the page
  from `retry_queued` to `reading` in one conditional update.
- **The other pages never cost a new call and never change.** Pages that are
  `ok` are loaded only from their stored AI results, in a stored-only mode
  that never calls the AI. Other failed pages are not read again; assembly
  gets them as failed pages. Only the retried page is read with the AI, with
  the page layout stored when it was prepared.
- **Parts:** staves read before keep the parts stored at the first reading, so
  ids and decisions stay valid; the retried page's staves are added
  ([part assignment](layout.md#part-assignment)).
- **Jobs read before the v3 switch** (WP72) have no stored assignment, and their
  stored results follow the old schema. A retry there fails the page with
  `internal_error`; the user uploads the sheet again.
- **Budget:** each retry run has its own budget, `page_retry_token_limit`
  (default 330000, about three attempts at the output limit). The sheet
  budget is not checked, but every attempt is still added to the job's tokens
  used.
- **Replay:** `replay_accepted_decisions(score, decisions)` (pure domain code)
  applies the stored edits of each accepted decision in decision order. The
  accepted edits are stored with each decision, so replay applies exactly
  what the user accepted, not a fix worked out again.
- Ids are stable, so accepted fixes on other pages apply again unchanged.
- A fix that no longer fits (`StaleEditError` during replay) is dropped with
  its decision: none of its edits is applied and the decision is deleted. If
  the finding is still there, its issue shows up again. Keep decisions stay.
- **One final transaction** stores the outcome: page `ok`, the next score
  version, the deleted stale decisions and the job back to
  `ready_for_review`. Until then the page stays `reading`, so a crash at any
  point (also after the page was read) leaves it to
  [crash recovery](jobs-and-storage.md#worker), which queues it again. The
  AI result was stored at once, so the re-run reads it for free.
- **The retried page fails again:** the page goes back to `failed` with the
  new reason and the job returns to `ready_for_review`; no new version.
- **Unexpected error** during a retry, including a read page whose stored
  result is gone (for example after a model or prompt change): the page
  fails with `internal_error` and the job returns to `ready_for_review` with
  its score and decisions unchanged. A retry never fails the whole job. The
  log gets the job id, page number and error type only. Known limit: the
  retried page also uses its own stored result when it has one (that makes
  the re-run after a crash free), so a stored result that the conversion
  rejects fails every retry of that page until the code is fixed.
- While a page is being retried, decisions answer 409; the
  screen shows "Page 3 is being read again".

## No finishing

There is no "Finish review" (removed with the [workspace redesign](../workspace.md), migration
0020 reopened the finished jobs). A read job stays `ready_for_review`.

- A [pre-corrected bar](rule-checks.md#pre-correction) is exported as
  corrected, also where the user never looked at it. The review marks it
  "Corrected automatically": it offers Keep and the other readings, not Accept.
  Until the user decides on it, the notes and rests of the corrected voice are
  orange in the drawn score (the selected issue stays magenta) and in the PDF.
  (Since the [workspace redesign](../workspace.md#colours) the orange is only drawn while
  "Show automatic changes" is ticked, which it is at first.) The review state lists them in `corrected_element_ids`; measure ids are of no
  use here, because Verovio draws one measure across all parts.
- The score can be downloaded at any time. A failed page is named beside the download links as
  missing.

## Open

- A preview of the suggested fix inside the rendered score.
- Whether a user can re-upload a corrected MusicXML file.
