# v3: shared staves

[Back to roadmap](README.md) · Previous: [v2 several parts](v2-several-parts.md) · Next: [v4 text and expression](v4-text-and-expression.md)

## Goal

Read the staff layouts of a real full score: two voices or two instruments on
one staff, chords, parts written on two staves, transposing instruments, and
parts that are left out of systems where they rest.

## Scope

| Feature | What it means on the page |
|---|---|
| Two voices on one staff | choir upper voices (soprano and alto) on one staff, stems up for one, down for the other; also "a 2" instrument pairs |
| Chords | several note heads on one stem |
| Multi-staff parts | piano or organ on a grand staff |
| Transposing instruments | e.g. clarinet staff in one sharp while the strings are in one flat |
| Parts left out of a system | a system shows only the parts that play; the rest rest |
| Clef changes at a measure start | e.g. tenor written in bass clef, then treble; changes inside a measure need `Measure.directions` and come in [v4](v4-text-and-expression.md) |

## Model changes

The [score model](../modules/score-model.md) already has most of this; v3
makes the open decisions.

- **Staff vs voice (the open decision).** Proposal: a `Part` is a singer or
  instrument (Soprano, Alto, Clarinet 1). Two parts written on one staff stay
  two `Part`s; the layout records that they share the staff
  (its `voices` list both parts, each with its stem direction). This
  keeps "what does the alto sing" a simple question, and export can still
  write them as one staff if wanted. The alternative, one `Part` with two
  voices, matches the page more closely but makes per-singer views harder.
  To decide with Andreas.
- **Chords.** `Chord` as a new event type holding `Note`s, each with its own
  id, provenance and tie (already planned).
- **Multi-staff parts.** `Voice.staff_number` and per-staff clefs (already in
  v1).
- **Transposition.** Optional `Part.transposition` (interval from written to
  concert pitch). `Pitch` stays the pitch as written, with the key signature
  and earlier accidentals applied. The module spec calls this "sounding pitch"
  today ([score model](../modules/score-model.md#v1-types),
  [export](../modules/export.md)), which is the same thing as long as no part
  transposes; when v3 starts, both pages change that wording to "written
  pitch, accidentals applied". Nothing changes for existing parts. Views and checks that
  compare parts use a new named function `concert_pitch(note, part)`. MIDI
  export (`sounding_notes.py`) applies `Part.transposition`, and the prompt
  asks for written pitch on transposing staves ([A6](assumptions.md)).
- **Parts left out of a system.** Assembly fills the missing measures with
  full-measure rests. Their box is the staff's place in that system from the
  layout (or the system's box if the staff is not drawn), and a new optional
  `Provenance.origin` (StrEnum `read` or `implied_by_layout`, default `read`)
  lets the review tell them from rests that are written.

## Pipeline changes

- The layout stage records stem directions per shared staff and which parts
  each system shows (a system with fewer staves).
- Part mapping per system now uses labels, clefs, key signatures and the
  previous system, since staves come and go.
- Reading a shared staff asks for both voices at once; if voices get mixed up
  ([A5](assumptions.md)), each voice is read in its own call.

## New checks

- Each voice on a shared staff fills its measure on its own.
- Voices on a shared staff that cross (alto above soprano) for longer than a
  beat are suspicious.
- Key signatures agree across parts after transposition.
- Clef plausible for the part (a bass clef in a soprano part is suspicious).

## Evaluation and exit criteria

- Answer keys: a choir piece in closed score (SA and TB staves), and a short
  orchestral excerpt with at least one transposing instrument. MuseScore
  writes a shared staff as one part with two voices; the answer-key reader
  splits it into one compared line per singer by voice number, the same way
  our model splits it into parts (if the staff vs voice proposal is taken).
- Exit (proposal): `event_error_rate` per line on shared staves no more than
  3 percentage points above that of single-voice staves on the same sheets;
  every transposing part detected.
- Assumptions tested: A5, A6, A13.

## Open

- Staff vs voice decision above.
- Choir only first, or instruments too (see [roadmap open questions](README.md#open-questions-for-andreas)).
