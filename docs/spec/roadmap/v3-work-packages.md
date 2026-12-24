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
  from the staff's place (`part_id_for_staff` goes away in 72). The mapping
  works on `StaffReading`s, a summary per staff position taken from the AI
  output (`staff_readings_from_output`: printed label, clef, how many measures
  were read and how many of them hold two voices, brace group from the stored
  `PageLayout`). Page conversion then
  takes the assignment as input and gives every element the id of its
  assigned part. (Changed later: conversion numbers ids by staff, and only
  assembly gives them their part, see
  [assembly of voices into parts](../modules/transcription.md#assembly-of-voices-into-parts-v3).)
- **Part ids by score order.** `Pk` is the k-th part in score order: parts in
  the vertical order of their staves, taken from the system that shows the
  most parts and merged with parts first seen elsewhere in the place their
  neighbours give them; the upper voice of a split staff comes first. A page
  retry keeps the first read's assignment, so ids stay stable.
- **`AssignedVoice` gains the voice.** It holds the voice number as read on
  the staff (1 = stems up or the only voice, 2 = stems down), the part, the
  part's staff number and the voice number in the part. A split S/A staff
  gives voice 1 to Soprano (voice 1) and voice 2 to Alto (voice 1); a joint
  staff gives both to S/A as voices 1 and 2; a keyboard group gives each
  staff to the keyboard part as staves 1, 2 (and 3 for an organ pedal).
- **One written voice on a shared staff is unison.** In closed score, a
  measure with only one voice on a split shared staff is sung by both parts
  (a silent part has its rest written), so it goes to both parts, each copy
  with its own ids. On a joint staff it stays voice 1.
- **Split, joint and the user's choice.** A staff whose measures mostly hold
  two voices is shared. The assignment takes an optional
  `StaffLayoutChoice` (per first-system staff: split or joint, keyboard
  group or not, skip). Without one, shared staves are split, and a brace
  group becomes one part only when a printed label on one of its staves
  names an instrument one player reads on several staves (see
  [v3 model changes](v3-shared-staves.md#model-changes)); otherwise its
  staves stay separate parts. Survey package 61 fills the choice from the
  confirmed `ReadingChoice`, pre-filled from the survey. A combined label ("S. A.", "Sopran Alt") is split into two
  part names; a joint part is named after both ("S/A").
- **Skipped parts in v3.** Staves of a skipped part are still read (the
  prompt can't skip a staff that only the assignment identifies) and
  dropped after assignment. The cost saving of skipping stays for sheets
  where every system shows every staff: on a page where the layout finds all
  staves in every system, the prompt says not to read the skipped staff's
  notes (package 58).
- **Staff counts that differ** between systems are normal in v3 (left-out
  parts). v2's `StaffCountMismatch` page issue is raised only when the
  mapping can't place a staff.
- **Chords.** `Chord` is a new event type holding `Note`s, each with its own
  id, provenance and tie; the chord itself has no `ElementId` (MusicXML only
  carries ids on notes and measures). Note ids in a chord extend the event's
  id: `P2-pg3-m5-v1-e4-n1`, `-n2`, ... from the lowest note up.
- **Stored score format 2.** The chord kind in the stored event union and the
  new `ProvenanceOrigin.implied_by_layout` change what stored JSON may hold,
  so the format version goes to 2 once, in 62; the reader accepts 1 (valid
  as 2 without change) and 2.
- **Left-out parts** get full-measure rests with
  `ProvenanceOrigin.implied_by_layout`, instead of v2's `padded` measures.
- **Versions.** The next output schema and prompt versions (numbered when
  built) carry voices per measure with their stem direction, chord events and
  brace groups. Built beside the v2 path; package 72 switches over, as 37 did
  for v2.

## Order

```mermaid
flowchart TD
    w1[Wave 1<br/>62 Chord type and stored format, 65 Voice line checks, 66 Braces]
    w2[Wave 2<br/>63 Chord in the event union]
    w3[Wave 3<br/>64 Voices and staves in export, 67 Output with voices and chords,<br/>73 Evaluation with voices, 75 Chords wherever notes are handled]
    w4[Wave 4<br/>68 Prompt for shared and grand staves, 69 Mapping per system]
    w5[Wave 5<br/>76 Part ids, names and voices]
    w6[Wave 6<br/>70 Conversion with assignment]
    w7[Wave 7<br/>71 Assembly of voices into parts]
    w8[Wave 8<br/>72 Switch the pipeline to v3, 77 Crossing voices check]
    w9[Wave 9<br/>74 Review names the voice, survey 61 Split or joint]

    w1 --> w2 --> w3 --> w4 --> w5 --> w6 --> w7 --> w8 --> w9
```

## Packages

| # | Package | Implements | Needs |
|---|---|---|---|
| 62 | **Chord type and stored format 2**: `Chord` dataclass (not yet in the `Event` union), `ProvenanceOrigin.implied_by_layout`, `StoredChord` and its conversions, stored score format version 2 with the reader accepting 1 | [score model module](../modules/score-model.md#storage) | v2 37 |
| 63 | **Chord in the event union**: `Chord` joins `Event`; every exhaustive `match` with `assert_never` gets its case: views, `storage/formats/stored_score_conversion.py`, `exporters/musicxml/music21_export.py` (a music21 chord with an id per note), `domain/comparison/score_comparison.py` (a chord compared as its set of pitches), `domain/assembly/part_assembly.py` and `domain/score/model/score.py` (a chord's notes are elements with ids), `rule_checks/rhythm/measure_duration.py` (a chord counts its one duration), `rule_checks/pitch/tie_target.py` (a tie into a chord leads to the chord note of the same pitch), `domain/review/handling/apply_fix.py` (a note of a chord is replaced inside its chord; see [rule checks](../modules/rule-checks.md)) | [score model module](../modules/score-model.md#how-later-features-plug-in), [export module](../modules/export.md), [evaluation module](../modules/evaluation.md) | 62 |
| 64 | **Voices and staves in export**: MusicXML and MIDI with two voices on one staff and a part over two or three staves with a clef per staff; round-trip tests | [export module](../modules/export.md) | 63 |
| 65 | **Voice line checks**: `Part.voice_line_types` (voice number and `VoiceType` pairs, optional), range check per voice line, clef plausible for the voice type | [v3 new checks](v3-shared-staves.md#new-checks), [rule checks](../modules/rule-checks.md) | v2 40, survey 52 |
| 66 | **Braces**: detect curly braces (keyboard, and in handwritten choir scores also voices) apart from square brackets (choir) at system starts; `SystemLayout` gains brace groups; layout format version raised | [layout module](../modules/layout.md), [v3 pipeline changes](v3-shared-staves.md#pipeline-changes) | v2 47 |
| 67 | **Output with voices and chords**: next schema version, measures hold `voices` (voice number, stem direction, events) and `kind = chord` events; `staff_readings_from_output`; conversion into the page types (not live) | [transcription module](../modules/transcription.md#output-schema) | 63 |
| 68 | **Prompt for shared and grand staves**: next prompt version; the layout hint names brace groups; asks for both voices of a shared staff by stem direction and for chords; not live | [transcription module](../modules/transcription.md#prompt) | 66, 67 |
| 69 | **Mapping per system**: `StaffReading`; maps each system's staves to part identities by labels (abbreviations like `S.`, `Ten.`, combined labels like "S. A."), clefs and the previous system; staves whose line is a guess are listed in `StaffMapping.guessed_positions` | [layout module](../modules/layout.md#part-assignment) | 66, 67 |
| 70 | **Conversion with assignment**: v3 page conversion takes the assignment and gives ids from the assigned parts (chord note ids as above) | [conversion and assembly](../modules/transcription.md#conversion-and-assembly) | 76 |
| 71 | **Assembly of voices into parts**: assembly builds split, joint and keyboard parts from the assigned voices; ties followed per voice line; left-out parts get full-measure rests with `implied_by_layout`; a one-voice measure of a split shared staff is copied to both parts, each copy with its own ids; sets the optional `Part.shares_staff_with` for split pairs | [assembly of voices into parts](../modules/transcription.md#assembly-of-voices-into-parts-v3) | 70 |
| 72 | **Switch the pipeline to v3**: worker, page retry and readability move to the new schema, prompt, assignment and assembly; retry keeps the first read's assignment; skipped parts dropped after assignment; the v2 path is removed, with `part_id_for_staff`; the page issue for doubtful staves is built from `guessed_positions`; the rest of a left-out part is boxed at its staff's place from the layout | [transcription stage](../stages/3-transcription.md), [page retry](../modules/review.md#retrying-a-page) | 64, 65, 68, 71, 75 |
| 73 | **Evaluation with voices**: answer keys with two voices per staff, chords, keyboard parts on several staves and braced voice staves; lines compared per part and voice number, whether our score split or joined | [evaluation module](../modules/evaluation.md), [v3 evaluation](v3-shared-staves.md#evaluation-and-exit-criteria) | 63 |
| 74 | **Review names the voice**: the issue list and the current issue name part and voice beside the unchanged message ("Alto, bar 12"; "S/A voice 2" for a joint part); highlights unchanged | [review module](../modules/review.md) | 72 |
| 75 | **Chords wherever notes are handled**: the sites that pick notes with `isinstance` also handle a chord's notes: `exporters/sound/tie_marks.py`, `exporters/sound/sounding_notes.py`, `imaging/notes/note_head_check.py`, rule checks (`extreme_pitch`, ties from chord notes in `tie_target`) | [rule checks](../modules/rule-checks.md), [export module](../modules/export.md) | 63 |
| 76 | **Part ids, names and voices**: `AssignedVoice` with read voice number and voice number in part; `StaffLayoutChoice`; shared staves split by default or as chosen; brace groups as one part only when a staff label names an instrument (v2 package 59's name to `Instrument` table, extended for printed labels and abbreviations), else separate parts; part ids by score order; part names from labels; "mostly two voices" is judged over measures that hold notes only, so long rests don't count against a shared staff (76 adds a measures-with-notes count to `StaffReading`) | [layout module](../modules/layout.md#part-assignment) | 69 |
| 77 | **Crossing voices check**: two voices of one staff (a joint part's voices 1 and 2, or a split pair linked by `Part.shares_staff_with`) that cross for longer than a beat | [v3 new checks](v3-shared-staves.md#new-checks) | 71 |

Survey package 61 (split or joint and keyboard groups on the confirm screen)
fills 76's `StaffLayoutChoice` from the confirmed `ReadingChoice`; it needs
72 and 76 and the survey's 57. See the
[survey packages](v2-work-packages.md#add-on-sheet-survey).

## When v3 is done

All packages merged, then an evaluation run on Andreas's typical sheets
(S/A and T/B with piano or organ), against the
[v3 exit criteria](v3-shared-staves.md#evaluation-and-exit-criteria).
