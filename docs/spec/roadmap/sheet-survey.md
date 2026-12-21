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
    survey[Sheet survey<br/>first pages, small model]
    confirm[User confirms<br/>parts and preset]
    read[Reading with the<br/>preset's prompt and schema]
    score[/Score with metadata/]

    upload --> survey --> confirm --> read --> score
```

- **Sheet survey.** One cheap call on the first page (and a low-resolution
  look at all pages), with a small, fast model and low reasoning effort. It
  returns a `SheetSurveyOutput` (Pydantic): metadata, the part list with
  clefs, which pages hold music, and which features it sees (lyrics,
  dynamics, two voices per staff, chords). Image analysis adds the staff
  count per system (from v2's [layout stage](v2-several-parts.md#flow)).
- **Confirm.** The upload page shows the survey: metadata (editable), the
  part list (rename, merge, mark as "skip") and a preset, pre-selected from
  the features found. **The job need not wait:** a setting
  (`OPENSCORE_SURVEY_CONFIRMATION`: `auto` or `wait`, default `auto`) decides
  whether reading starts at once with the suggestion or waits for the user's
  OK. With `auto`, a later change of preset or parts re-reads only what the
  change adds.
- **Reading presets.** A few named presets, each a fixed, versioned prompt
  and output schema:

| Preset | Reads | For |
|---|---|---|
| `notes` | notes, rests, signatures | fastest check of the music |
| `notes_and_lyrics` | plus lyrics | choir parts for singing |
| `full` | everything the version supports | final transcription |

  Parts marked "skip" are not read at all: on a full score with 8 staves,
  reading only the choir saves most of the output.

### Metadata

| Field | Example | Where it goes |
|---|---|---|
| title, subtitle | "Mass in G", "Kyrie" | `Score.title` (exists), new optional `Score.subtitle` |
| composer, lyricist, arranger | | `Score.composer` (exists), new optional `Score.lyricist`, `Score.arranger` |
| date or year | "1891" | new optional `Score.date_text`, kept as written (sheets write "Ostern 1891") |
| other text (opus, dedication, copyist) | | new optional `Score.other_credits`, a tuple of labelled texts |

- All new fields are optional with empty defaults (additive). Export writes
  them to MusicXML `work`, `identification` and `credit`.
- Metadata is shown on the review screen and can be edited there; it gets no
  review issues of its own.
- **Small first step (v1.x):** the existing v1 reading already has
  `Score.title` and `composer` (empty today). Adding title, composer and date
  to the v1 output schema of page 1 needs no survey and can come any time.

### Speed and cost

Levers, cheapest first. Each is measured with the
[benchmark](assumptions.md#benchmarking-cost-and-quality), which gains a
**seconds per page** column next to tokens and accuracy.

| Lever | Saves | Note |
|---|---|---|
| Lower reasoning effort | time and cost | configurable since PR 50; being tested now |
| Read pages in parallel | time only (wall clock) | v1 reads one page at a time by decision; a limit of 3 to 4 parallel calls keeps rate limits and the budget check safe |
| Reading presets and skipped parts | time and cost | from this add-on |
| Compact output schema (short keys, no repeated defaults) | time and cost | a new schema version; measured on the same sheets |
| Smaller model for the survey and first pass | cost, often time | escalation ladder catches what it misses |
| Progress per page in the UI | perceived time | already shown per page since WP17 |

New assumptions (in the [assumption table](assumptions.md)): A15, a small
model reads metadata, parts and features reliably from page 1; A16, presets
and skipped parts cut reading time noticeably.

### Model levels

| Level | Model | Kind |
|---|---|---|
| Survey from the AI | `SheetSurveyOutput` | Pydantic (boundary) |
| Survey | `SheetSurvey` (metadata, parts, music pages, features) | dataclass |
| User's choice | `ReadingChoiceRequest` | Pydantic (API input) |
| Choice | `ReadingChoice` (preset, parts to read, edited metadata) | dataclass |

Conversions: `sheet_survey_from_output`, `reading_choice_from_request`,
`reading_request_from_choice`.

## Where it fits

- **v1.x:** metadata from page 1 in the normal reading; parallel page
  reading; reasoning effort and compact schema measured.
- **v2:** the survey merges with the layout stage; presets and skipped
  parts.
