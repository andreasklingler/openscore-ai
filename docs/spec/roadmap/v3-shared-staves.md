# v3: shared choir staves

[Back to roadmap](README.md) · Previous: [v2 several parts](v2-several-parts.md) · Next: [v4 text and expression](v4-text-and-expression.md)

## Goal

Read the staff layouts of a real choir score: two singers on one staff,
chords (a part split into divisi), and parts that are left out of systems
where they rest. Instruments come later, in [v7](v7-instruments.md)
(Andreas, 2026-12-21: choir first).

## Scope

| Feature | What it means on the page |
|---|---|
| Two voices on one staff | choir upper voices (soprano and alto) on one staff, stems up for one, down for the other |
| Chords | several note heads on one stem, e.g. a divisi |
| Parts left out of a system | a system shows only the parts that play; the rest rest |
| Clef changes at a measure start | e.g. tenor written in bass clef, then treble; changes inside a measure need `Measure.directions` and come in [v4](v4-text-and-expression.md) |

## Model changes

The [score model](../modules/score-model.md) already has most of this.

- **One part per singer** (decided by Andreas, 2026-12-21). A `Part` is a
  singer (Soprano, Alto). Two parts written on one staff stay two `Part`s;
  the layout records that they share the staff (its `voices` list both
  parts, each with its stem direction). This keeps "what does the alto sing"
  a simple question, and export can still write them as one staff if
  wanted.
- **Chords.** `Chord` as a new event type holding `Note`s, each with its own
  id, provenance and tie (already planned).
- **Parts left out of a system.** v2 assembly already fills the missing
  measures with empty `padded` measures and flags them. v3 fills them with
  full-measure rests instead, because a left-out part rests there. Their box
  is the staff's place in that system from the layout (or the system's box if
  the staff is not drawn), and the existing `ProvenanceOrigin` gains
  `implied_by_layout`, so the review can tell them from written rests and
  from `padded` measures.

## Pipeline changes

- The layout stage records stem directions per shared staff and which parts
  each system shows (a system with fewer staves).
- Part mapping per system now uses labels, clefs and the previous system,
  since staves come and go. Element ids must then follow the assigned part,
  not the staff's place in the system: in v2, read measures get `Pk` from
  staff *k* while measures filled by assembly get the assigned part's id, so
  label mapping alone would give a filled measure the id of a read one
  ([assembly with several parts](../modules/transcription.md#assembly-with-several-parts)).
  v3 decides where ids get their part before mapping by label (see Open).
- Reading a shared staff asks for both voices at once; if voices get mixed up
  ([A5](assumptions.md)), each voice is read in its own call.

## New checks

- Each voice on a shared staff fills its measure on its own.
- Voices on a shared staff that cross (alto above soprano) for longer than a
  beat are suspicious.
- Clef plausible for the part (a bass clef in a soprano part is suspicious).

## Evaluation and exit criteria

- Answer keys: two choir pieces in closed score (SA and TB staves). MuseScore
  writes a shared staff as one part with two voices; the answer-key reader
  splits it into one compared line per singer by voice number, the same way
  our model splits it into parts.
- Exit (proposal): `event_error_rate` per line on shared staves no more than
  3 percentage points above that of single-voice staves on the same sheets.
- Assumptions tested: A5, A13.

## Open

- Where element ids get their part once mapping uses labels: either ids
  are rewritten after part assignment (no reordering needed), or the
  assignment is computed before page conversion, from the stored
  `PageLayout` and the labels, and conversion takes it as input.
- A piano or organ part next to the choir comes in [v7](v7-instruments.md).
