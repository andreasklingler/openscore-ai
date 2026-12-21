# v7: instruments

[Back to roadmap](README.md) · Previous: [v6 photos and AI review](v6-photos-and-ai-review.md)

## Goal

Read the orchestra staves of the target sheet. Choir comes first (Andreas,
2026-12-21), so instruments are the last step to the full score.

## Scope

| Feature | What it means on the page |
|---|---|
| Transposing instruments | e.g. a clarinet staff in one sharp, a horn staff with no key, while the strings are in one flat |
| Instrument pairs on one staff | two players ("a 2" or stems up and down), read like two singers on one staff in [v3](v3-shared-staves.md), but kept joint by default (one part, two voices) |
| Instrument names and abbreviations | to map staves to parts when staves come and go |

## Model changes

- **Transposition.** Optional `Part.transposition` (interval from written to
  concert pitch). `Pitch` stays the pitch as written, with the key signature
  and earlier accidentals applied. The module spec calls this "sounding
  pitch" today ([score model](../modules/score-model.md#v1-types),
  [export](../modules/export.md)), which is the same thing as long as no part
  transposes; when v7 starts, both pages change that wording to "written
  pitch, accidentals applied". Nothing changes for existing parts. Views and
  checks that compare parts use a new named function
  `concert_pitch(note, part)`. MIDI export (`sounding_notes.py`) applies
  `Part.transposition`, and the prompt asks for written pitch on
  transposing staves ([A6](assumptions.md)).
- **Multi-staff parts** other than piano and organ (those come in v3), e.g.
  harp. `Voice.staff_number` and per-staff clefs (already in v1).
- **Instruments.** Optional `Part.instrument` (a StrEnum of the instruments
  we meet, which gives the default transposition and range).
- When v7 starts, the [score model module](../modules/score-model.md#how-later-features-plug-in)
  table gains `Part.instrument` next to the planned transposition.

## Pipeline changes

- Part mapping also uses instrument names and abbreviations at the start of
  each system, and the instrument's usual clef and key.
- The reading prompt gets each staff's instrument and transposition from the
  layout, if [A6](assumptions.md) shows the model needs it.
- Instrument pairs on one staff are read like two singers on one staff
  ([v3](v3-shared-staves.md#pipeline-changes)).

## New checks

- Key signatures agree across parts after transposition.
- Notes stay in the instrument's range.

## Evaluation and exit criteria

- Answer keys: a short orchestral excerpt with at least one transposing
  instrument and one instrument pair on a staff.
- Exit (proposal): every transposing part detected; `pitch_accuracy` on
  transposing parts no more than 3 percentage points below non-transposing
  ones.
- Assumptions tested: A6, and A5 again for instrument pairs.

## Open

- Which instruments Andreas's scores use, for the `Part.instrument` list.
