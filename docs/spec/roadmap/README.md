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
| Instrument staves with different key signatures (one sharp, none, one flat) | transposing instruments: written pitch is not sounding pitch | [v3](v3-shared-staves.md) |
| Two voices on one staff (stems up and down), chords | voice separation | [v3](v3-shared-staves.md) |
| Choir on two staves (upper and lower voices) with one line of lyrics between them | lyrics belong to several voices | [v4](v4-text-and-expression.md) |
| Dynamics (mf, f, sf, p), hairpins, accents, slurs, ties, "Marcato" | spanners that cross bar lines and systems | [v4](v4-text-and-expression.md) |
| Rehearsal letter "E", measure rests in resting parts | anchors for comparing with other sources | [v4](v4-text-and-expression.md), [v5](v5-part-sheets.md) |
| Separate part sheets (offered by Andreas as a double check) | a second source of the same music | [v5](v5-part-sheets.md) |
| Phone photo: curved page, shadow, a neighbouring page in view | page preparation must find and flatten the page | [v6](v6-photos-and-ai-review.md) |
| Red ink added over the blue ink | annotations or corrections from someone else | [v6](v6-photos-and-ai-review.md) |

The page itself stays outside the repository, like every real sheet.

## Versions

Each version adds one kind of difficulty, so its effect on accuracy can be
measured on its own.

```mermaid
flowchart TD
    v1[v1: one melody line<br/>scans, notes and rests]
    v2[v2: several parts<br/>one voice per staff, layout pass]
    v3[v3: shared staves<br/>two voices, chords, transposition]
    v4[v4: text and expression<br/>lyrics, dynamics, slurs]
    v5[v5: part sheets<br/>second source as double check]
    v6[v6: photos and AI review<br/>flattening, ink colours, harmony]

    v1 --> v2 --> v3 --> v4 --> v5 --> v6

    click v2 "https://github.com/andreasklingler/openscore-ai/blob/main/docs/spec/roadmap/v2-several-parts.md"
    click v3 "https://github.com/andreasklingler/openscore-ai/blob/main/docs/spec/roadmap/v3-shared-staves.md"
    click v4 "https://github.com/andreasklingler/openscore-ai/blob/main/docs/spec/roadmap/v4-text-and-expression.md"
    click v5 "https://github.com/andreasklingler/openscore-ai/blob/main/docs/spec/roadmap/v5-part-sheets.md"
    click v6 "https://github.com/andreasklingler/openscore-ai/blob/main/docs/spec/roadmap/v6-photos-and-ai-review.md"
```

1. [v2: several parts](v2-several-parts.md): an open score (one staff per
   part, e.g. SATB on four staves). Adds the layout pass and cross-part checks.
2. [v3: shared staves](v3-shared-staves.md): two voices on one staff, chords,
   multi-staff parts, transposing instruments, parts left out of a system.
3. [v4: text and expression](v4-text-and-expression.md): lyrics, dynamics,
   hairpins, articulations, slurs, rehearsal marks, tuplets and repeats.
4. [v5: part sheets](v5-part-sheets.md): upload single parts next to the
   score; disagreements become review issues.
5. [v6: photos and AI review](v6-photos-and-ai-review.md): phone photos, ink
   colours, and AI review layers such as harmony.

Cross-cutting pages:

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
- **Additive model changes.** New features are new optional fields or new
  event types, as the [score model module](../modules/score-model.md#how-later-features-plug-in)
  requires. Layout (where things are on the page) is its own model level, not
  part of the music.
- **Answer keys grow with the versions.** Each version needs evaluation sheets
  with multi-part answer keys of its kind before its work packages start.

## Open questions for Andreas

- **Order of v5 and v6.** Photos come last because a scanner app on the phone
  already flattens pages into a PDF. If Andreas will mostly photograph sheets,
  photo support moves up to right after v2.
- **Red ink.** Should red marks be part of the result (corrections by the
  composer), a separate layer you can switch off (a conductor's marks), or be
  ignored?
- **Instrument parts.** Is the goal the full score with orchestra, or the
  choir parts first with instruments later? Choir-only would let v3 skip
  transposition.
- **Staff vs voice** for two singers on one staff: see the proposal in
  [v3](v3-shared-staves.md#model-changes).
- **Cost bound per page.** A dense full-score page will need several AI calls.
  What may one page cost at most? The bound is enforced in tokens by the
  existing sheet budget; the first evaluation runs give the real cost per
  page to decide on.
