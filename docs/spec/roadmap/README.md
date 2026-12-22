# Roadmap: from one melody to a full score

[Back to overview](../README.md)

How OpenScore AI grows from v1 (one melody line) to its ultimate goal: a
hand-written full score of choir and orchestra, read into MusicXML and MIDI.
This is a spec of **direction**, not of modules. Each version gets module
specs and work packages only when it starts, and the plan changes when an
[assumption](assumptions.md) turns out wrong.

> **Status:** draft for discussion. Every version builds on numbers from the
> evaluation set, so the order and the cut between versions may move.

## The target sheet

The goal is a sheet like the example Andreas shared (2026-12-21): one page of
a hand-written full score, photographed. It holds, per page:

| What the page shows | Why it is hard | Version |
|---|---|---|
| Two systems of 7 or 8 staves each, grouped by braces | which staff belongs to which part; staves differ per system | [v2](v2-several-parts.md) |
| Instrument staves with different key signatures (one sharp, none, one flat) | transposing instruments: written pitch is not concert pitch | [v7](v7-instruments.md) |
| Two voices on one staff (stems up and down), chords | voice separation | [v3](v3-shared-staves.md) |
| Choir on two staves (upper and lower voices) with one line of lyrics between them | lyrics belong to several voices | [v4](v4-text-and-expression.md) |
| Dynamics (mf, f, sf, p), hairpins, accents, slurs, ties, "Marcato" | spanners that cross bar lines and systems | [v4](v4-text-and-expression.md) |
| Rehearsal letter "E", measure rests in resting parts | anchors for comparing with other sources | [v4](v4-text-and-expression.md), [v5](v5-part-sheets.md) |
| Separate part sheets (offered by Andreas as a double check) | a second source of the same music | [v5](v5-part-sheets.md) |
| Phone photo: curved page, shadow, a neighbouring page in view | page preparation must find and flatten the page | [v6](v6-photos-and-ai-review.md) |
| Red ink added over the blue ink | added notes, read as plain music like the blue ink | from v1 on, see [A11](assumptions.md) |

The page itself stays outside the repository, like every real sheet.

## Versions

Each version adds one kind of difficulty, so its effect on accuracy can be
measured on its own. Choir comes first (Andreas, 2026-12-21); the orchestra
staves of the target sheet come last, in v7.

```mermaid
flowchart TD
    v1[v1: one melody line<br/>scans, notes and rests]
    v2[v2: several parts<br/>one voice per staff, layout pass]
    v3[v3: shared choir staves<br/>two voices, chords, piano, organ]
    v4[v4: text and expression<br/>lyrics, dynamics, slurs]
    v5[v5: part sheets<br/>second source as double check]
    v6[v6: photos and AI review<br/>page flattening, harmony]
    v7[v7: instruments<br/>transposition, instrument staves]

    v1 --> v2 --> v3 --> v4 --> v5 --> v6 --> v7

    click v2 "https://github.com/andreasklingler/openscore-ai/blob/main/docs/spec/roadmap/v2-several-parts.md"
    click v3 "https://github.com/andreasklingler/openscore-ai/blob/main/docs/spec/roadmap/v3-shared-staves.md"
    click v4 "https://github.com/andreasklingler/openscore-ai/blob/main/docs/spec/roadmap/v4-text-and-expression.md"
    click v5 "https://github.com/andreasklingler/openscore-ai/blob/main/docs/spec/roadmap/v5-part-sheets.md"
    click v6 "https://github.com/andreasklingler/openscore-ai/blob/main/docs/spec/roadmap/v6-photos-and-ai-review.md"
    click v7 "https://github.com/andreasklingler/openscore-ai/blob/main/docs/spec/roadmap/v7-instruments.md"
```

1. [v2: several parts](v2-several-parts.md): an open score (one staff per
   part, e.g. SATB on four staves). Adds the layout pass and cross-part checks.
2. [v3: shared choir staves and keyboard](v3-shared-staves.md): two voices
   on one staff (split into two parts or kept joint), chords, piano or organ,
   parts left out of a system. Most of Andreas's sheets look like this.
3. [v4: text and expression](v4-text-and-expression.md): lyrics, dynamics,
   hairpins, articulations, slurs, rehearsal marks, tuplets and repeats.
4. [v5: part sheets](v5-part-sheets.md): upload single parts next to the
   score; disagreements become review issues.
5. [v6: photos and AI review](v6-photos-and-ai-review.md): phone photos and
   AI review layers such as harmony.
6. [v7: instruments](v7-instruments.md): transposing instruments, instrument
   pairs on one staff.

Add-ons, not tied to one version:

- [Sheet survey, metadata and reading speed](sheet-survey.md): a cheap first
  look at the sheet, reading presets, title and composer, and the levers for
  time and cost per page

Cross-cutting pages:

- [Remaining work packages](remaining-work-packages.md): what is still to
  build and in which order (Andreas, 2026-12-22); lyrics are postponed
- [v2 work packages](v2-work-packages.md): the implementation plan for v2
- [v3 work packages](v3-work-packages.md): the implementation plan for v3
- [Target pipeline and checkpoints](pipeline.md): where the sanity checks sit
  between the stages, and what happens when one fails
- [Assumptions to test](assumptions.md): what each version relies on, how we
  test it, and the plan if it is wrong

## Principles for every version

- **Measure before building.** A version starts with an evaluation run on
  sheets of its kind with the current code, and ends with a run that shows
  the gain. Its exit criteria are numbers from the evaluation set.
- **Checkpoints between stages.** Every stage hands its result through
  deterministic checks before the next stage builds on it. A failed check
  either triggers a bounded, cheap re-read or becomes a review issue; it never
  passes silently. See [pipeline](pipeline.md).
- **Cheap first, then escalate.** Read the whole page first. Only regions that
  fail a checkpoint are read again, closer up or with a stronger model.
- **As cheap as possible with good results** (Andreas, 2026-12-21). There is
  no fixed price per page. Instead, every version benchmarks models and
  escalation settings on the evaluation set and picks the cheapest setup that
  meets its exit criteria (see [benchmarking](assumptions.md#benchmarking-cost-and-quality)).
- **Additive model changes.** New features are new optional fields or new
  event types, as the [score model module](../modules/score-model.md#how-later-features-plug-in)
  requires. Layout (where things are on the page) is its own model level, not
  part of the music.
- **Answer keys grow with the versions.** Each version needs evaluation sheets
  with multi-part answer keys of its kind before its work packages start.

## Decisions (Andreas, 2026-12-21)

- **Photos last.** Phone photos stay in v6; until then a phone scanner app
  that saves a PDF is the way to send photos.
- **Red ink is plain input.** Red marks are added notes and are read like the
  rest of the music. No ink layer, no colour per element.
- **Choir first.** Instruments (transposition, instrument staves) move to v7.
- **Split or joint per shared staff** (updated 2026-12-21). Two singers on
  one staff become two `Part`s by default; the user can keep them as one
  joint part instead (see [v3](v3-shared-staves.md#model-changes)).
- **Piano and organ move to v3**, because most sheets are choir with
  keyboard.
- **Cost:** as cheap as possible with good results, chosen by benchmarking
  rather than a fixed bound per page.
