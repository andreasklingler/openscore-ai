# Score model

[Back to overview](README.md)

Our own typed model of a piece of music. It sits between the AI output and the
export formats. It is built so that v1 can use one part with one voice, and a
full vocal score later needs no redesign, only more data.

## Levels

```mermaid
flowchart TD
    score[Score<br/>title, composer]
    part[Part<br/>e.g. Soprano]
    measure[Measure<br/>number, time and key signature, clef]
    voice[Voice<br/>one line of events]
    event[Event<br/>Note or Rest]

    score -- "1..n" --> part
    part -- "1..n" --> measure
    measure -- "1..n" --> voice
    voice -- "0..n" --> event
```

## Details

```mermaid
classDiagram
    class Score {
        title
        composer
        parts
    }
    class Part {
        name
        measures
    }
    class Measure {
        number
        time_signature
        key_signature
        clef
        voices
    }
    class Voice {
        number
        events
    }
    class Note {
        pitch
        duration
        tied_to_next
    }
    class Rest {
        duration
    }
    class SourceLocation {
        page_number
        bounding_box
    }
    class Confidence {
        value 0 to 1
    }

    Score *-- Part
    Part *-- Measure
    Measure *-- Voice
    Voice *-- Note
    Voice *-- Rest
    Note --> SourceLocation
    Note --> Confidence
    Rest --> SourceLocation
    Rest --> Confidence
    Measure --> SourceLocation
```

## Decisions

- **Durations are exact fractions** of a whole note (a dotted quarter is 3/8),
  never floats, so measure sums are exact.
- **Pitch** is step, alteration and octave (like MusicXML), not a MIDI number,
  so spelling (F sharp vs G flat) survives.
- **Measures belong to parts**, like MusicXML's part-wise layout. A full score
  is several parts with the same measure numbers.
- **Every element carries a source location and a confidence**, so review can
  highlight it on the page image.
- **Extensions later**: lyrics, dynamics, chords, slurs as optional fields or
  new event types, without changing existing ones.

## Models per level

Each stage has its own models (see the [conventions](../conventions.md)):

| Level | Model | Kind |
|---|---|---|
| Upload | `UploadedDocument` | Pydantic (boundary) |
| Page | `PageImage` | dataclass |
| AI output per page | `PageTranscription` | Pydantic (boundary, validates AI output) |
| Whole piece | `Score` and the classes above | dataclass |
| Review | `ReviewIssue`, `SuggestedFix` | dataclass |
