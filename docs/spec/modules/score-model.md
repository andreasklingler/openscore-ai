# Module: score model

[Back to score model overview](../score-model.md) · [Back to overview](../README.md)

The detailed spec of `backend/app/domain/score/`: the types, the derived views,
and how later features plug in. v1 holds only notes and rests in simple
rhythms. Later features must fit in with **additive changes only**: new
optional fields or new event types, never a removed field or a field whose
meaning changes.

## v1 types

```mermaid
classDiagram
    class Score {
        title?
        composer?
        date_text?
        parts
    }
    class Part {
        element_id
        name
        voice_type?
        instrument?
        voice_line_types
        shares_staff_with
        measures
    }
    class Measure {
        element_id
        index
        printed_number?
        printed_time_signature?
        printed_key_signature?
        printed_clefs
        voices
        provenance
    }
    class Voice {
        voice_number
        staff_number = 1
        events
        events_as_read?
    }
    Score *-- Part
    Part *-- Measure
    Measure *-- Voice
    Voice *-- Event
```

`Event` is a union type: `Note | Rest`, and from v3 also `Chord`.

`Chord` (v3) holds two or more `Note`s that start together and share one
duration. Each note keeps its own id, pitch, tie and provenance; the chord has
no id.

```mermaid
classDiagram
    class Note {
        element_id
        pitch
        duration
        tied_to_next
        lyrics
        provenance
    }
    class Rest {
        element_id
        duration
        is_full_measure
        has_fermata
        provenance
    }
    class Pitch {
        step C to B
        alteration -2 to 2
        octave
    }
    class Duration {
        note_value
        dots
        length() Fraction
    }
    Note --> Pitch
    Note --> Duration
    Rest --> Duration
```

| Type | Fields | Notes |
|---|---|---|
| `TimeSignature` | beats, beat_unit | 3/4 is beats 3, beat_unit 4 |
| `KeySignature` | fifths, from -7 to 7 | 2 is D major or B minor |
| `StaffClef` | staff_number, clef | `printed_clefs` holds one per staff, so several staves per part need no change |
| `Clef` | StrEnum: treble, bass, alto, tenor, treble_octave_down | |
| `NoteValue` | StrEnum: whole down to sixty_fourth | |
| `Pitch` | pitch as written: key signature and earlier accidentals in the measure applied, like MusicXML. On a transposing part it is not what sounds | [`Part.transposition`](#transposing-parts) |
| `Pitch.octave` | scientific pitch notation, 0 to 9 like MusicXML | C4 is middle C |
| `ElementId` | NewType of str | rules below |
| `Provenance` | page_number, bounding box, confidence, alternative readings, system_number?, origin | see [overview](../score-model.md) and [v2 fields](#v2-fields) |

All are `@dataclass(frozen=True, slots=True, kw_only=True)`. Collections are
tuples.

### v2 fields

Added for [v2](../roadmap/v2-several-parts.md) (WP43) and the
[sheet survey](../roadmap/sheet-survey.md#parts-and-instruments) (WP52,
`Part`), all optional, so v1 code and stored scores need no change:

| Field | Type | Meaning |
|---|---|---|
| `Score.date_text` | `str \| None` | the date or year as written on the sheet ("Ostern 1891"), not parsed |
| `Part.voice_type` | `VoiceType \| None`: soprano, alto, tenor, bass | who sings the part; `None` when unknown, for two voices sharing one part and for a voice that is none of the four (baritone) |
| `Part.instrument` | `Instrument \| None` | what plays the part (list in `domain/score/basics/instrument.py`, with `other`); `None` when unknown |
| `Part.voice_line_types` | `VoiceLineType`s (voice number, `VoiceType`), empty by default | who sings each voice line of a joint part such as S/A (v3, WP65); such a part has no `voice_type` and no `instrument` |
| `Part.shares_staff_with` | `ElementId \| None` | the other part of a shared staff that was split in two (v3, WP71); `Score` rejects an id that names no other part |
| `Provenance.system_number` | `int \| None`, from 1 | the system on the page, counted from the top; `None` in scores read before sheets were read by staff (before WP37) |
| `Provenance.origin` | `ProvenanceOrigin`: `read` (default), `padded`, `implied_by_layout` (v3) | `implied_by_layout` marks the full-measure rests of a part that a system leaves out (filled from package 71 on). `padded` marks the empty measures that page conversion adds where a staff has fewer measures than the others in its system, and assembly where a system has no staff for a part |

A part has a voice type or an instrument, never both; the constructor rejects
both. Nothing fills the two fields yet: the survey does from WP60 on.

A fix keeps an event's `system_number` and `origin`; it only drops the
alternatives and sets the confidence to 1. The review title row shows title,
composer and date.

### Transposing parts

`Part.transposition` (WP115) is a `Transposition(diatonic_steps, semitones)`, the
interval from written to concert pitch, or `None` for a part that sounds as
written. Both numbers are needed to spell a note: a clarinet in B flat is -1
step and -2 semitones. It is a perfect, major or minor interval of at most two
octaves either way, never (0, 0); other intervals are no instrument's, and
MusicXML could not hold all of them.

`Pitch` stays as written. `concert_pitch(pitch, transposition=)` in
`domain/score/instruments/transposition.py` gives what sounds; a spelling beyond a double
sharp or flat takes the next letter. Playback and checks that compare parts use
it. Views, review edits and notation export work on written pitches.

### Rules

- **Measure index vs number.** Assembly gives every measure an `index`
  (0, 1, 2, ...) that is the same across all parts. `printed_number` is what
  the sheet shows, if anything. Positions in time always use the index.
- **A voice line across measures** is all `Voice`s in one part with the same
  `voice_number`. Ties across bar lines and page breaks follow that line.
- **Full-measure rests** (a whole rest filling a 3/4 bar) set
  `is_full_measure`; their length is the measure's length, not a whole note.
- **Element ids** are assigned by our code when a page is converted, never by
  the AI. They include part and page (format in the
  [transcription module](transcription.md#conversion-and-assembly)), so they
  are unique within a `Score` and stay the same when a fix creates a new
  `Score` or another page is retried. A fix that adds an element gives it a
  fresh id.
- **Id format.** An `ElementId` is a valid XML id: it starts with a letter and
  uses only ASCII letters, digits and `-` (music21 silently drops other ids).
  Measures use the same format (`P1-pg3-m2`). In a future `Chord`, each `Note`
  keeps its own id.

### Storage

Inside the app the score is dataclasses. Stored in the database it is a
Pydantic model `StoredScore`, with the named conversions
`stored_score_from_score` and `score_from_stored_score`. Agreed with the spec
keeper for WP06 (2026-12-20):

- **Where it lives.** `StoredScore` and its nested models are in
  `app/storage/formats/stored_score.py` and `stored_elements.py`, the conversions in
  `stored_score_conversion.py` (saving) and `stored_score_loading.py` (loading) beside
  them (storage imports domain, never the other way). WP20's `StoredScoreEdit` is in its own module beside it
  (`app/storage/formats/stored_score_edit.py`).
- **Version types.** `ScoreVersion` (NewType of int), `FIRST_SCORE_VERSION`,
  `SavedScoreVersion` (job id, version, score, created time),
  `ScoreVersionNotFoundError` (404 `not_found`) and
  `ScoreVersionConflictError` (409 `score_version_conflict`) are in
  `app/domain/jobs/score_versions.py`.
- **Repository.** `ScoreVersionRepository` in
  `app/storage/repositories/score_version_repository.py`: `save_first_version`,
  `save_next_version(job_id, score, based_on_version)`,
  `get_current_version`, `get_version`. A save is conditional on the current
  version and raises `ScoreVersionConflictError` if it is not
  `based_on_version`, or if a concurrent save took the same (job, version)
  primary key first; the caller then rolls back.
- **Transactions.** The repository flushes but never commits. The caller
  passes the session and commits once, so WP17 saves version 1 together with
  `ready_for_review`, and WP20 saves a version together with its decision.
- **Format version.** `CURRENT_SCORE_FORMAT_VERSION` (2) is in the JSON
  (`format_version`) and in the `score_format_version` column.
  `stored_score_from_json` reads the JSON's version first and raises
  `UnsupportedScoreFormatError` (a plain `ValueError`) for a version outside
  `READABLE_SCORE_FORMAT_VERSIONS` (1 and 2). Format 2 added chords and
  `implied_by_layout`, so format 1 JSON is valid format 2 JSON and needs no
  upgrade; a format that does needs a named upgrade function there. Stored
  score edits carry the same version and follow the same rule.
- **Format rule (WP43).** A new field with a default that the JSON leaves
  out while it holds that default (Pydantic `exclude_if`) keeps
  `format_version`: v1 JSON reads back unchanged and scores that don't use
  the field are stored byte for byte as before. Any change to an existing
  field raises the format version. `date_text`, `system_number`, `origin`,
  and the part's `voice_type`, `instrument`, `voice_line_types` and
  `shares_staff_with` (left out
  while empty) were added this way, and so were `articulations`,
  `directions`, `spanners` and `unpaired_spanner_ends`.

`Provenance.source_number` names the PDF of the job an element was read from: 1
for the full score (the default, left out of the stored JSON), 2 and up for a
[part sheet](jobs-and-storage.md#part-sheets). Elements of a part sheet have
their ids prefixed with it (`score_as_source`).

### Marks (v4)

Added by package 93 ([remaining work packages](../roadmap/README.md)). All are
optional and empty by default; nothing reads or exports them yet.

| Field | Type | Meaning |
|---|---|---|
| `Note.articulations` | tuple of `Articulation`: accent, staccato, tenuto, marcato, fermata, breath_mark | each at most once |
| `Measure.directions` | tuple of `DynamicMark`, `WordsMark`, `RehearsalMark`, `ClefChange` | each has a `DirectionPlace`: offset from the measure start (fraction of a whole note) and staff number. A `ClefChange` is after the start; at the start it is a printed clef |
| `Part.unpaired_spanner_ends` | tuple of `UnpairedSpannerEnd(element_id, kind)`: a start or end read without its partner | on a note or rest of the part; only the review reads it |
| `Part.spanners` | tuple of `Spanner(kind, start_element_id, end_element_id)`, kind: slur, crescendo, diminuendo | both ends are notes or rests of the part; a slur joins two different ones |

- A clef change counts for `effective_signatures` from the next measure on;
  `signatures_after_measure` gives the clef where a measure ends.
- The extreme pitch check follows clef changes inside a measure; the voice clef
  check judges the clef at the start of each measure. The note head check still
  judges a whole measure by its starting clef (to be closed in package 99).
- Replacing a note with another reading keeps its articulations. A fermata also stays when
  a note becomes a rest or a rest becomes a note.
  A note that stays a note keeps its lyrics; one that becomes a rest loses them. A chord is
  exported with one syllable per verse, from its first note that has one.
- Removing a note or rest drops the spanners and unpaired ends on it
  (`part_with_measures`). A bar correction keeps them, because the events as
  read still hold their ends; undoing it brings them back. Readers of
  spanners skip one whose ends are not both among the events.

## Derived views

Some questions are about the music in time, not about how it is stored. They
are answered by named functions that compute a view from the `Score`. Views are
never stored, so they can't disagree with the score.

```mermaid
flowchart TD
    score[/Score/]
    effective[Effective signatures<br/>per measure]
    timed[Timed events<br/>each with a ScorePosition]
    slices[Vertical slices<br/>all notes sounding at once]
    checks[Rule checks]
    harmony[Harmony review layer]

    score --> effective
    score --> timed
    effective --> checks
    timed --> checks
    timed -.-> slices -.-> harmony
```

Dashed lines are later. v1 builds the first two views, because rule checks
need them anyway.

- `effective_signatures(part)`: the time, key and clefs in force at each
  measure, carried forward from the last printed ones. A field is `None` while
  nothing has been printed yet.
- `timed_events(part)`: every event of every voice line with its
  `ScorePosition` (measure index plus offset in the measure as a `Fraction`).
  Durations are exact fractions, so positions in different parts line up
  exactly.
  - It returns one `TimedVoiceLine` per voice number, ordered by voice number.
    A line holds one `TimedVoiceInMeasure` (measure index, staff number,
    `TimedEvent`s in time order) per measure that has a voice of that number.
    A measure without that voice has no entry; an empty voice has an entry
    with no events, so checks can tell the two apart.
  - Each `TimedEvent` holds the event, its position and its `length`.
  - `TimedVoiceLine.next_event_after(timed_event)` returns the event a tie leads
    to: the next one in the measure, else the first one of the very next
    measure. It is `None` at the end of the line, and where the next measure
    has no voice of that number or an empty one.
  - Offsets and lengths are fractions of a whole note, the unit of
    `Duration.length()`: beat 3 of a 3/4 measure is offset 1/2.
  - A full-measure rest lasts the measure's length in force. With no time
    signature in force yet, it falls back to its written length; the checks
    that need a time signature skip that measure anyway. The measure's length
    is `TimeSignature.measure_length()`.
  - `ScorePosition`s sort in time order: measure index first, then offset.
- Later, `vertical_slice_at(score, position)`: every note sounding at that
  position, across all parts and voices. This answers "what is the harmony at
  bar 12, beat 3?" with one call, without changing the stored model.

## How later features plug in

| Feature | Where it goes | Kind of change |
|---|---|---|
| Lyrics | `Note.lyrics`, `Lyric(verse_number, text, syllabic)` per verse, default empty. A syllable held over several notes stands on the first one only | new optional field |
| Chords in one voice | `Chord` holding `Note`s, each with its own id, provenance and tie | new union member |
| Grace notes | `GraceNote` | new union member |
| Fermata over a rest | `Rest.has_fermata` | new optional field |
| Double and final bar lines | `Measure.closing_bar_line` (`ClosingBarLine`), None for a single line | new optional field |
| Repeats, endings | `Measure.repeat_marks` (`RepeatMarks`); `views/playback_order.py` expands them for MIDI, the same order for all parts | new optional field |
| D.C., D.S., Fine, segno, coda | `Measure.jump_marks` (`JumpMarks`: segno, coda start, "To Coda", Fine, and a `JumpInstruction`); `views/playback_order.py` takes each jump once | new optional field |
| Several staves per part | `staff_number` on `Voice`, `printed_clefs` per staff | none, already in v1 |
| Transposing instruments | `Part.transposition`, see [transposing parts](#transposing-parts) | new optional field |
| Harmony analysis | an AI review layer reading vertical slices | none |
| Tuplets | `Duration.tuplet`, a `TupletRatio` (3 in the time of 2 for a triplet); the export draws the brackets. Two limits: no nested tuplets, and no stored group, so a group is taken to end where its written lengths add up (`views/tuplet_groups.py`) | new optional field |

What every such change costs:

- Every function that handles events uses an exhaustive `match` ending in
  `typing.assert_never`, so pyright flags each place to update when a new
  event type arrives.
- Optional fields with defaults keep existing constructors and tests working.
- If the AI should read the new feature, its output schema changes. The
  schema version is part of the stored-result key, so pages are read again
  once, on purpose.

## Review layers

Rule checks and future AI review layers share one protocol, so a new layer is
one new module.

```mermaid
flowchart LR
    score[/Score and views/]
    layer[Review layer<br/>rule checks, AI harmony, ...]
    issues[/ReviewIssue list/]

    score --> layer --> issues
```

- `ReviewLayer` protocol: a `name` and
  `async run(score) -> tuple[ReviewIssue, ...]`. A layer never changes the
  score.
- Rule checks are pure and live in `domain/review/`.
- AI layers call the AI and live in `llm/review/`, with their own input and
  output models and versioned prompts.
- Async for all layers, because AI layers wait on the network.

## Open

- Staff and voice layout for choir scores: decided (Andreas, 2026-12-21),
  split into two parts (default) or kept joint per shared staff; piano or
  organ is one `Part` over several staves; see [roadmap v3](../roadmap/v3-shared-staves.md#model-changes).
