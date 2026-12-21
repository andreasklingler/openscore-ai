# v3 work packages

[Back to v3](v3-shared-staves.md) · [Back to roadmap](README.md) · [v2 packages](v2-work-packages.md)

[v3](v3-shared-staves.md) split into packages, in the same format and process
as the [v2 packages](v2-work-packages.md): one package = one feature = one
PR, under about 400 changed lines with tests, reviewed by the code-reviewer
agent, and each package updates the module spec it changes in the same PR.

v3 is what most of Andreas's sheets need (2026-12-21): S/A and T/B on shared
staves, sometimes with piano or organ. **It starts once v2's pipeline switch
(37) is merged**; packages that change v2 code wait for the v2 package that
wrote it.

## Design decisions for v3

- **Assignment before conversion.** v3 maps staves to parts per system (by
  labels, clefs and the previous system), so element ids can no longer come
  from the staff's place. The assignment is computed from the stored layout
  and the labels in the AI output first; page conversion then takes it as
  input and gives every element the id of its assigned part. This settles
  the open id question on the [v3 page](v3-shared-staves.md#open).
- **Part ids by score order.** `Pk` is the k-th part in score order: parts in
  the order of their staves at the first system that shows them all, the
  upper voice of a split staff first. A page retry keeps the first read's
  assignment, so ids stay stable.
- **`AssignedVoice` gains the voice.** It holds the voice number as read on
  the staff (1 = stems up or the only voice, 2 = stems down), the part, the
  part's staff number and the voice number in the part. A split S/A staff
  gives voice 1 to Soprano (voice 1) and voice 2 to Alto (voice 1); a joint
  staff gives both to S/A as voices 1 and 2; a keyboard group gives each
  staff to the keyboard part as staves 1, 2 (and 3 for an organ pedal).
- **Default split.** A staff whose measures mostly hold two voices is
  shared. Without a confirmed choice from the sheet survey, shared staves
  are split and brace groups become one keyboard part.
- **Chords.** `Chord` is a new event type holding `Note`s, each with its own
  id, provenance and tie (already planned in the score model). Every
  exhaustive `match` over events gets a case; checks treat a chord's notes
  like notes at the same position.
- **Left-out parts** get full-measure rests with the new
  `ProvenanceOrigin.implied_by_layout`, instead of v2's `padded` measures.
- **Versions.** The next output schema and prompt versions (numbered when
  built) carry voices per measure with their stem direction, chord events and
  brace groups. Built beside the v2 path; package 72 switches over, as 37 did
  for v2.

## Order

```mermaid
flowchart TD
    w1[Wave 1<br/>62 Chord event, 65 Voice line checks, 66 Braces]
    w2[Wave 2<br/>63 Chords in checks and comparison, 64 Voices, staves and chords in export,<br/>67 Output with voices and chords]
    w3[Wave 3<br/>68 Prompt for shared and grand staves, 69 Assignment by system, 73 Evaluation with voices]
    w4[Wave 4<br/>70 Conversion with assignment]
    w5[Wave 5<br/>71 Assembly of voices into parts]
    w6[Wave 6<br/>72 Switch the pipeline to v3]
    w7[Wave 7<br/>74 Review names the voice, survey 61 Split or joint]

    w1 --> w2 --> w3 --> w4 --> w5 --> w6 --> w7
```

## Packages

| # | Package | Implements | Needs |
|---|---|---|---|
| 62 | **Chord event**: `Chord` in the `Event` union (notes with own ids, provenance, tie; one duration), every exhaustive `match` in the domain and views updated, stored score round trip (new event kind keeps old JSON valid; the format version rule decides) | [score model module](../modules/score-model.md#how-later-features-plug-in) | v2 37 |
| 63 | **Chords in checks and comparison**: rule checks treat a chord's notes like notes at the same position (low confidence, extreme pitch, note head position, ties per note); evaluation comparison compares a chord as its set of pitches | [rule checks](../modules/rule-checks.md), [evaluation module](../modules/evaluation.md) | 62 |
| 64 | **Voices, staves and chords in export**: MusicXML and MIDI with two voices on one staff, a part over two or three staves with a clef per staff, and chords; round-trip tests | [export module](../modules/export.md) | 62 |
| 65 | **Voice line checks**: `Part.voice_line_types` (voice number and `VoiceType` pairs, optional), range check per voice line, voices on a shared staff crossing for longer than a beat, clef plausible for the voice type | [v3 new checks](v3-shared-staves.md#new-checks), [rule checks](../modules/rule-checks.md) | v2 40, survey 52 |
| 66 | **Braces**: detect curly braces (keyboard) apart from square brackets (choir) at system starts; `SystemLayout` gains brace groups; layout format version raised | [layout module](../modules/layout.md), [v3 pipeline changes](v3-shared-staves.md#pipeline-changes) | v2 47 |
| 67 | **Output with voices and chords**: next schema version, measures hold `voices` (voice number, stem direction, events) and `kind = chord` events; conversion into the page types (not live) | [transcription module](../modules/transcription.md#output-schema) | 62 |
| 68 | **Prompt for shared and grand staves**: next prompt version; the layout hint names brace groups; asks for both voices of a shared staff by stem direction and for chords; not live | [transcription module](../modules/transcription.md#prompt) | 66, 67 |
| 69 | **Assignment by system**: `AssignedVoice` with read voice number and voice number in part; `staff_assignments_from_pages` maps each system by labels (abbreviations like `S.`, `Ten.`), clefs and the previous system; shared staves split by default or as chosen; brace groups as one part; part ids by score order | [layout module](../modules/layout.md#part-assignment) | 66, 67 |
| 70 | **Conversion with assignment**: page conversion takes the assignment and gives ids from the assigned parts; left-out parts get full-measure rests with `ProvenanceOrigin.implied_by_layout` | [conversion and assembly](../modules/transcription.md#conversion-and-assembly) | 69 |
| 71 | **Assembly of voices into parts**: assembly builds split, joint and keyboard parts from the assigned voices; ties followed per voice line | [assembly with several parts](../modules/transcription.md#assembly-with-several-parts) | 70 |
| 72 | **Switch the pipeline to v3**: worker, page retry and readability move to the new schema, prompt and assembly; retry keeps the first read's assignment; the v2 path is removed | [transcription stage](../stages/3-transcription.md), [page retry](../modules/review.md#retrying-a-page) | 64, 68, 71 |
| 73 | **Evaluation with voices**: answer keys with two voices per staff, chords and keyboard parts on several staves; lines compared per part and voice number, whether our score split or joined | [evaluation module](../modules/evaluation.md), [v3 evaluation](v3-shared-staves.md#evaluation-and-exit-criteria) | 63 |
| 74 | **Review names the voice**: issue messages and the issue list name part and voice ("Alto, bar 12"; "S/A voice 2" for a joint part); highlights unchanged | [review module](../modules/review.md) | 72 |

Survey package 61 (split or joint, keyboard groups on the confirm screen)
needs 72 and the survey's 57; see the
[survey packages](v2-work-packages.md#add-on-sheet-survey).

## When v3 is done

All packages merged, then an evaluation run on Andreas's typical sheets
(S/A and T/B with piano or organ), against the
[v3 exit criteria](v3-shared-staves.md#evaluation-and-exit-criteria).
