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
    stagecall[Stage call: retries and budget<br/>llm/calls/stage_call.py]
    client[LLM client interface<br/>llm/calls/client.py]
    openai[OpenAI provider<br/>llm/providers/]
    assembly[Page assembly<br/>domain/assembly/voice_assembly.py,<br/>part_assembly.py]

    caller[Worker or<br/>evaluation runner]

    caller --> service
    caller --> assembly
    service --> store
    service --> stage --> stagecall --> client --> openai
```

| Part | Job | Knows about |
|---|---|---|
| Transcription service | per page: look up a stored result or run the stage, store new results. It only reads; the caller (worker, page retry, evaluation runner) builds the score with `score_from_read_pages` | stage, storage |
| Transcription stage | build the request from the versioned prompt; validate the output | client, stage call, output schema |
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
        completion_window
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

- A `completion_window` of 2 or 8 hours asks for a delayed, cheaper answer
  (OpenAI background mode), for reading overnight
  (agreed by Andreas, 2026-12-30). The request is sent once and asked for until
  it is there. None is the default: an answer at once.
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
  `llm/transcription/notes/stage.py`. The prompt is `transcription/v4`, or `v6` for
  [short answers](#short-answer-format).
- The retry loop is `run_stage_call` in `llm/calls/stage_call.py`, shared with the
  sheet survey. Before each attempt it asks the `SheetBudget`; after each
  attempt, successful or not, it records the tokens used. Retries happen on
  `TransientLlmError` and invalid output, with exponential backoff (the base
  delay, doubled before each further retry), bounded by config. Refusals,
  rejected requests and truncated output are raised at once.
- Valid output means it matches the schema **and** converts into a page of
  the score model (`require_voiced_output_converts`, checked before the result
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
  when the limit is reached can overshoot it: for each page read at once, one
  notes call (one per system when read by system), or its marks and lyrics
  calls together. The limit stops runaway costs, it is no exact cap.
- `StoredTranscription`: output, schema version, `LlmCallProvenance` (in
  `llm/calls/call_provenance.py`, shared by all stages). Its tokens and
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
  `TRANSCRIPTION_MAX_OUTPUT_TOKENS` (100000, reasoning tokens included),
  `TRANSCRIPTION_TIMEOUT_SECONDS` (900), `TRANSCRIPTION_MAX_ATTEMPTS` (3),
  `TRANSCRIPTION_RETRY_BASE_DELAY_SECONDS` (2), `SHEET_TOKEN_LIMIT` (800000),
  `TRANSCRIPTION_PARALLEL_PAGES` (3, see
  [reading pages in parallel](#reading-pages-in-parallel)),
  `PAGE_RETRY_TOKEN_LIMIT` (330000, see [retrying a page](review.md#retrying-a-page)).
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
- Code: `services/reading/pages/parallel_page_reading.py`, called by
  `services/reading/transcription/sheet_transcription.py`.

## Output schema

What the AI returns for one page: compact JSON, validated by Pydantic
(`VoicedPageOutput`, [schema version 4](#output-schema-version-4-voices-and-chords)).
The measures are grouped by staff. The schema version is a constant in our code,
attached when storing, never asked from the AI. Versions 1 to 3 held one voice
per staff. The staff and page fields are in
`llm/transcription/schemas/staff_output_schema.py`:

| Page and staff field | Type and rule |
|---|---|
| `title`, `composer`, `date_text` | text as printed on this page, null where not printed |
| `system_number` | the system on the page, from 1 at the top |
| `staff_number` | the staff in its system, from 1 at the top |
| `part_label` | the part name printed at the staff's start (`Sopran`, `S.`), null if none |
| `measures` | the staff's measures left to right |

The measures, notes and rests (`llm/transcription/schemas/output_schema.py`):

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
| `box` | `{x0, y0, x1, y1}` relative to the page, 0 to 1, with x0 < x1 and y0 < y1; a box that breaks this is repaired before validation (`box_repair.py`) |
| `confidence` | 0 to 1 |
| `alternatives` | other readings of the same event (note or rest, without box or alternatives), each with a confidence; empty when sure |

- Signatures are filled only where printed on this page.
- Every staff position (system, staff) is listed once, and systems and the
  staves of each system are numbered 1, 2, ... without gaps; the order in the
  list doesn't matter. Anything else is invalid output.
- Staff counts may differ between systems; the
  [mapping per system](layout.md#mapping-per-system-v3) handles that.
- The schema stays compatible with OpenAI's strict mode: no extra properties,
  every field required (optional values are nullable), unions as plain
  `anyOf` with `kind` (no discriminated `oneOf`), and regexes without Python
  named groups. A unit test checks the generated schema for this.

### Short answer format

With `OPENSCORE_TRANSCRIPTION_SHORT_ANSWERS=true` (off by default in the code, on in
`.env.example`) the same reading is asked for in a shorter form: prompt `transcription/v6` (v4
with its box rules replaced by the format) and schema version 8 (`ShortPageOutput`). Almost all
output tokens of the long format are the JSON around each note, so this format costs about a
third and takes about a third of the time.

Each voice of a measure is one string of events `HEADS:LENGTH@x0,y0,x1,y1`, separated by spaces,
for example `r:4@510,100,529,112 C4+E4:4.@541,104,549,128 G4~:8?@575,99,585,119|A4:8`. Boxes are
in thousandths of the page. `?` marks an unsure event and `|` starts another reading of it.

`short_answer_conversion.py` turns the answer into a `VoicedPageOutput`, so nothing later in the
app knows about the format. Compared with schema 4: confidence has two levels (sure 0.95,
unsure 0.5) and a measure has none of its own, the heads of a chord share one box and have no alternatives, and stem directions are
not read. An event that cannot be understood is left out and its measure gets confidence 0, so
the review shows it; three or more such events that are also over 5% of the page count as invalid
output, which is retried. A retry of a page takes an answer in the format now set before one in
the other format, also when the job was first read with the other one.

The answer is stored as the AI gave it and converted again on reuse. A new reading uses the
format that is set; a page retry also finds answers stored in the other one.

With `OPENSCORE_TRANSCRIPTION_SHORT_MARKS_AND_LYRICS=true` (off by default, not yet tried with
the real AI) the marks and lyrics calls are asked for in short strings too: prompt `marks/v4` with
marks schema 4, and `lyrics/v2` with lyrics schema 2. Each answer is converted into the long
format's output, stored as the AI gave it, and rejected under the same rule as short notes when
too much of it cannot be understood. A page retry also finds answers stored in the other format.

### Notes above and below the staff, and full-size images

Two switches make low and high notes read better. Both are off in the code and on in
`.env.example`.

- `OPENSCORE_TRANSCRIPTION_LEDGER_LINE_RULE` adds the prompt `transcription/ledger-lines-v1`:
  count the short lines of a note outside the staff instead of judging its distance.
- `OPENSCORE_TRANSCRIPTION_FULL_SIZE_IMAGES` renders a scanned page at the scan's own
  resolution (at most 400 DPI and 6000 pixels a side, never below
  `OPENSCORE_PAGE_RENDER_DPI`) and sends the image of the notes call with detail `original`,
  so the provider does not shrink it. The model must accept that detail. Layout finding
  runs on a second rendering at the usual resolution, which it is tuned to.

Both are part of the recorded prompt version, so a new reading does not reuse stored readings
made without them; a page retry of an existing job still finds them. A page retry of a job
stored before the switch keeps its smaller page images. With reading one system at a time,
every system call sends the full-size page, so the extra cost is per system. In one test on three pages of one piece, 41 doubtful notes outside the staff were right
12 times as stored, 20 read again unchanged, 21 with the rule and 35 with the rule and full-size
images (judged by Claude). Notes inside the staff did not get better. The full-size read cost
about 17 instead of 14 US cents a page.

### Reading one system at a time

With `OPENSCORE_TRANSCRIPTION_READ_BY_SYSTEM=true` (off by default) the notes of a page with
several systems are read one system per call, all calls at once, which takes about half as long.
The instructions are sent once per call, so a page costs a little more.

Each call gets the whole page and is asked to write down one system only
(`domain/sheet/system_selection.py`), so it sees the clefs, key signatures and part names of the
other systems and nothing is cut; the time goes into writing the answer, which is what is split.
The call for the last system also reads any system below it that the layout missed. Each call
numbers its system 1 and the join moves it to its place; where its boxes lie tells whether it is
the system asked for. The page is
read whole when the layout has one system or the systems differ in staff count, and after the
fact when an answer is not the system asked for. A call that fails does not stop the others.

The answers are joined into one page (`llm/transcription/conversion/system_merge.py`). Each has its own
stored result. The marks and lyrics calls get the whole page and the joined notes, as before.
A page makes one call per system, so more calls run at once than `parallel_pages`.

### Output schema version 4: voices and chords

The app reads with this version since the v3 switch (WP72). Stored answers and the
stored-result key (`multi_staff_cache_key`) use it.
`VoicedPageOutput` (`llm/transcription/schemas/voiced_output_schema.py`,
`VOICED_SCHEMA_VERSION = 4`) has the page and staff fields above. A
measure holds `voices`, each with its events:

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
  events in their voice (`P1-pg3-m2-v2-e1`) and chord notes numbered from the
  lowest up (`P1-pg3-m2-v1-e1-n1`). A measure without voices gets an empty
  voice 1. Measure columns and padding are in `measure_column_layout.py`.
- `staff_readings_from_output` (`voiced_staff_readings.py`) gives one
  `StaffReading` (`domain/parts/model/staff_readings.py`) per staff of a page: position,
  printed part label, first clef printed on the staff, `measure_count` (rests and
  empty measures count, a multi-measure rest in full),
  `two_voice_measure_count` (measures in which both voices hold events) and
  the staff's brace group from the page layout. The
  [mapping per system](../roadmap/v3-work-packages.md#design-decisions-for-v3)
  uses them.

### Reading marks

With `OPENSCORE_TRANSCRIPTION_READ_MARKS=true` (off by default) a page is read
in two calls. Asking for notes and marks in one call (prompt v5) lowered pitch
accuracy, so v5 is no longer used.

1. The notes, exactly as without the setting: same request, cache key and
   result.
2. The marks: prompt `marks/v3`, the page image and a list of the notes just
   read. The answer (`MarksPageOutput`) names only measures with a mark,
   tuplet, direction, repeat or jump sign, or special bar line. `marks_merge.py` puts them on the notes, giving a
   `MarkedPageOutput` in memory. Marks naming a measure, voice or event that
   the notes do not have are dropped.

- The marks answer is stored on its own, under a key with the prompt version,
  schema version and a hash of the note list, so a changed note reading never
  gets old marks.
- Both calls count toward the sheet's token budget and the job's usage and
  cost.
- Both calls draw on the same token budget, so on a long sheet the marks of
  early pages can leave too little for the notes of later ones.
- A failed marks call stores nothing and keeps the notes; the page is not
  failed. The next reading asks again. The user is not yet told that marks are
  missing on a page (only the log says so). That review issue has to be built
  before marks are ever on by default.

### Output schema version 7: marks, tuplets, repeats and jumps

`MarkedPageOutput` (`llm/transcription/schemas/marked_output_schema.py`) is version 4
plus the marks, tuplets, repeat signs, bar lines and jump signs. No call asks for it as a whole; it is put together from the
notes and the marks ([Reading marks](#reading-marks)).

| Field | Type and rule |
|---|---|
| `MarkedVoiceOutput.marks` | per event of the voice, by `event_number` from 1: accent, staccato, tenuto, marcato, fermata, breath_mark, slur_start, slur_end, crescendo_start, diminuendo_start, hairpin_end |
| `MarkedMeasureOutput.directions` | dynamic, words, rehearsal or clef_change, each at an `event_number` of voice 1 |
| `MarkedVoiceOutput.tuplets` | first and last `event_number`, `actual_notes` and `normal_notes` |
| `MarkedMeasureOutput.repeat` | `starts_repeat`, `ends_repeat`, `ending_numbers` |
| `MarkedMeasureOutput.signs` | `closing_bar_line` (double, final or null), `has_segno`, `starts_coda`, `leaves_for_coda`, `ends_at_fine`, `jump` |

- The note reading does not know about tuplets; the marks call names the
  events, and conversion puts the ratio on their durations. A tuplet that
  overlaps another, reaches past the voice or has an impossible ratio is
  dropped.
- A repeat sign or ending read at one staff holds for every staff of its
  system. Of a multi-measure rest, the first measure starts the repeat and the
  last ends it. Bar lines and jump signs are handled the same way: segno and coda go to the
  first measure, the bar line, "Fine", "To Coda" and D.C. or D.S. to the last. A fermata mark on
  a rest is kept. Staves are matched by the measure's number in the reading, so where one staff
  reads a multi-measure rest as one measure and another as several, a repeat sign, bar line or jump sign can land on
  the wrong measure.

- Marks point at events instead of extending the note models, so the answer
  grows only where the page has marks.
- An `event_number` past the last event is accepted by the schema, so one
  misplaced mark never costs a retry; conversion drops it.
- A slur or hairpin is given as its two ends, so it can cross bar lines,
  systems and pages; conversion pairs them. On one event, an end closes a
  hairpin that is open before a new start opens the next.
- A clef change's `event_number` is the first event in the new clef.

`multi_staff_page_from_marked_output` (`marked_page_conversion.py`) converts
the notes as for version 4 and then puts the marks on them. A `PageMeasure`
holds the directions and the written ends of slurs and hairpins
(`SpannerEnd`); assembly moves both to the part and voice line of their staff
(both parts of a split staff get them) and pairs the ends into `Part.spanners`
(`domain/assembly/spanner_pairing.py`); ends without a partner go into
`Part.unpaired_spanner_ends` for the review:

- Ends pair within a voice line, across bar lines, systems and pages. An end
  without its partner makes no spanner. No slur reaches across a rest, so one
  missed end cannot stretch it through the piece, and nothing reaches across a
  page that was not read.
- A direction stands at the start of its event of voice 1, or at the measure
  start in a measure without events. The marks of a multi-measure rest stand
  on its first measure.
- Dropped, so that one misplaced mark never loses a page: an event number past
  the last event, articulations and slur ends on rests (hairpins may start or
  end on one), blank words and rehearsal texts, and a clef
  change at the measure start.

## Prompt

`llm/prompts/transcription/v4.md` (v1 to v3 are kept for the provenance of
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
    hint[voiced_layout_hint_from_page_layout]
    prompt[/Prompt file v4/]
    request[voiced_llm_request_for_page]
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
  page's numbers (`llm/transcription/notes/page_layout_hint.py`).
- The hint leaves out measure counts, so the check "measures read = bar lines
  found" stays meaningful.
- Without a layout, or with one that has no system, there is no hint and the
  model finds the systems and staves itself.

### Two voices per staff

`voiced_llm_request_for_page` (`llm/transcription/notes/voiced_request.py`) builds the
call with schema version 4. The prompt also asks:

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

The layout hint also names braced staves:
`- System 1: 3 staves, staves 2 to 3 joined by a brace`
(`voiced_layout_hint_from_page_layout`). The stored-result key hashes this hint
(`voiced_layout_hint_hash`).

### The confirmed choice in the prompt

When you checked the sheet first and skipped a staff, the reading also gets your
staves, after the layout hint, on each page whose systems all show as many
staves as you confirmed (by the page layout). Other pages are read in full,
because a staff of a shorter system can't be told apart before the reading.
The text says who is on each staff of the first system and which staves not to
read. A skipped staff is still listed in the answer with its measures, clefs and
signatures, but without voices, so staff numbers and part mapping stay as they
are and only the notes are saved. A choice that was sent and turns out not
to fit what was read is dropped: the pages are read again without it, because
its skipped staves are parts of the score then. The rules are in `llm/prompts/transcription/choice-v1.md`, the staff
lines in `llm/transcription/notes/reading_choice_hint.py`. Title, composer and lyrics
language are not sent; title and composer are applied to the score.

Without a skipped staff nothing is added: the part names are applied to the
score without the AI, and in one test read on a shared-staff page (2026-12-22)
sending them gave worse Tenor and Bass notes. That was a single read, so it may
have been chance.

The stored-result key's layout hint hash covers this text too, so a changed
choice reads the page again, and a reading without a choice keeps its old key.
A page retry also finds results stored before the choice was sent.

### Reading lyrics

With `OPENSCORE_TRANSCRIPTION_READ_LYRICS=true` (off by default) a page gets one more call,
prompt `lyrics/v1`, after its notes and at the same time as its marks
call. The notes and marks calls are unchanged.

- **Input:** the page image, the language of the words if known (the confirmed
  choice, or else the survey) and the note list of the marks call.
- **Output** (`LyricsPageOutput`, lyrics schema version 1): per measure of a staff, the voices
  that sing, the verse and one `(event_number, text)` per syllable. A hyphen at
  the end or start of `text` says that the word goes on or went on, so a word
  can break across measures and pages without any state.
- **Conversion:** syllables for a note that does not exist, or for a rest, are
  dropped. A line shared by two staves is listed for each, so every part gets
  its own copy.
- **Stored** like the marks answer, keyed by the note list and language too. A
  failed call stores nothing and keeps the page's notes.

## What is stored

`StoredTranscription`: the validated `VoicedPageOutput`, its schema
version and the `LlmCallProvenance`, under a `TranscriptionCacheKey` (image
hash, provider, model, temperature, prompt version, schema version, reasoning
effort, layout hint hash). We store
the AI output, not our converted page, so a bug fix in the conversion never
needs a new paid call. Storage keeps the output as JSON text; the transcription
service reads it back with `VoicedPageOutput.model_validate_json`, so
`storage/` never imports `llm/`.

- A marks answer (`MarksPageOutput`) is stored in the same table under its own
  key: prompt version `marks/v3`, the marks schema version, and in
  `layout_hint_hash` a hash of the note list, which is what that call adds to
  its prompt.
- `TranscriptionCacheKey` and `TranscriptionRecord` (key, output JSON text, call
  time, tokens, call duration) live in `domain/jobs/stored_transcriptions.py`, with plain strings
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
- `llm/transcription/notes/stored_results.py` builds the key from the settings and
  converts between `StoredTranscription` and `TranscriptionRecord`.

## Conversion and assembly

```mermaid
flowchart TD
    stored[/StoredTranscription/]
    convert[multi_staff_page_from_voiced_output]
    result[/MultiStaffPage or FailedPage/]
    assign[/PartAssignment/]
    assemble[assemble_score_from_voiced_pages]
    score[/Score/]

    stored --> convert --> result --> assemble --> score
    assign --> convert
    assign --> assemble
```

- `MultiStaffPage` (`domain/sheet/pages.py`): `systems` from the top, each a
  `PageSystem` of `PageStaff`s (staff number, printed part label, measures),
  plus `PageMetadata` (title, composer, date text; blank text counts as not
  printed). A measure is a `PageMeasure` (a `Measure` without its index).
  `FailedPage`: `page_number` and the reason.
- The conversion lives in `llm/transcription/`, because it knows both the AI
  schema and the score model. It:
  - maps a printed clef to `StaffClef(staff_number=1, ...)`;
  - turns a multi-measure rest of N measures into N measures, each with one
    full-measure rest, before counting; the first keeps the printed number,
    signatures and clef, all keep the rest's box and confidence. It happens
    here, not in assembly, because element ids and boxes come from the page.
    The export writes N whole-bar rests, not one multi-measure rest sign;
  - assigns element ids from the page, not from the running index:
    `P1-pg3-m2-v1-e4` is staff 1 (after assembly, part 1), page 3, second measure on that page,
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
- The worker, the page retry and the evaluation runner build the score with
  `score_from_read_pages` (`services/reading/arrangement/sheet_arrangement.py`), see
  [assembly of voices into parts](#assembly-of-voices-into-parts-v3).
- The service turns every `FailedPage` into a page-level `ReviewIssue` that
  points at the page number. Retrying the page re-runs assembly and replays
  the accepted fixes (see [review](review.md#retrying-a-page)); indexes after
  it may shift, ids don't.

### Conversion of read pages (v3)

`multi_staff_page_from_voiced_output`
(`llm/transcription/conversion/voiced_page_conversion.py`) converts one page on its own,
without knowing the parts.

- The k-th staff of a system gets the ids of part `Pk`, with its voice numbers
  as read: voice 2 of the second staff is `P2-pg3-m5-v2-e1`. So does a skipped
  staff, which never reaches a score.
- Padded measures carry their staff's number too.
- [Assembly](#assembly-of-voices-into-parts-v3) gives every measure and event
  the ids of its part and voice line.

### Joining one part

`assemble_part_from_pages` (`domain/assembly/part_assembly.py`) joins one part's measures on
every page into a `Part`. It:

- rejects two pages with the same page number;
- orders pages by page number and skips `FailedPage`s;
- gives measures a running `index` across the remaining pages;
- keeps ties that run over a page break (`tied_to_next` is copied as read);
- when the page directly after a page is a `FailedPage`, sets `tied_to_next`
  to false on the last event of each voice line on that page, because the
  tie's target is unknown. A page retry assembles again from the stored pages,
  so the tie comes back once the gap is filled;
- copies signatures only where printed. Conflicts stay for
  [rule checks](../stages/4-rule-checks.md).

Every part gets one measure per column of the read pages, so an index is the
same moment in all parts.

**Metadata.** `score_metadata_from_page_output` (`domain/assembly/score_metadata.py`)
takes title, composer and date each from the lowest read page that prints that
field, so they can come from different pages.

`NoMeasuresToAssembleError` is raised when no page holds a measure. The worker
checks for all pages failed and no music found first, so this only marks a
caller bug.

### Assembly of voices into parts (v3)

`assemble_score_from_voiced_pages` (`domain/assembly/voice_assembly.py`, pure) takes
the pages of the conversion above and the sheet's
[part assignment](layout.md#parts-from-the-lines-v3). Pages are converted once
all of them are read, because a staff's clef and label can come from another
page (`services/reading/arrangement/sheet_arrangement.py`). The worker, the page
retry and the evaluation runner reach it through `score_from_read_pages`.

- This is the only place that gives ids their part. A voice's event ids name
  the part and voice line the assignment gives it, so a split staff's voice 1
  is `P1-pg3-m5-v1-e1` and its voice 2 `P2-pg3-m5-v1-e1`.
- A staff, or a voice with events, without a part is rejected.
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
- Parts are then joined page by page, so ties follow each voice line.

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
