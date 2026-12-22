# Module: transcription

[Back to transcription stage](../stages/3-transcription.md) · [Back to overview](../README.md)

How one page image becomes a `MultiStaffPage`, and how pages become one
`Score`. The flow with stored results, budget and retries is on the
[stage page](../stages/3-transcription.md); this page covers the parts and
the data.

## Parts and where they live

```mermaid
flowchart TD
    service[Transcription service<br/>services/]
    store[Stored results<br/>storage]
    stage[Transcription stage<br/>llm/transcription/]
    client[LLM client interface<br/>llm/client.py]
    openai[OpenAI provider<br/>llm/providers/]
    assembly[Page assembly<br/>domain/multi_part_assembly.py,<br/>assembly.py]

    caller[Worker or<br/>evaluation runner]

    caller --> service
    caller --> assembly
    service --> store
    service --> stage --> client --> openai
```

| Part | Job | Knows about |
|---|---|---|
| Transcription service | per page: look up a stored result or run the stage, store new results; assign the staves to parts and convert; say whether the sheet is readable. The caller (worker, evaluation runner) assembles | stage, storage |
| Transcription stage | build the request from the versioned prompt; own the retry loop, checking the sheet budget before every attempt; validate the output | client, output schema |
| LLM client interface | one attempt of one call for any provider, with a timeout; reports usage | nothing music-specific |
| OpenAI provider | the only place that imports the OpenAI SDK | client interface |
| Page assembly | joins pages into a `Score` and gives measures their index | score model and page types (pure, no I/O) |

Dependency direction: `services -> llm -> domain`. `llm` may import the score
model; `domain` never imports `llm`. (Added to conventions §2.)

## LLM client interface

```mermaid
classDiagram
    class LlmRequest {
        model
        temperature
        reasoning_effort
        prompt_version
        instructions
        page_image
        output_schema_name
        output_json_schema
        max_output_tokens
        timeout_seconds
    }
    class LlmImage {
        media_type
        data
    }
    class LlmResponse {
        output_text
        usage
    }
    class LlmTokenUsage {
        input_tokens
        output_tokens
    }
    class LlmCallProvenance {
        provider
        model
        prompt_version
        timestamp
        input_tokens
        output_tokens
        call_duration_seconds
    }
```

- `LlmClient` is a protocol: `async complete(request) -> LlmResponse`, plus
  its `provider`. One attempt, no retries inside (the OpenAI SDK's own retries
  are off).
- `page_image` is an `LlmImage` (media type and bytes), so the client stays
  music-agnostic; the stage builds it from the page PNG.
- `output_json_schema` is generated from the Pydantic output model, typed as
  `Mapping[str, JsonValue]`, and named by `output_schema_name`. The OpenAI
  provider asks for strict structured output, so the stage's schema must be
  strict-compatible (no extra properties, every field required).
  `output_text` is the raw JSON string; the stage validates it with
  `model_validate_json`. No untyped dicts cross the interface.
- Errors: `TransientLlmError` (timeout, connection error, server error, rate
  limit, unreadable answer), `LlmRefusalError` (the model refused, or the
  content filter stopped the output), `LlmRequestRejectedError` (any other
  4xx: bad key, unknown model, schema rejected; also a 429 for a used-up
  quota, since waiting won't help) and `LlmOutputTruncatedError` (output hit
  `max_output_tokens`). All subclass `LlmCallError` and carry the token usage
  of the failed attempt as `LlmTokenUsage`, so every token counts toward the
  sheet budget.
- The API key comes from config (`OPENSCORE_OPENAI_API_KEY`); creating the
  client without one raises `LlmNotConfiguredError`.
- Temperature is not sent by default, because the default reader (a reasoning
  model) rejects the parameter; for a model that accepts it, it is set to 0.
  Model, temperature, token limits, timeout, retry count and
  the sheet budget come from config (`pydantic-settings`).
- Logged per call by the client: provider, model, tokens and outcome. The
  stage logs job and page around each attempt, since the client doesn't know
  them. Never logged: the prompt, the image, the output (sheet contents).

## Transcription stage

- Input: `PageTranscriptionRequest` (job id and page number for the logs, page
  PNG, page layout or none, `TranscriptionSettings`, `SheetBudget`).
- `run_transcription_stage(request, client) -> StoredTranscription`, in
  `llm/transcription/stage.py`. The prompt is `transcription/v3`.
- The retry loop lives here. Before each attempt it asks the `SheetBudget`;
  after each attempt, successful or not, it records the tokens used. Retries
  happen on `TransientLlmError` and invalid output, with exponential backoff
  (the base delay, doubled before each further retry), bounded by config.
  Refusals, rejected requests and truncated output are raised at once.
- Valid output means it matches the schema **and** converts into a page of
  the score model (`require_multi_staff_output_converts`, checked before the result
  is returned or stored). Output the score model rejects is invalid output:
  retried, never stored, so one bad answer can't block its page.
- Raises `InvalidLlmOutputError` or `SheetBudgetExceededError` when it gives
  up, or the last `TransientLlmError`. Invalid output is logged by location
  and error type only; the error doesn't chain the `ValidationError`, whose
  text holds the invalid values.
- `SheetBudget` is a protocol (`has_tokens_left()`, `record_usage(usage)`), so
  the worker decides where the count lives (tokens used per job in the
  database). `InMemorySheetBudget(token_limit, tokens_already_used)` counts in
  memory. An attempt may start while any token is left, so every call running
  when the limit is reached can overshoot it: up to one call per page read at
  once. The limit stops runaway costs, it is no exact cap.
- `StoredTranscription`: output, schema version, `LlmCallProvenance` (in
  `llm/call_provenance.py`, shared by all stages). Its tokens and
  `call_duration_seconds` (from sending the request to the answer, measured by
  the stage) are those of the successful attempt; failed attempts count in the
  budget. The duration is `None` only for answers stored before it was recorded.
- Settings (`OPENSCORE_` prefix): `TRANSCRIPTION_MODEL` (default
  `gpt-6.2-sol`), `TRANSCRIPTION_TEMPERATURE` (empty, which means
  not sent, because `gpt-6.2-sol` rejects it; 0 for models that accept it:
  `LlmRequest.temperature` is `float | None` and the provider leaves out `None`),
  `TRANSCRIPTION_REASONING_EFFORT` (empty, which means not sent and the model's
  default applies; `none`, `minimal`, `low`, `medium` or `high` trade reading
  care for time and cost: `LlmRequest.reasoning_effort` is a `ReasoningEffort`
  or `None`, sent to OpenAI as `reasoning.effort`),
  `TRANSCRIPTION_MAX_OUTPUT_TOKENS` (32000, reasoning tokens included),
  `TRANSCRIPTION_TIMEOUT_SECONDS` (300), `TRANSCRIPTION_MAX_ATTEMPTS` (3),
  `TRANSCRIPTION_RETRY_BASE_DELAY_SECONDS` (2), `SHEET_TOKEN_LIMIT` (800000),
  `TRANSCRIPTION_PARALLEL_PAGES` (3, see
  [reading pages in parallel](#reading-pages-in-parallel)),
  `PAGE_RETRY_TOKEN_LIMIT` (120000, see [retrying a page](review.md#retrying-a-page)).
  `LLM_MODEL_PRICES` (empty) only prices the evaluation report, see
  [reading time and cost](evaluation.md#reading-time-and-cost).

## Reading pages in parallel

`transcribe_sheet_pages` reads up to `SheetTranscriptionRequest.parallel_pages`
pages of a sheet at once (`OPENSCORE_TRANSCRIPTION_PARALLEL_PAGES`, default 3;
1 reads page by page). Jobs still run one after the other.

```mermaid
flowchart LR
    pages[/Pages in order/]
    same_image[Wait while the same<br/>image is being read]
    place[Wait for one of<br/>3 places]
    read[Read page:<br/>stored result or AI]
    results[/Results in page order/]

    pages --> same_image --> place --> read --> results
```

- A finished page frees its place at once, so a slow page doesn't hold up the
  others. Progress and stored results stay per page, and the results come back
  in the order requested.
- Pages with the same image are read one after the other, so the second one uses
  the stored result instead of paying twice.
- A page keeps its place while it waits before a retry, so a busy provider gets
  fewer calls, not more.
- A page that can't be read fails alone. An unexpected error cancels the pages
  still being read and fails the job; answers already received are stored.
- Code: `services/parallel_page_reading.py`, called by
  `services/sheet_transcription.py`.

## Output schema

What the AI returns for one page: compact JSON, validated by Pydantic
(`MultiStaffPageOutput` in `llm/transcription/multi_staff_output_schema.py`).
The measures are grouped by staff. The schema version
(`MULTI_STAFF_SCHEMA_VERSION`, now 3) is a constant in our code, attached when
storing, never asked from the AI. Versions 1 and 2 held one melody line per page.

```mermaid
classDiagram
    class MultiStaffPageOutput {
        title?
        composer?
        date_text?
        staves
    }
    class StaffOutput {
        system_number
        staff_number
        part_label?
        measures
    }
    class MeasureOutput {
        printed_number?
        time_signature?
        key_signature?
        clef?
        multi_measure_rest_count?
        box
        confidence
        events
    }
    class NoteOutput {
        kind = note
        pitch
        note_value
        dots
        tied_to_next
        box
        confidence
        alternatives
    }
    class RestOutput {
        kind = rest
        note_value
        dots
        is_full_measure
        box
        confidence
        alternatives
    }
    MultiStaffPageOutput *-- StaffOutput
    StaffOutput *-- MeasureOutput
    MeasureOutput *-- NoteOutput
    MeasureOutput *-- RestOutput
```

| Page and staff field | Type and rule |
|---|---|
| `title`, `composer`, `date_text` | text as printed on this page, null where not printed |
| `system_number` | the system on the page, from 1 at the top |
| `staff_number` | the staff in its system, from 1 at the top |
| `part_label` | the part name printed at the staff's start (`Sopran`, `S.`), null if none |
| `measures` | the staff's measures left to right |

The measures, notes and rests (`llm/transcription/output_schema.py`):

| Field | Type and rule |
|---|---|
| `kind` | discriminator, so a rest can't have a pitch |
| `pitch` | short string like `F#4` or `Bb3`, parsed into `Pitch`; keeps output short and cheap |
| `note_value`, `clef` | the domain StrEnums |
| `dots` | 0 to 2 |
| `time_signature` | `{beats, beat_unit}` |
| `key_signature` | `fifths`, -7 to 7 |
| `printed_number` | string, since sheets print things like `12a` |
| `multi_measure_rest_count` | only for a multi-measure rest (a bar with a number like `3`): the number, 2 to 99; the measure must then hold exactly one full-measure rest, else the output is invalid. Null otherwise |
| `box` | `{x0, y0, x1, y1}` relative to the page, 0 to 1, with x0 < x1 and y0 < y1 |
| `confidence` | 0 to 1 |
| `alternatives` | other readings of the same event (note or rest, without box or alternatives), each with a confidence; empty when sure |

- Signatures are filled only where printed on this page.
- Every staff position (system, staff) is listed once, and systems and the
  staves of each system are numbered 1, 2, ... without gaps; the order in the
  list doesn't matter. Anything else is invalid output.
- Staff counts may differ between systems; part assignment reports that
  ([layout module](layout.md#part-assignment)).
- Each staff has one voice. Several voices on a staff and chords are
  [schema version 4](#output-schema-version-4-voices-and-chords).
- The schema stays compatible with OpenAI's strict mode: no extra properties,
  every field required (optional values are nullable), unions as plain
  `anyOf` with `kind` (no discriminated `oneOf`), and regexes without Python
  named groups. A unit test checks the generated schema for this.

### Output schema version 4: voices and chords

The app reads with this version since the v3 switch (WP72). Stored answers and the
stored-result key (`multi_staff_cache_key`) use it.
`VoicedPageOutput` (`llm/transcription/voiced_output_schema.py`,
`VOICED_SCHEMA_VERSION = 4`) has the page and staff fields of version 3. A
measure holds `voices` instead of `events`:

```mermaid
classDiagram
    class VoicedMeasureOutput {
        voices
    }
    class VoiceOutput {
        voice_number
        stem_direction?
        events
    }
    class ChordOutput {
        kind = chord
        note_value
        dots
        notes
    }
    class ChordNoteOutput {
        pitch
        tied_to_next
        box
        confidence
        alternatives
    }
    VoicedMeasureOutput *-- VoiceOutput
    VoiceOutput *-- NoteOutput
    VoiceOutput *-- RestOutput
    VoiceOutput *-- ChordOutput
    ChordOutput *-- ChordNoteOutput
```

| Field | Type and rule |
|---|---|
| `voice_number` | 1 for the only voice of a measure or the one with stems up, 2 for stems down; numbered without gaps, list order free |
| `stem_direction` | `up`, `down` or null (mixed, or no stems); only in the AI output, not in the score |
| `ChordOutput.notes` | at least two; they share the chord's note value and dots |
| `ChordNoteOutput.alternatives` | notes only, never a rest (see [rule checks](rule-checks.md)) |

- A multi-measure rest holds one voice with one full-measure rest.
- `multi_staff_page_from_voiced_output` (`voiced_page_conversion.py`) converts
  like version 3, with events in their voice (`P1-pg3-m2-v2-e1`) and chord
  notes numbered from the lowest up (`P1-pg3-m2-v1-e1-n1`). A measure without
  voices gets an empty voice 1. Both versions share the measure columns and
  padding (`measure_column_layout.py`).
- `staff_readings_from_output` (`voiced_staff_readings.py`) gives one
  `StaffReading` (`domain/staff_readings.py`) per staff of a page: position,
  printed part label, first clef printed on the staff, `measure_count` (rests and
  empty measures count, a multi-measure rest in full),
  `two_voice_measure_count` (measures in which both voices hold events) and
  the staff's brace group from the page layout. The
  [mapping per system](../roadmap/v3-work-packages.md#design-decisions-for-v3)
  uses them.

## Prompt

`llm/prompts/transcription/v3.md` (v1 and v2 are kept for the provenance of
stored results). It tells the model to:

- read only what is on the page, staff by staff, measure by measure;
- return every staff of every system once, numbered from the top, each staff
  with its own measures and signatures;
- copy a part label, title, composer or date only where it is written;
- return the measures each staff really shows, not make the staves of a system
  match;
- always give a best guess, with an honest confidence;
- give alternatives where unsure, instead of leaving gaps;
- mark signatures only where they are printed;
- return a multi-measure rest as one measure with its number;
- write sounding pitches, with the key signature and earlier accidentals in
  the measure applied (like MusicXML), so `F#4` means F sharp even when the
  sharp is only in the key signature;
- not correct the music, even if it looks wrong. Correcting is the review's job.

### The page layout in the prompt

```mermaid
flowchart LR
    layout[/PageLayout<br/>or none/]
    hint[layout_hint_from_page_layout]
    prompt[/Prompt file v3/]
    request[multi_staff_llm_request_for_page]
    key[multi_staff_cache_key]

    layout --> hint
    hint -- "text" --> request
    prompt --> request
    hint -- "hash" --> key
```

`PageTranscriptionRequest.page_layout` is the layout found while the page was
prepared ([layout module](layout.md)), or none. With a layout, the systems
and their staff counts follow the prompt file as a **layout hint**, and the
model must fill exactly these:

```
## Layout of this page

- System 1: 4 staves
- System 2: 4 staves
```

- The rules for using the hint are in the prompt file; the code only adds the
  page's numbers (`llm/transcription/page_layout_hint.py`).
- The hint leaves out measure counts, so the check "measures read = bar lines
  found" stays meaningful.
- Without a layout, or with one that has no system, there is no hint and the
  model finds the systems and staves itself.

### Prompt v4: two voices per staff

`llm/prompts/transcription/v4.md` goes with schema version 4 and is the prompt the
app sends. `voiced_llm_request_for_page`
(`llm/transcription/voiced_request.py`) builds the call. On top of v3 it asks:

- for both voices of a staff, told apart by stem direction (up: voice 1, down:
  voice 2), each filling its measure;
- to write a note that both voices share (one head with two stems, or a shared
  note in a measure otherwise written in two voices) into both voices;
- to decide from labels, sung text and the writing whether singers or a
  keyboard play a staff (a brace alone says nothing);
- on a staff for two singers, to read two heads on one stem as one note for
  each voice where nothing else stands at that moment, also when all its stems
  are shared;
- for chords where one voice has several heads on one stem;
- to read the staves of a piano or organ side by side, returning each by
  itself.

Its layout hint also names braced staves:
`- System 1: 3 staves, staves 2 to 3 joined by a brace`
(`voiced_layout_hint_from_page_layout`). The stored-result key hashes this hint
(`voiced_layout_hint_hash`).

## What is stored

`StoredTranscription`: the validated `MultiStaffPageOutput`, its schema
version and the `LlmCallProvenance`, under a `TranscriptionCacheKey` (image
hash, provider, model, temperature, prompt version, schema version, reasoning
effort, layout hint hash). We store
the AI output, not our converted page, so a bug fix in the conversion never
needs a new paid call. Storage keeps the output as JSON text; the transcription
service reads it back with `MultiStaffPageOutput.model_validate_json`, so
`storage/` never imports `llm/`.

- `TranscriptionCacheKey` and `TranscriptionRecord` (key, output JSON text, call
  time, tokens, call duration) live in `domain/stored_transcriptions.py`, with plain strings
  for provider and prompt version, because both `storage` and `llm` use them.
- `StoredTranscriptionRepository` (`find_transcription`, `save_transcription`)
  keys rows by the canonical JSON text of the key, so a temperature left out of
  the call (NULL) still matches exactly one row. The reasoning effort is in the
  key text only when one was sent, so answers stored before the setting existed
  keep their key and are still found. The layout hint hash works the same way.
- `layout_hint_hash` is the SHA-256 of the layout hint text sent in the prompt,
  None without a hint. So a page whose systems or staff counts changed is read
  again, while a layout that only moved its boxes, which are not sent, keeps
  its answer. `multi_staff_cache_key` builds the key, for reading and for page
  retry alike, from the layout stored with the page.
- The call duration (column `call_duration_seconds`, migration 0009) is not
  part of the key; it is NULL for answers stored before it.
- `llm/transcription/stored_results.py` builds the key from the settings and
  converts between `StoredTranscription` and `TranscriptionRecord`.

## Conversion and assembly

```mermaid
flowchart TD
    stored[/StoredTranscription/]
    convert[multi_staff_page_from_ai_output]
    result[/MultiStaffPage or FailedPage/]
    assign[Assign staves to parts]
    assemble[Assemble one part<br/>after the other]
    score[/Score/]

    stored --> convert --> result --> assign --> assemble --> score
```

- `MultiStaffPage` (`domain/pages.py`): `systems` from the top, each a
  `PageSystem` of `PageStaff`s (staff number, printed part label, measures),
  plus `PageMetadata` (title, composer, date text; blank text counts as not
  printed). A measure is a `PageMeasure` (a `Measure` without its index).
  `FailedPage`: `page_number` and the reason.
- `multi_staff_page_from_ai_output(output, page_number)`
  (`llm/transcription/multi_staff_page_conversion.py`) lives in
  `llm/transcription/`, because it knows both the AI schema and the score
  model. It:
  - puts all events of a staff into `Voice(voice_number=1, staff_number=1)` of
    its part, and maps the printed clef to `StaffClef(staff_number=1, ...)`;
  - turns a multi-measure rest of N measures into N measures, each with one
    full-measure rest, before counting; the first keeps the printed number,
    signatures and clef, all keep the rest's box and confidence. It happens
    here, not in assembly, because element ids and boxes come from the page.
    The export writes N whole-bar rests, not one multi-measure rest sign;
  - gives staff k of every system the part id `Pk` (v2: part k is the k-th
    staff of every system);
  - assigns element ids from the page, not from the running index:
    `P1-pg3-m2-v1-e4` is part 1, page 3, second measure on that page,
    voice 1, fourth event. Retrying one page never changes ids on others;
  - numbers measures on the page by **column**: the n-th measure of every
    staff in a system has the same number, and the next system goes on from
    there. So `P2-pg3-m5-v1-e4` and `P1-pg3-m5-v1-e2` are in the same column;
  - pads a staff with fewer measures than the others of its system at its end,
    with empty measures (voice 1 without events) whose provenance has
    `origin = padded` and confidence 0, so every staff of a system has the same
    measure count (a `PageSystem` rule). Their box spans the column (around the
    measures read in it on the other staves) at the staff's height (around its
    read measures; the whole column box for a staff without any). Taking the
    staff's height from the stored layout comes with the check for padded
    measures (WP48). Until then, the low-confidence check flags them;
  - sets `Provenance.system_number` on every measure and event.
- `assemble_score_with_parts_by_position(pages)`
  (`domain/multi_part_assembly.py`, pure) works out the
  [part assignment](layout.md#part-assignment) from all read pages and
  assembles them. The worker, the page retry and the evaluation runner all use
  it. See [several parts](#assembly-with-several-parts).
- The service turns every `FailedPage` into a page-level `ReviewIssue` that
  points at the page number. Retrying the page re-runs assembly and replays
  the accepted fixes (see [review](review.md#retrying-a-page)); indexes after
  it may shift, ids don't.

### Conversion with a part assignment (v3)

`multi_staff_page_from_voiced_output`
(`llm/transcription/voiced_page_conversion.py`) takes the sheet's
[part assignment](layout.md#parts-from-the-lines-v3). Pages are converted only once
all of them are read, because the assignment needs the whole sheet
(`services/sheet_arrangement.py`).

- A voice's event ids name the part and voice line the assignment gives it, so
  a split staff's voice 1 is `P1-pg3-m5-v1-e1` and its voice 2
  `P2-pg3-m5-v1-e1`. The measure id names the part of the first voice.
- The page still holds staves, with voice numbers as read; assembly builds the
  parts. Padded measures carry the staff's first part too. Both staves of a
  keyboard part carry its measure id on the page.
- A skipped staff is converted with ids `skipped2-pg3-m5`, because a system's
  staff numbers have no gaps. They never reach a score.
- A staff, or a voice with events, without a part is rejected.

### Assembly with several parts

```mermaid
flowchart TD
    pages[/MultiStaffPages and FailedPages/]
    assignment[/PartAssignment/]
    take[Take each part's measures<br/>out of every page]
    fill[Fill systems without<br/>a staff for the part]
    join[assemble_part_from_pages<br/>once per part]
    metadata[score_metadata_from_page_output]
    score[/Score/]

    pages --> take
    assignment --> take
    take --> fill --> join --> score
    pages --> metadata --> score
```

- **One part at a time.** One part's measures on a page are a
  `TranscribedPage`. `assemble_part_from_pages` (`domain/assembly.py`) joins
  them into a `Part`. It:
  - rejects two pages with the same page number;
  - orders pages by page number and skips `FailedPage`s;
  - gives measures a running `index` across the remaining pages;
  - keeps ties that run over a page break (`tied_to_next` is copied as read);
  - when the page directly after a page is a `FailedPage`, sets `tied_to_next`
    to false on the last event of each voice line on that page, because the
    tie's target is unknown. A page retry assembles again from the stored
    pages, so the tie comes back once the gap is filled;
  - copies signatures only where printed. Conflicts stay for
    [rule checks](../stages/4-rule-checks.md).
- **Same indexes.** Every part gets one measure per column of the read pages,
  so an index is the same moment in all parts.
- **A system without a staff for a part** fills that part with the same empty
  measures as page conversion's padding (`padded_page_measure` in
  `domain/measure_columns.py`): `origin = padded`, confidence 0, id from the
  column (`P4-pg3-m5`), box around the column on the staves that are there.
  Read measures keep the ids of page conversion (staff k is `Pk`), so this
  only works while such a system is assigned by position. Mapping by label
  (v3) must first settle the ids, or a filled measure can get the id of a
  read one.
- **The assignment is an argument** of `assemble_score_from_multi_staff_pages`,
  so assembly does not depend on how staves are mapped (by labels in v3). A
  staff without an assigned part raises `InvalidDomainValueError`, so read music
  is never dropped silently. So do two staves of one system in the same part.
- **Metadata.** `score_metadata_from_page_output` takes title, composer and
  date each from the lowest read page that prints that field, so they can come
  from different pages.
- `NoMeasuresToAssembleError` is raised when no page holds a measure. The worker
  checks for all pages failed and no music found first, so this only marks a
  caller bug.

### Assembly of voices into parts (v3)

`assemble_score_from_voiced_pages` (`domain/voice_assembly.py`, pure) takes
the pages of the conversion above and the same assignment. The worker, the page
retry and the evaluation runner use it.

- Each part gets one measure per column of a system, holding the voices the
  assignment gives it, under its own voice and staff numbers. A keyboard
  part's staves merge into one measure with a clef per staff.
- **Unison.** On a split staff, a measure where only one voice has events goes
  to both parts; the copy gets the other part's ids.
- **Left out.** A part without a staff in a system gets a full-measure rest per
  staff, origin `implied_by_layout`, confidence 1, boxed around the column (the
  page does not hold the layout's staff places). It takes over the time and
  key signature printed in that column; where staves disagree, the top
  staff's one.
- A part that shows only some of its staves in a system (an organ without its
  pedal staff) gets voices only for those shown.
- Staves merged into one measure count as read if any of them was read, with
  the lowest confidence, so a padded staff shows only by its confidence 0.
- The two parts of a split staff name each other in `shares_staff_with`.
- Parts are then joined page by page as in v2, so ties follow each voice line.

## Errors

| Error | Raised by | What happens |
|---|---|---|
| `TransientLlmError` | client | stage retries; when out of retries, the page fails and can be retried |
| `LlmRefusalError` | client | page fails, reason shown |
| `LlmRequestRejectedError` | client | page fails, not retried (`request_rejected`) |
| `LlmOutputTruncatedError` | client | page fails, not retried: the same token limit cuts off again (`output_truncated`) |
| `InvalidLlmOutputError` | stage, after retries | page fails, can be retried |
| `SheetBudgetExceededError` | stage | the page fails with `budget_exceeded`; later pages with a stored result are still read for free, later pages that would need a new call fail the same way without a call; the job goes on to review |

All are subclasses of `OpenScoreError`. The service catches them per page, so
one page never ends the job.

## Open

- Automatic fallback to a stronger model for hard pages: decided once we have
  measured the models on the evaluation set.

Decided (Andreas, 2026-12-21): pages are [read in parallel](#reading-pages-in-parallel).
This replaces the v1 decision to read one page at a time. No Batch API.
