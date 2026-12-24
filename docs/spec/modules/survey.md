# Module: sheet survey

[Back to overview](../README.md) · Roadmap: [sheet survey](../roadmap/sheet-survey.md), [work packages](../roadmap/v2-work-packages.md#add-on-sheet-survey) · Related: [transcription](transcription.md)

A cheap first look at a sheet before its notes are read: title, composer and
date, who sings or plays each staff, and which kinds of notation are used. Why
and how it is used is on the [roadmap page](../roadmap/sheet-survey.md).

Built so far: the output schema, the prompt, the survey types (WP50), the AI
call and its stored answers (WP51), and the [worker step](#in-the-worker)
(WP53), and the score uses the answer ([below](#applied-to-the-score), WP60).

## In the worker

After the pages are prepared, the job is `surveying`
(`services/survey/sheet_survey_step.py`):

- It surveys one page: the first on which image analysis found staves, so a
  title page or preface is passed over, else page 1.
- The key of the stored answer is saved in `jobs.survey_key`. The call's tokens
  count toward the job's sheet budget and its cost.
- **A survey never blocks the job.** Whatever goes wrong, only the error type
  is logged, the job has no `survey_key` and the sheet is read without a
  survey.

## Applied to the score

When all pages are read, `domain/parts/assignment/sheet_description.py` applies the survey:

- **Metadata:** title, composer and date from the survey win over those read
  with the pages. A page retry applies them again.
- **Parts:** used only when the survey lists as many staves as the sheet's
  first system has. A staff with two performers is split into two parts, except
  where both are the same instrument, such as two horns or a piano listed twice;
  that staff stays
  one part named after the instrument. A split staff for which the survey names
  only one performer keeps its part names. A part
  takes its name and its voice or instrument from the performer on its staff of
  the first system; parts of one name are numbered. An unknown performer leaves
  the part as it was.
- **Told to the user:** when the call failed or the staff counts differ, a
  score issue `survey_not_used` says so. It can be kept.
- Braces make one part only as described under "One instrument on several staves" below.

## Reading choice

What the user confirms about a sheet is a `ReadingChoice`
(`domain/sheet/reading_choice.py`), stored per job in `reading_choices`: per staff of
the first system one or two performers (name, voice or instrument), whether a
shared staff is split (the default for singers) or joined (the default for two
players of one instrument), whether it is skipped, and
whether it is one instrument with the staff above; plus title, composer, date
and the lyrics language.

- **Transposing instruments** (WP116, first half). A performer who plays an
  instrument may have an `instrument_key` ("Horn in F"). The survey's answer
  to the screen reads it from the staff's printed label
  (`instrument_key_from_label`); on the screen the user can change it for
  clarinet, bass clarinet, trumpet, horn, flugelhorn and saxophone.
  `transposition_of_instrument` turns instrument and key into the part's
  [transposition](score-model.md#transposing-parts). Without a key these
  instruments sound as written; piccolo, double bass, contrabassoon, guitar
  and English horn transpose without one. The label also gives the key where a
  sheet is read without a confirm step. Two
  players in one part keep instrument and transposition only when both are the
  same; soprano and baritone saxophone are not told apart from alto and tenor.
- **Two players on one staff** (WP118). Two performers of the same instrument,
  such as two horns, start as one joint part; the user can split them. On the
  confirm screen it is named after both (`Horn 1/Horn 2`), without one after
  the instrument. Two
  singers still start as two parts. Without a confirm step the same holds: a
  staff with two voices whose label names an instrument stays one part.
- **One instrument on several staves** (WP61). A run of joined staves becomes
  one part (`StaffChoice.keyboard_group`), named after its top staff. Staves the
  user left apart are not grouped by their brace. The survey pre-fills two
  staves as joined when they are in one brace group and their performers and
  printed labels name one instrument that a single player reads on several
  staves: piano, organ, harpsichord, harp, harmonium, celesta or accordion
  (`staff_numbers_joined_to_staff_above`). Other braced pairs, such as two
  violins, are separate players; the user can join them. The same rule applies
  where the sheet is read without a confirm step. Staves with two parts cannot
  be joined. Choices stored before WP61 say nothing
  (`is_joined_to_staff_above` is null), so brace and label decide as before.

- It **wins over the survey** and the page labels. Title, composer and date are
  taken exactly as confirmed, so a removed title stays empty.
- Its staves are used only when it lists as many as the sheet's first system
  has; else the parts stay as read and `survey_not_used` says so.
- A skipped staff is left out of the score. The reading prompt says not to read
  its notes ([transcription module](transcription.md#the-confirmed-choice-in-the-prompt)).
- The lyrics language is stored only (used from v4).
- The confirm screen (`/jobs/<job id>/check`) creates it. It shows the surveyed page beside
  the pre-filled answers; per staff the user names the performers, picks voice
  or instrument, leaves the staff out, splits it into two or keeps both in one
  part. The upload's tick "Check title and parts before reading" is on by default.
- `JobResponse.has_reading_choice` says that a waiting job is confirmed, so the
  start page keeps polling it.

## Surveying a page

```mermaid
flowchart TD
    caller[Worker or evaluation<br/>chooses the page]
    service[SheetSurveyService<br/>survey_page]
    store[(stored_surveys)]
    stage[run_survey_stage]
    loop[run_stage_call<br/>retries, budget, validation]
    client[LLM client]
    survey[/PageSurveyResult/]

    caller --> service
    service -- "1. look up" --> store
    service -- "2. if not stored" --> stage --> loop --> client
    service -- "3. save new answer" --> store
    service --> survey
```

| Part | Where |
|---|---|
| Service | `services/survey/sheet_survey.py` |
| Stage | `llm/survey/stage.py` |
| Retry loop, neutral about the stage | `llm/calls/stage_call.py` |
| Settings | `llm/survey/settings.py` |
| Key and record, conversions | `domain/jobs/stored_surveys.py`, `llm/survey/stored_results.py` |
| Repository | `storage/repositories/stored_survey_repository.py` |

- **Input:** `PageSurveyRequest` (job id and page number for the logs, page
  PNG, `SurveySettings`, `SheetBudget`).
- **Result:** `PageSurveyResult` with the `SheetSurvey`, the key its answer is
  stored under, the provenance of the call (tokens and duration, for its cost)
  and whether the answer was stored before.
- **Budget:** the call counts toward the sheet's
  [`SheetBudget`](transcription.md#transcription-stage): asked before every
  attempt, and the tokens of every attempt are recorded, failed ones too. A
  stored answer costs nothing.
- **Retries** follow the rules of the
  [transcription stage](transcription.md#transcription-stage): timeouts,
  connection and server errors, rate limits and invalid output are tried again
  with doubling waits;
  refusals, rejected requests and truncated output are raised at once. The
  service passes the errors on; what a failed survey means for the job is the
  caller's decision (WP53).

### Settings

All with the prefix `OPENSCORE_SURVEY_`:

| Setting | Default | Note |
|---|---|---|
| `MODEL` | `gpt-6-luna` | OpenAI's cheapest current model with image input and structured output; whether it is good enough is assumption [A15](../roadmap/assumptions.md) |
| `TEMPERATURE` | empty | empty means not sent, for reasoning models that reject it |
| `REASONING_EFFORT` | `medium` | empty means not sent; at `low`, the default model often read braced choir staves as a piano (one page tried, 2026-12-22) |
| `MAX_OUTPUT_TOKENS` | 8000 | reasoning tokens included |
| `TIMEOUT_SECONDS` | 120 | per attempt |
| `MAX_ATTEMPTS` | 3 | the first one included |
| `RETRY_BASE_DELAY_SECONDS` | 2 | doubles before each further retry |

The price per model in `OPENSCORE_LLM_MODEL_PRICES` covers the survey model
too. The evaluation report shows the cost of the survey once it runs there
(WP59).

### What is stored

One row per `SurveyCacheKey` in `stored_surveys` (migration 0011): image hash,
provider, model, temperature, prompt version, schema version and reasoning
effort. The row holds the validated AI output as JSON text, the call time, the
tokens and the duration of the successful attempt.

- The AI output is stored, not the `SheetSurvey`, so a fix in the conversion
  needs no new paid call. It is validated again when read; one that no longer
  fits the schema fails that page until the schema version, prompt version or
  settings change.
- The primary key is the canonical JSON text of the key (`survey_key_text`),
  as for [transcriptions](transcription.md#what-is-stored).
- Invalid output is never stored. If two runs survey the same page at once, the
  first answer stored is kept, and both runs return it. So the key in the
  result always leads to the survey in the result.

## From the AI output to the survey

```mermaid
flowchart LR
    prompt[/Prompt survey/v4/]
    output[/SheetSurveyOutput/]
    convert[sheet_survey_from_output]
    survey[/SheetSurvey/]

    prompt -- "one page image" --> output --> convert --> survey
```

| Part | Where |
|---|---|
| Prompt | `llm/prompts/survey/v4.md` |
| Output schema (Pydantic), `SURVEY_SCHEMA_VERSION = 4` | `llm/survey/output_schema.py` |
| Conversion | `llm/survey/survey_conversion.py` |
| Survey types (dataclasses) | `domain/sheet/sheet_survey.py` |
| `Instrument` | `domain/score/basics/instrument.py` |

`OutputModel`, the base model of the schemas of all stages, is in
`llm/calls/output_model.py`.

## Survey types

```mermaid
classDiagram
    class SheetSurvey {
        metadata
        staves
        features
    }
    class SurveyStaff {
        staff_number
        printed_label?
        performers
        brace_group?
        is_pedal
        clef?
        confidence
    }
    class SurveyPerformer {
        performer_kind
        voice_type?
        instrument?
    }
    class SurveyFeatures {
        has_lyrics
        has_dynamics
        has_two_voices_on_a_staff
        has_chords
        lyrics_language?
    }
    SheetSurvey *-- SurveyStaff
    SheetSurvey *-- SurveyFeatures
    SurveyStaff *-- "1..2" SurveyPerformer
```

The fields per staff are explained in
[parts and instruments](../roadmap/sheet-survey.md#parts-and-instruments).

- **One page, its first system.** `staves` holds the staves of the page's
  first system, numbered 1, 2, ... from the top; it is empty for a page without
  staves. Metadata and features describe the whole page. Which page was
  surveyed is known to the caller, not to the survey.
- **Performers.** The AI answers with one of three shapes, so a voice can't
  have an instrument: `voice` with a `voice_type` (null for a voice that is none
  of the four, such as a baritone), `instrument` with an `Instrument` (`other`
  when it is not in the list), or `unknown`.
- **Instruments.** `Instrument` lists common choir accompaniment and orchestra
  instruments. Sizes and tunings (clarinet in A, alto recorder) are no
  instruments of their own; the printed label keeps the exact name.
- **Brace groups.** The staves of one group must be neighbours.
- **Organ pedal.** A pedal staff outside the brace, right below a brace group,
  joins that group. Our code does this, so the AI only reports what is drawn. A
  pedal staff with no brace group above it can't join anything and is invalid.
- **Invalid output.** Split brace groups, a pedal staff that can't join a group, and
  skipped or repeated staff numbers fail the schema's validation, so the stage
  treats them like any invalid output: retried, never stored.
- **Lyrics language.** `lyrics_language` (`german`, `latin`, `english`, `italian`,
  `french`, `other`) is the language most of the words are in, or none without
  lyrics or when it can't be told. A language named for a page without lyrics is
  dropped. The confirm step will let the user correct it; reading lyrics
  ([v4](../roadmap/v4-text-and-expression.md)) will use it.
- **Metadata** uses `PageMetadata`, like a page that was read. Blank text counts
  as not printed.
