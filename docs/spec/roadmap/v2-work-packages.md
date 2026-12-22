# v2 work packages

[Back to v2](v2-several-parts.md) · [Back to roadmap](README.md) · [v1 packages](../work-packages.md)

[v2](v2-several-parts.md) split into packages, in the same format and process
as the [v1 packages](../work-packages.md#how-a-package-is-done): one package
= one feature = one PR, under about 400 changed lines with tests, reviewed by
the code-reviewer agent against the conventions and the pages it names.
**Each package also updates the module spec it changes** (named in the
"Implements" column), in the same PR.

## Design decisions for v2

Settled here so packages can start; each can be revisited after the first
evaluation run.

- **Whole pages first.** v2 reads one page per call, as v1 does, and tells
  the AI the layout it must fill. Reading per system crop comes only if the
  evaluation shows whole pages are not good enough ([A1](assumptions.md)).
- **Order: layout, read, assign.** Image analysis finds systems, staves and
  bar lines. The prompt states the systems and the staves per system, but
  **not** the measure counts, so the check "measures read = bar lines found"
  stays meaningful. The AI reads each staff and the part labels printed at
  the first system. Our code then assigns staves to parts.
- **Layout from image analysis.** Staves come from the existing
  `find_staves` (`app/imaging/staff_lines.py`); systems and bar lines are
  found the same way, without AI ([A2](assumptions.md)). Pixel work lives in
  `app/imaging/`, the typed `PageLayout`, `SystemLayout`, `StaffLayout` and
  `BarLinePosition` (boxes relative to the page, like `BoundingBox`) in
  `app/domain/layout.py`. The layout of each page is **stored with the
  page**, so checks can read it on every review run.
- **Every system shows every part, one staff each.** Part *k* is the *k*-th
  staff of every system. Names come from the first system's labels
  (`Soprano`, `S.`), else `Part 1`, `Part 2`, ... A page whose systems have
  different staff counts gets a page issue; without a usable layout the page
  is read without a layout hint and the AI's own staff numbering is used.
  Parts left out of a system come in [v3](v3-shared-staves.md), which maps
  parts per system by labels, clefs and the previous system. That also
  settles the [layout open points](../modules/layout.md#open-points) on a
  system, or a first system, that leaves out a resting part. Until then such
  systems are mapped by position and marked as guesses.
- **Unequal measure counts.** A `Score` needs the same measure count in
  every part. Where one staff of a system has fewer measures than the
  others, page conversion (WP33) pads it **at the end of that staff in that
  system** with empty measures whose `Provenance.origin` is `padded` (box: the
  column at the staff's height, from the read measures; the layout's staff box
  once WP48 has it); a check flags them.
- **Element ids.** Format as in v1 (`P2-pg3-m5-v1-e4`). The measure number
  on a page counts measure *columns* after padding, so the n-th measure of
  every staff on a page has the same number, and ids line up across parts.
- **Versions.** Prompt `transcription/v3` and output schema version 3 (v2 of
  both exist already). The stored-result cache key gains a
  `layout_hint_hash` (hash of the layout sent in the prompt, empty without
  one), so a changed layout never reuses an answer given for another layout.
  Every stored page is read again once, on purpose.
- **Switch-over.** The new schema, page type, prompt and assembly are built
  beside the v1 path (packages 33 to 36). Package 37 switches the live
  pipeline in one step, so prompt and schema never mismatch.
- **Metadata.** The page output gains nullable `title`, `composer` and
  `date_text`, filled where printed; `score_metadata_from_page_output` takes
  the first non-empty value from the lowest page. Editing metadata in the
  review is not in v2.
- **Not in v2** (v2.x, after the evaluation run): a review fix for layout
  issues (pick staff count or part mapping, read again), `Part.abbreviation`,
  runner options for system crops (A1) and double reading (A8).

## Order

```mermaid
flowchart TD
    w1[Wave 1<br/>26 Evaluation runner, 31 Systems, 40 Voice ranges,<br/>43 Model fields, 45 Parallel pages]
    w2[Wave 2<br/>32 Bar lines, 33 Multi-staff output, 44 Evaluation with parts,<br/>46 Timing in report]
    w3[Wave 3<br/>34 Prompt with layout, 35 Part assignment, 47 Stored layout]
    w4[Wave 4<br/>36 Multi-part assembly]
    w5[Wave 5<br/>37 Switch the pipeline to parts, 42 Export with parts]
    w6[Wave 6<br/>38 System issues]
    w7[Wave 7<br/>39 Alignment check, 41 Review API with parts,<br/>48 Cross-part checks]
    w8[Wave 8<br/>49 Review screen with parts]

    w1 --> w2 --> w3 --> w4 --> w5 --> w6 --> w7 --> w8
```

## Packages

| # | Package | Implements | Needs |
|---|---|---|---|
| 26 | **Evaluation runner** (the v1 package, not built yet): command-line run over the evaluation set, rule checks, report | [evaluation module](../modules/evaluation.md) | none (14, 17, 18 merged) |
| 31 | **Systems on a page**: `app/domain/layout.py` types; `page_layout_from_staves` groups the staves of `find_staves` into systems (a bar line joining staves, else a gap larger than the usual gap between staves); tests on synthetic pages; creates the module page `docs/spec/modules/layout.md`, which 32, 35 and 47 extend | [new model levels](pipeline.md#new-model-levels), [A2](assumptions.md) | none |
| 32 | **Bar lines**: bar line positions per staff (vertical strokes the height of a staff, joined across a system where drawn so); `BarLinePosition`; measure count per staff | layout module page (from 31) | 31 |
| 33 | **Multi-staff output**: output schema version 3 (`staves`: system number, staff number in the system, printed part label, measures; nullable `title`, `composer`, `date_text`); new page type `MultiStaffPage` in `domain/pages.py`; `multi_staff_page_from_ai_output` with padding and column numbering; `require_ai_output_converts` for v3; built beside the v1 path, not live | [transcription module](../modules/transcription.md#output-schema) | 43 |
| 34 | **Prompt with layout**: prompt `transcription/v3`; `PageTranscriptionRequest` gains an optional `PageLayout`; the prompt states systems and staves per system, not measure counts; `layout_hint_hash` in `TranscriptionCacheKey` with migration (also in the page retry's key); not live | [transcription module](../modules/transcription.md#what-is-stored) | 31, 33 |
| 35 | **Part assignment**: `StaffAssignment`, `staff_assignments_from_pages` (staff position to part, names from first-system labels, fallback names), page issue data when staff counts differ between systems | layout module page (from 31), [pipeline checks](pipeline.md#checks-per-checkpoint) | 33 |
| 36 | **Multi-part assembly** (domain only): `assemble_score_from_multi_staff_pages` builds one `Part` per assigned part with the same measure indexes, ties into failed pages dropped per part, metadata via `score_metadata_from_page_output` | [conversion and assembly](../modules/transcription.md#conversion-and-assembly) | 35 |
| 37 | **Switch the pipeline to parts**: page preparation finds the layout of each page and stores it (47); `transcribe_sheet_pages` gets it with the page and sends prompt v3 with schema 3, builds the stored-result key of reading and page retry with `multi_staff_cache_key` and the layout that was sent (34), assembles with 36; `sheet_readability_of_pages`, worker and page retry move to `MultiStaffPage` (a retry sends the stored layout and assigns parts again over all read pages: staves read before keep their part and ids, names can change, a part can be added); v1 path removed | [transcription stage](../stages/3-transcription.md), [page retry](../modules/review.md#retrying-a-page) | 34, 36, 45, 47 |
| 38 | **System issues**: `IssueLevel.system`, optional `region` box on `ReviewIssue`, `CheckContext` gains the stored page layouts (additive); a page issue per `StaffCountMismatch` (35) that says the part mapping of the differing systems is a guess | [issues and fixes](../modules/rule-checks.md#issues-and-fixes), [a checkpoint](pipeline.md#a-checkpoint) | 37 |
| 39 | **Alignment check**: notes that sound together in different staves of a system sit at about the same x position; flags the measure where the first one is off; threshold as a setting | [pipeline checks](pipeline.md#checks-per-checkpoint), [A4](assumptions.md) | 38 |
| 40 | **Voice ranges**: `VoiceType` (soprano, alto, tenor, bass) from the part name; `check_extreme_pitch` also flags notes outside the voice type's usual range; unknown names keep today's ledger-line check | [rule checks](../modules/rule-checks.md) | none |
| 41 | **Review API with parts**: `ReviewIssueResponse` gains part id and name, level `system` and `region`; the issue box uses `region` when set | [review API](../modules/review.md#api) | 38 |
| 42 | **Export with parts**: MusicXML with one part per `Part` and its name; MIDI one track per voice line (as today), named after its part (with ", voice n" when the part has several); title, composer and `date_text` in MusicXML `work`, `identification` and `credit` | [export module](../modules/export.md) | 36, 43 |
| 43 | **Model fields for v2**: `Score.date_text`, `Provenance.system_number`, `Provenance.origin` (StrEnum `read`, `padded`; default `read`), all optional; stored score round trip (new optional fields keep the format version); date shown in the review title row | [score model module](../modules/score-model.md) | none |
| 44 | **Evaluation with parts**: answer keys with several parts (one staff and voice each); lines paired by part position and voice number; report per part and in total, plus part mapping correct per system | [evaluation module](../modules/evaluation.md) | 26 |
| 45 | **Parallel pages** (approved by Andreas, 2026-12-21; reverses the v1 decision "one page at a time"): `transcribe_sheet_pages` reads up to `OPENSCORE_TRANSCRIPTION_PARALLEL_PAGES` pages at once (default 3); progress and stored results per page unchanged; budget can overshoot by up to that many calls | [transcription module](../modules/transcription.md#reading-pages-in-parallel), [speed and cost](sheet-survey.md#speed-and-cost) | none |
| 46 | **Timing in the report**: `TranscriptionRecord` stores the call's duration (migration); the report gives seconds and tokens per page, and cost per page from per-model prices in settings; one run per setup, chosen by command-line overrides | [benchmarking](assumptions.md#benchmarking-cost-and-quality) | 26 |
| 47 | **Stored page layout**: `PageLayout` as JSON on the page row (layout format version, migration), repository read and write | [jobs and storage](../modules/jobs-and-storage.md#data) | 31, 32 |
| 48 | **Cross-part checks**: padded measures (the low-confidence, measure-duration and missing-start-signatures checks skip them and the tie check skips ties into them, so one gap is one issue; their box takes the staff's height from the stored layout, with a fallback where the systems or staves read differ from the layout's); measures per staff vs the layout's `measure_count`, only where `bar_lines_were_searched`; staves of a system have the same number of bar lines; key and time signatures agree across parts; clef and key at a system start match the part's previous ones | [pipeline checks](pipeline.md#checks-per-checkpoint) | 38 |
| 49 | **Review screen with parts**: issue list shows the part name and filters by part; rendered score shows all parts; highlight in the right staff; region highlight for system issues; tests with a two-part sample | [v2 review screen](v2-several-parts.md#review-screen) | 41, 42 |

## When v2 is done

All packages merged, then an evaluation run on 3 to 5 open-score choir
sheets with answer keys from Andreas, against the
[exit criteria](v2-several-parts.md#evaluation-and-exit-criteria). That run
measures whole-page reading, staff detection (staff and measure counts
against the answer keys, [A2](assumptions.md)), part mapping (A3) and the
alignment check (A4). Its numbers decide the v2.x list: system crops (A1),
double reading (A8) and the layout fix in the review.

## Add-on: sheet survey

The [sheet survey](sheet-survey.md) ("step 0"): metadata, the staff list with
the voices or instrument on each staff, and an optional confirm step where
the user corrects them, skips staves and splits or joins shared staves. Andreas wants to test it (2026-12-21), so
it follows the v2 pipeline switch (37) instead of waiting for the v2
evaluation run.

```mermaid
flowchart TD
    s1[Survey wave 1<br/>50 Survey output and prompt]
    s2[Survey wave 2<br/>51 Survey stage, 52 Voice and instrument on parts]
    s3[Survey wave 3, 53 after 37<br/>53 Survey in the worker, 54 Instruments in the export]
    s4[Survey wave 4<br/>59 Survey in the evaluation, 60 Survey applied to the score]
    s5[Survey wave 5<br/>55 Reading choice and resume]
    s6[Survey wave 6<br/>56 Confirm step API, 58 Skipped parts]
    s7[Survey wave 7<br/>57 Confirm screen]
    s8[After v3 reads shared and grand staves<br/>61 Split or joint, keyboard groups]

    s1 --> s2 --> s3 --> s4 --> s5 --> s6 --> s7 --> s8
```

| # | Package | Implements | Needs |
|---|---|---|---|
| 50 | **Survey output and prompt**: `SheetSurveyOutput` (metadata: title, composer, date; `SurveyStaffOutput` per staff position with label, one or two performers (performer kind, voice type or instrument), brace group, clef, confidence; features), prompt `survey/v1`, `Instrument` StrEnum, `SheetSurvey`/`SurveyStaff`/`SurveyPerformer` and `sheet_survey_from_output` (AI output only; which page was surveyed is the caller's input) | [parts and instruments](sheet-survey.md#parts-and-instruments), [model levels](sheet-survey.md#model-levels) | 40, 43 |
| 51 | **Survey stage**: one call with `OPENSCORE_SURVEY_*` settings (model, reasoning effort, token limit, timeout), bounded retries, tokens count toward the `SheetBudget`; stored under its own cache key (with temperature) in a `stored_surveys` table (migration) | [the spec](sheet-survey.md#the-spec), [jobs and storage](../modules/jobs-and-storage.md#data), [transcription module](../modules/transcription.md#transcription-stage) | 50 |
| 52 | **Voice and instrument on parts**: optional `Part.voice_type` and `Part.instrument` (at most one set), stored score round trip; voice range check uses `voice_type`, name fallback only when neither is set | [score model module](../modules/score-model.md), [rule checks](../modules/rule-checks.md), [parts and instruments](sheet-survey.md#parts-and-instruments) | 50 |
| 53 | **Survey in the worker**: `JobState.surveying` (migration, a running and recovered state with the recovery limit, frontend label and tone); surveys the first page where `find_staves` finds staves (page 1 if none); `jobs.survey_key` links the job to its survey | [the spec](sheet-survey.md#the-spec), [jobs and storage](../modules/jobs-and-storage.md#worker) | 37, 51 |
| 60 | **Survey applied to the score**: `score_metadata_from_survey` (survey metadata wins over page metadata); parts take names, voices and instruments from the survey when its staff count matches the layout (shared staves and brace groups are used once v3 reads them, see 61), else a score-level issue | [parts and instruments](sheet-survey.md#parts-and-instruments) | 52, 53 |
| 54 | **Instruments in the export**: MusicXML `score-instrument` and the General MIDI program per part, from `Part.instrument` (voices keep the choir program) | [export module](../modules/export.md) | 42, 52 |
| 55 | **Reading choice and resume**: `ReadingChoice` dataclass (per staff: performer names, voice or instrument, skip, and for shared staves split or joint; metadata) and its `reading_choices` table and repository (migration); upload flag `check_parts_first` (job column); `JobState.awaiting_choice` (migration, frontend label and tone, holds no worker, not recovered); the worker claims an `awaiting_choice` job once its choice is stored; `score_parts_and_metadata_from_choice` applies names, voices, instruments and metadata at assembly (choice over survey over page labels) | [jobs and storage](../modules/jobs-and-storage.md), [parts and instruments](sheet-survey.md#parts-and-instruments) | 60 |
| 56 | **Confirm step API**: `GET /jobs/{id}/survey`; `POST /jobs/{id}/reading-choice` with the Pydantic `ReadingChoiceRequest` and `reading_choice_from_request` into 55's `ReadingChoice`; 409 when the job is not waiting | [the spec](sheet-survey.md#the-spec), [jobs and storage](../modules/jobs-and-storage.md#api) | 55 |
| 57 | **Confirm screen**: the tick "check parts first" at upload; a job in `awaiting_choice` opens a screen with metadata and the staff list (performer names, voice or instrument, skip; for a shared staff a split/joint switch once 61 is merged), pre-filled from the survey, and a "Start reading" button | [the spec](sheet-survey.md#the-spec), [visual design](../visual-design.md) | 56 |
<<<<<<< HEAD
| 58 | **Skipped parts**: `reading_scope_from_choice` keyed on staff positions (part ids stay positional, so a skipped P3 is just absent; from v3 skipped parts are read and dropped after assignment, see [v3 packages](v3-work-packages.md)); the next prompt version names the staves to leave out (a new prompt version, so it is in the cache key anyway); `reading_scope` in `TranscriptionCacheKey` and the page retry's key (migration); padding, part assignment and the staff-count issue ignore skipped positions | [the spec](sheet-survey.md#the-spec), [transcription module](../modules/transcription.md#what-is-stored) | 55 |
| 59 | **Survey in the evaluation**: the survey runs on each evaluation sheet; part names and instruments come from the answer key's MusicXML (`part-name`, `score-instrument`), mapped to `Instrument` with 54's table; the report gives metadata and part list accuracy (assumption A15) | [evaluation module](../modules/evaluation.md), [assumptions](assumptions.md) | 44, 51, 54 |
| 61 | **Split or joint and keyboard groups**: the confirmed `ReadingChoice` fills v3's `StaffLayoutChoice` (split or joint per shared staff, keyboard group, skip), which the assignment uses; without a choice the defaults apply (split, brace group as one part); the confirm screen shows the split/joint switch | [parts and instruments](sheet-survey.md#parts-and-instruments), [v3 packages](v3-work-packages.md) | 57, v3 72 and 76 |
=======
| 58 | **Skipped parts**: `reading_scope_from_choice` keyed on staff positions (part ids stay positional, so a skipped P3 is just absent); the next prompt version names the staves to leave out (a new prompt version, so it is in the cache key anyway); `reading_scope` in `TranscriptionCacheKey` and the page retry's key (migration); padding, part assignment and the staff-count issue ignore skipped positions | [the spec](sheet-survey.md#the-spec), [transcription module](../modules/transcription.md#what-is-stored) | 55 |
| 59 | **Survey in the evaluation**: the survey runs on each evaluation sheet; part names and instruments come from the answer key's MusicXML (`part-name`, `score-instrument`), mapped to `Instrument` with 54's table; the report gives metadata and part list accuracy (assumption A15) | [evaluation module](../modules/evaluation.md), [assumptions](assumptions.md) | 44, 51, 54 |
| 61 | **Split or joint and keyboard groups**: `score_parts_and_metadata_from_choice` turns a shared staff into two parts (split, default) or one part with voices 1 and 2 (joint), and a brace group into one keyboard part over several staves; with no confirmed choice it applies the defaults (split, brace group as one part) in 60's path; the confirm screen shows the split/joint switch | [parts and instruments](sheet-survey.md#parts-and-instruments), [v3 model changes](v3-shared-staves.md#model-changes) | 57, v3 packages for shared staves and grand staves |
>>>>>>> origin/main

The voice or instrument of each part reaches the score and the export with
53, 54 and 60; Andreas can test the survey without the confirm step as soon
as those are merged.
