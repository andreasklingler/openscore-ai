# Add-on: sheet survey, metadata and reading speed

[Back to roadmap](README.md)

Three wishes from Andreas (2026-12-21) that belong together:

1. **Metadata:** read title, composer, year and similar from the sheet.
2. **Pre-check:** first find out what is on the sheet (metadata, which parts
   and voices), let the user choose what to extract, and shape the reading
   call to that choice, so it is as efficient as possible.
3. **Speed and cost:** one AI call per page takes long; simplify where that
   cuts time and cost.

This page challenges the pre-check idea, then specs the result as an add-on
to [v2](v2-several-parts.md), with a small metadata-only step that can come
earlier.

## The idea, challenged

**What speaks for it**

- **Output is what costs time and money.** Reading time grows with the
  tokens the model writes, reasoning included. Asking only for what the user
  wants (no dynamics, no lyrics) shortens the answer.
- **v2 needs a first look anyway.** The [layout stage](v2-several-parts.md#flow)
  must find systems, staves and parts before reading. A survey that also
  names parts and metadata is the same step, not an extra one.
- **The user can fix the part list before paying for the reading.** A wrong
  part mapping spoils every later call (assumption A3). Confirming it first is
  the cheapest fix there is.
- **Pages without music** (title page, preface, lyrics only) are found and
  skipped before the expensive call.

**What speaks against it**

- **It is one more call before reading starts.** If the survey uses a big
  model on every page, it adds time instead of saving it.
- **Leaving out fields saves less than it seems.** The model still has to
  look at the whole page; most reading time goes into notes and rhythm, which
  are always wanted. Dropping dynamics may save 5 to 15% of the output, not
  half. This is a guess to measure.
- **Free choice multiplies variants.** Each combination of features is a
  different prompt and output schema: its own cache key, its own evaluation
  numbers, its own failure modes. Ten switches are a thousand variants no one
  can test.
- **Waiting for the user stalls the job.** If reading waits for a choice, a
  user who uploads and walks away finds nothing done.
- **A wrong survey misleads the reading.** If the survey misses a part, the
  reading is told there are three parts where there are four.

**Alternatives considered**

| Alternative | Verdict |
|---|---|
| No survey; the user picks features at upload, metadata comes from the normal reading of page 1 | simplest; enough for v1, but v2 needs the layout step anyway |
| Survey with image analysis only (count staves, find text areas) | free and fast, but can't read titles or part names; good as part of the survey, not instead of it |
| Free feature switches | rejected: too many variants to test |
| A few fixed **reading presets** | chosen: each preset is one tested prompt and schema |

## The spec

### Flow

```mermaid
flowchart TD
    upload[/Uploaded PDF/]
    survey[Sheet survey<br/>first music page, small model]
    confirm[User confirms<br/>parts and preset]
    read[Reading with the<br/>preset's prompt and schema]
    score[/Score with metadata/]

    upload --> survey --> confirm --> read --> score
```

- **Sheet survey.** Two parts. Image analysis (the staff detection of v2's
  [layout stage](v2-several-parts.md#flow)) runs on every page and finds which
  pages hold music and how many staves each system has; it is free. One cheap
  AI call on the first music page, with a small, fast model and medium reasoning
  effort, returns a `SheetSurveyOutput` (Pydantic): metadata, the staff list
  with its performers (see [parts and instruments](#parts-and-instruments)), which features
  it sees (lyrics, dynamics, two voices per staff, chords) and the language of the lyrics
  (Andreas, 2026-12-22).
- **The survey call follows the LLM rules** like transcription: its own
  versioned prompt (`llm/prompts/survey/v4.md`), settings
  `OPENSCORE_SURVEY_MODEL`, `_REASONING_EFFORT`, `_MAX_OUTPUT_TOKENS`,
  `_TIMEOUT_SECONDS` and a few more (see the
  [survey module](../modules/survey.md#settings)), a stored result under its own cache key (image hash,
  provider, model, temperature, prompt and schema version, reasoning effort), recorded
  provenance, and its tokens count toward the job's `SheetBudget`.
- **Confirm.** A confirm screen, opened from the job once the survey has
  run, shows metadata and lyrics language (editable) and the staff list (rename performers, change
  voice or instrument, mark as "skip", split or join a shared staff). **The job need not wait:** at upload the user
  ticks whether to check the parts first. Without the tick, reading
  starts at once with the suggestion. With it, the job waits in a new
  `JobState.awaiting_choice` until the user confirms; a waiting job holds no
  worker and needs no recovery.
- **Reading scope.** The reading call gets the parts to read (and, from v4,
  a preset). Both are part of the stored-result cache key (a new
  `reading_scope` field: preset name and the sorted staff positions to read;
  part ids are assigned only after reading), so a page read
  with another scope is never answered from the wrong stored result. Changing
  the choice after reading has started comes later (v2.x).
- **Skipped parts** are not read at all: on a full score with 8 staves,
  reading only the 4 choir staves roughly halves the output. This works from
  v2 on.
- **Reading presets (from v4).** In v2 and v3 there is nothing optional to
  leave out (only notes and rests are read), so presets start with v4, when
  lyrics and dynamics arrive. Each preset is its own versioned prompt file and
  output schema:

| Preset | Reads | For |
|---|---|---|
| `notes` | notes, rests, signatures | fastest check of the music |
| `notes_and_lyrics` | plus lyrics | choir parts for singing |
| `full` | everything the version supports | final transcription |

### Parts and instruments

The types built so far are in the [survey module](../modules/survey.md).

The survey says, for every staff position of the first system, who plays or
sings it (Andreas, 2026-12-21). A staff can hold one or two performers (S/A
on one staff), and several staves can belong to one performer (piano or
organ on a grand staff).

| Field (per staff) | Example | Note |
|---|---|---|
| `printed_label` | "Sopran Alt", "S. A.", "Orgel", none | as written, if anything |
| `performers` | one or two entries, each with `performer_kind` (`voice`, `instrument`, `unknown`), `voice_type` (`soprano`, the existing `VoiceType`) or `instrument` (new StrEnum `Instrument`: common choir and orchestra instruments, piano, organ, `other`) | two entries for a shared staff such as S/A, upper voice first; no `voice_type` for a voice that is none of the four, such as a baritone |
| `brace_group` | the same number on staves joined by a curly brace | a piano or organ, or in handwritten choir scores voice staves; one part only with evidence (see below) |
| `is_pedal` | true for an organ pedal staff | a bass-clef staff labelled "Ped." or sitting right below an organ brace group; it joins that group |
| `clef` | `treble` | what the AI sees at the first system; none when missing, unclear or another clef (percussion) |
| `confidence` | 0 to 1 | low when guessed without a label |

- Without a label, the AI guesses from clef, range and the position in the
  score (choir staves under the wind and brass staves, for example), with a
  low confidence; the confirm step shows that guess for the user to correct.
- **Confirm step per staff** (Andreas, 2026-12-21). The user can rename each
  staff's performers, change voice or instrument, skip a staff, and for a
  shared staff choose **split** (two parts, e.g. Soprano and Alto; the
  default) or **joint** (one part "S/A" with two voices). A brace group
  is offered as one part when its labels and performers name one instrument
  read on several staves (piano, organ, harpsichord, harp,
  harmonium, celesta, accordion),
  else as separate staves; the user can change either way. Split, joint
  and keyboard groups need the v3 reading of shared staves and grand
  staves; before v3 the confirm step offers names and skipping only.
- **Brace, not bracket.** Only a curly brace makes a brace group (a keyboard,
  or voice staves in handwritten choir scores);
  a square bracket joining choir staves does not. An organ pedal staff
  outside the brace joins the group when the survey labels it as pedal.
- **Before v3** (packages 50 to 60): a staff with two performers becomes one
  part named after both ("Soprano/Alto"), with `voice_type` unset; each
  staff of a brace group stays its own part and takes `voice_type` or
  `instrument` from its performers like any other staff (for example
  "Piano 1", "Piano 2"). The survey is used when its **staff count**
  equals the staves of the sheet's first system.
- **Since WP60** (v3 is already live): a staff with two performers is split
  into two parts, named after them (from WP118 two players of one instrument
  stay one part); see the
  [survey module](../modules/survey.md#applied-to-the-score).
- **After v3** (package 61): without a confirmed choice, the defaults apply
  through the same path: shared staves of singers split, a brace group as one part
  when its labels and performers name one instrument read on several staves
  (or a label alone names one instrument). The confirm step is pre-filled by
  the same rule.
- The `Score` takes it as two new optional fields, `Part.voice_type` and
  `Part.instrument` (additive, at most one of them set). The voice range
  check uses `Part.voice_type` when it is set (for a joint part from v3, the
  per-voice `Part.voice_line_types`, see [v3](v3-shared-staves.md#model-changes)); it falls back to the part name
  only when neither field is set, so a "Bass clarinet" never gets choir
  ranges.
- **Who wins.** The user's confirmed choice wins over the survey, and the
  survey wins over labels read per page; `part_assignment_with_reading_choice` and
  `score_with_reading_choice_metadata` apply this at assembly.
- **Survey vs layout.** The survey describes the staves of the first system
  on the first page where staves are found. When its staff count equals the
  staves of the sheet's first system, the survey's names, voices and instruments win
  over labels read per page. When the counts differ, the survey's parts are
  not used (the layout and page labels decide, as in v2) and a score-level
  issue says so; its metadata is still used. Transposition per instrument
  stays in [v7](v7-instruments.md); the field is ready for it.
- Export writes the instrument as the MusicXML `score-instrument` and the
  matching General MIDI program, so a clarinet part plays as a clarinet.

### Metadata

| Field | Example | Where it goes |
|---|---|---|
| title, subtitle | "Mass in G", "Kyrie" | `Score.title` (exists), new optional `Score.subtitle` |
| composer, lyricist, arranger | | `Score.composer` (exists), new optional `Score.lyricist`, `Score.arranger` |
| date or year | "1891" | new optional `Score.date_text`, kept as written (sheets write "Ostern 1891") |
| other text (opus, dedication, copyist) | | new optional `Score.other_credits`, a tuple of `CreditText(label, text)` |

- **Survey add-on scope:** the survey packages fill only title, composer and
  `date_text` (all exist). Subtitle, lyricist, arranger, other credits and
  `SetScoreMetadata` come later (v2.x).
- All new fields are optional with empty defaults (additive). Export writes
  them to MusicXML `work`, `identification` and `credit`.
- `score_with_survey_metadata` (and from v2 `score_metadata_from_page_output`)
  converts the AI output into these fields. When both exist, the survey wins.
- Metadata is shown on the review screen and can be edited there; it gets no
  review issues of its own. An edit is a new `ScoreEdit` member,
  `SetScoreMetadata`, saved like an accepted fix, so it is replayed after a
  page retry.
- **Small first step (built in v2, [packages](v2-work-packages.md) 33 and 36):** `Score.title` and `composer` exist but stay
  empty in v1 ([transcription module](../modules/transcription.md)). The page
  output schema gains nullable title, composer and date fields, filled only
  where printed (usually page 1). This is a new schema version, so every
  stored page is read again once; the module spec changes when this is
  built.

### Speed and cost

Levers, cheapest first. Each is measured with the
[benchmark](assumptions.md#benchmarking-cost-and-quality), which gains a
**seconds per page** column next to tokens and accuracy.

| Lever | Saves | Note |
|---|---|---|
| Lower reasoning effort | time and cost | `OPENSCORE_TRANSCRIPTION_REASONING_EFFORT` ([transcription module](../modules/transcription.md#transcription-stage)) |
| Read pages in parallel | time only (wall clock) | built: 3 pages at once by default ([transcription module](../modules/transcription.md#reading-pages-in-parallel)); the budget can overshoot by up to 3 calls instead of one |
| Skipped parts (v2), reading presets (v4) | time and cost | from this add-on |
| Compact output schema (short keys, no repeated defaults) | time and cost | a new schema version; measured on the same sheets |
| Smaller model for the survey and first pass | cost, often time | escalation ladder catches what it misses |
| Progress per page in the UI | perceived time | already shown per page since WP17 |

New assumptions (in the [assumption table](assumptions.md)): A15, a small
model reads metadata, parts and features reliably from page 1; A16, skipped
parts cut reading time in proportion to the staves left out. Presets alone
are expected to save less (5 to 15%), which is measured in v4.

### Model levels

| Level | Model | Kind |
|---|---|---|
| Survey from the AI | `SheetSurveyOutput` | Pydantic (boundary) |
| Survey | `SheetSurvey` (metadata, `SurveyStaff`s with their `SurveyPerformer`s, features) | dataclass |
| User's choice | `ReadingChoiceRequest` | Pydantic (API input) |
| Choice | `ReadingChoice` (per staff: performer names, voice or instrument, skip, split or joint; preset from v4; edited metadata and lyrics language) | dataclass |

Conversions: `sheet_survey_from_output`, `reading_choice_from_request`,
`score_with_survey_metadata`, `part_assignment_with_reading_choice`, and `reading_scope_from_choice`, which the
transcription stage's request (`PageTranscriptionRequest`) gains as a new
field.

## Where it fits

Work packages: [survey packages](v2-work-packages.md#add-on-sheet-survey)
(50 to 61), after the v2 pipeline switch.

- **v2** ([work packages](v2-work-packages.md)): metadata from the normal
  reading, parallel page reading, timing in the benchmark.
- **v2 add-on** (packages 50 to 61): the survey with parts and instruments,
  skipped parts, the confirm step.
- **v4:** reading presets.
