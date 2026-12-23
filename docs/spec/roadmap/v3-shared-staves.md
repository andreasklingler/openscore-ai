# v3: shared choir staves and keyboard

[Back to roadmap](README.md) · Previous: [v2 several parts](v2-several-parts.md) · Next: [v4 text and expression](v4-text-and-expression.md)

Implementation plan: [v3 work packages](v3-work-packages.md).

## Goal

Read the staff layouts of a real choir score: two singers on one staff,
chords (a part split into divisi), a piano or organ on a grand staff, and
parts that are left out of systems where they rest. Most of Andreas's sheets
are like this (2026-12-21: S/A and T/B on shared staves, sometimes with piano
or organ), so v3 comes right after v2. Other instruments come in
[v7](v7-instruments.md).

## Scope

| Feature | What it means on the page |
|---|---|
| Two voices on one staff | choir upper voices (soprano and alto) on one staff, stems up for one, down for the other |
| Chords | several note heads on one stem, e.g. a divisi |
| Piano or organ | one part on a grand staff (two staves joined by a brace, organ sometimes three), with chords and two voices per staff |
| Parts left out of a system | a system shows only the parts that play; the rest rest |
| Clef changes at a measure start | e.g. tenor written in bass clef, then treble; changes inside a measure need `Measure.directions` and come in [v4](v4-text-and-expression.md) |

## Model changes

The [score model](../modules/score-model.md) already has most of this.

- **Split or joint, per shared staff** (Andreas, 2026-12-21). The user
  chooses for each shared staff whether its two singers become two `Part`s
  (Soprano, Alto) or one joint `Part` (S/A) with two voices. Default: two
  parts, as decided earlier, since that keeps "what does the alto sing" a
  simple question. Both fit the model as it is: a joint part has
  `Voice(voice_number=1)` and `Voice(voice_number=2)` on staff 1. The layout
  records the stem direction of each voice either way. The choice is made in
  the [sheet survey's](sheet-survey.md#parts-and-instruments) confirm step,
  or kept at the default.
- **Voice types of a joint part.** `Part.voice_type` is for a part with one
  singer. A joint part gets a new optional `Part.voice_line_types` (pairs of
  voice number and `VoiceType`), and the range check works per voice line.
- **Piano and organ.** One `Part` over several staves:
  `Voice.staff_number` and per-staff clefs exist since v1. The layout marks
  staves joined by a brace as one group. A brace alone is not enough:
  Andreas's handwritten choir scores also brace voice staves (a two-staff
  closed score S/A + T/B). A brace group becomes one instrument part only
  with evidence:
  - a printed label on any staff of the group that names an instrument that a
    single player reads on several staves
    (the name to `Instrument` table of v2 package 59, which package 76
    extends for printed labels, with German and English abbreviations, for example `Klavier`,
    `Pno.`, `Orgel`), read on the page;
  - or the user's choice in the confirm step, which survey package 61
    pre-fills: one part when the survey's `printed_label` (through the same
    table) and performers name one instrument that a single player reads on
    several staves (piano, organ, harpsichord, harp,
  harmonium, celesta, accordion), else separate parts.

  Otherwise its staves stay separate parts, and shared staves among them
  are split as usual.
- **Chords.** `Chord` as a new event type holding `Note`s, each with its own
  id, provenance and tie (already planned).
- **Parts left out of a system.** v2 assembly already fills the missing
  measures with empty `padded` measures and flags them. v3 fills them with
  full-measure rests instead, because a left-out part rests there. Their box
  is the measure column for now, since the read page holds no layout; package
  72 narrows it to the staff's place from the layout where the staff is
  drawn. The existing `ProvenanceOrigin` gains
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
  ([assembly of voices into parts](../modules/transcription.md#assembly-of-voices-into-parts-v3)).
  v3 decides where ids get their part before mapping by label (see Open).
- **Grand staves.** The layout detects curly braces (see the
  [layout module](../modules/layout.md#how-braces-are-found)) and marks brace groups; the
  prompt asks for a keyboard part's staves together, with chords and two
  voices per staff. A choir bracket is not a brace group.
- Reading a shared staff asks for both voices at once; if voices get mixed up
  ([A5](assumptions.md)), each voice is read in its own call.

## New checks

- Each voice on a shared staff fills its measure on its own.
- Voices on a shared staff that cross (alto above soprano) for longer than a
  beat are suspicious.
- Clef plausible for the part (a bass clef in a soprano part is suspicious).

## Evaluation and exit criteria

- Answer keys: two choir pieces in closed score (SA and TB staves), one of
  them with piano or organ, and one handwritten choir score whose voice
  staves are joined by a curly brace. MuseScore writes a shared staff as one part with
  two voices; comparison is per voice line (part and voice number), so it
  works the same whether our score splits the staff or keeps it joint.
- Exit (proposal): `event_error_rate` per line on shared staves no more than
  3 percentage points above that of single-voice staves on the same sheets;
  keyboard parts within 10 points of choir lines (chords are harder); no
  braced voice staves merged into one instrument part.
- Assumptions tested: A5, A13.

## Open

- A unison measure of a split shared staff is copied to both parts. A review
  fix on one copy doesn't change the other.
- A piano or organ brace with no instrument label and no confirm step
  reads as separate parts. The v3 evaluation run shows how often this
  happens; if often, the survey's instrument kind could count without the
  confirm step.
- Element ids, part ids, `AssignedVoice`, skipped parts and chord ids are
  settled in the [v3 work packages](v3-work-packages.md#design-decisions-for-v3).
- Organ pedal staff: read as staff 3 of the organ part when the survey labels
  it as pedal (see [sheet survey](sheet-survey.md#parts-and-instruments)).
