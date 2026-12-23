# Score model

[Back to overview](README.md) · Details: [score model module](modules/score-model.md)

Our own typed model of a piece of music. It sits between the AI output and the
export formats. v1 uses one part with one voice. The levels already allow
several parts and voices, so a vocal score adds data, not a new structure.
Chords, lyrics and other features are additive extensions; see the
[score model module](modules/score-model.md).

## Levels

```mermaid
flowchart TD
    score[Score<br/>title, composer]
    part[Part<br/>e.g. Soprano]
    measure[Measure<br/>index, printed signatures]
    voice[Voice<br/>one line of events]
    event[Event<br/>Note or Rest]

    score -- "1..n" --> part
    part -- "1..n" --> measure
    measure -- "1..n" --> voice
    voice -- "0..n" --> event
```

## Measure and events

```mermaid
classDiagram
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
        provenance
    }
    Measure *-- Note : via Voice
    Measure *-- Rest : via Voice
```

A `?` marks an optional field.

## Where an element came from

Every `Measure`, `Note` and `Rest` carries this, so review can highlight it on
the page image and offer other readings.

```mermaid
classDiagram
    class Provenance {
        page_number
        bounding_box
        confidence 0 to 1
        alternative_readings
    }
```

## Decisions

- **Stable element ids.** Every part, measure, note and rest has an `ElementId`, so
  an issue, a highlight and a fix all point at the same element.
- **The AI always gives a best guess.** Where it is unsure, it gives a low
  confidence and, if it can, alternative readings. There is no "unreadable"
  element.
- **Only printed signatures are stored.** A measure holds time signature, key
  and clef only where they are written on the page. The signature in effect at
  any measure is computed by a named function. This keeps what the sheet says
  apart from what we infer, so checks can spot suspicious changes.
- **Durations are exact fractions** of a whole note (a dotted quarter is 3/8),
  never floats, so measure sums are exact.
- **Pitch** is step, alteration and octave (like MusicXML), not a MIDI number,
  so spelling (F sharp vs G flat) survives.
- **Measures belong to parts**, like MusicXML's part-wise layout. A full score
  is several parts with the same measure numbers.
- **Immutable.** Applying a fix creates a new `Score`; nothing is changed in
  place.
- **Words.** `Note.lyrics` holds the syllable sung on a note, one per verse.
- **Planned extensions:** staves per part for piano-like parts.

## Models and conversions per abstraction level

| Abstraction level | Model | Kind |
|---|---|---|
| Uploaded file | `UploadedDocument` | Pydantic (boundary) |
| Job | `Job` with `JobState` and `PageStatus` (StrEnums) | dataclass |
| Page image | `PageImage` | dataclass |
| AI output for one page | `VoicedPageOutput`; with marks also `MarksPageOutput` | Pydantic (validates AI output) |
| Stored AI result | `StoredTranscription` (output plus provenance) | dataclass |
| Layout of a page | `PageLayout` | dataclass |
| One page, internal | `MultiStaffPage` | dataclass |
| Whole piece | `Score` and the classes above | dataclass |
| Review | `ReviewIssue`, `SuggestedFix`, `ReviewDecision` | dataclass |
| User decision from the browser | `ReviewDecisionRequest` | Pydantic (API input) |

Named conversions, each tested:

- `multi_staff_page_from_voiced_output`: AI output to internal page model
- `assemble_score_from_voiced_pages`: pages to one `Score`
- `review_decision_from_request`: API input to domain decision
- `apply_suggested_fix`: `Score` plus fix to a new `Score`
- `musicxml_from_score`, `midi_from_score`, `pdf_from_musicxml`: export
