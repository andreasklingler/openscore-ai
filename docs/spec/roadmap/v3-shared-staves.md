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
| Clef changes inside a part | e.g. tenor written in bass clef, then treble |

## Model changes

The [score model](../modules/score-model.md) already has most of this; v3
makes the open decisions.

- **Staff vs voice (the open decision).** Proposal: a `Part` is a singer or
  instrument (Soprano, Alto, Clarinet 1). Two parts written on one staff stay
  two `Part`s; the layout records that they share the staff
  (`StaffAssignment` lists both parts, each with its stem direction). This
  keeps "what does the alto sing" a simple question, and export can still
  write them as one staff if wanted. The alternative, one `Part` with two
  voices, matches the page more closely but makes per-singer views harder.
  To decide with Andreas.
- **Chords.** `Chord` as a new event type holding `Note`s, each with its own
  id, provenance and tie (already planned).
- **Multi-staff parts.** `Voice.staff_number` and per-staff clefs (already in
  v1).
- **Transposition.** Optional `Part.transposition` (interval from written to
  sounding pitch). Notes keep the **written** pitch, as on the page and as in
  MusicXML; views and checks that compare parts use a named function
  `sounding_pitch(note, part)`.
- **Parts left out of a system.** Assembly fills the missing measures with
  full-measure rests whose provenance says "implied by layout" instead of a
  box, so the review can tell them from rests that are written.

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
  orchestral excerpt with at least one transposing instrument.
- Exit (proposal): voice assignment correct for 95% of notes on shared staves;
  every transposing part detected.
- Assumptions tested: A5, A6, A13.

## Open

- Staff vs voice decision above.
- Choir only first, or instruments too (see [roadmap open questions](README.md#open-questions-for-andreas)).
