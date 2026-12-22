# v4: text and expression

[Back to roadmap](README.md) · Previous: [v3 shared choir staves](v3-shared-staves.md) · Next: [v5 part sheets](v5-part-sheets.md)

**Lyrics are postponed** (Andreas, 2026-12-22); see the
[remaining work packages](remaining-work-packages.md#step-1-dynamics-slurs-and-other-marks).

## Goal

Read everything on the page that is not a note head: lyrics, dynamics,
hairpins, articulations, slurs, rehearsal marks, tempo and expression words,
and the rhythm features left out so far (tuplets and repeats; multi-measure
rests moved to v1).

## Scope

| Feature | Model change (all additive) |
|---|---|
| Lyrics | `Note.lyrics`: a tuple of `Lyric(verse_number, text, syllabic, has_extender)`, `syllabic` a StrEnum (single, begin, middle, end) like MusicXML; a tuple because of verses (replaces the planned single `Note.lyric`) |
| One lyric line for two staves or two voices | the layout says which parts a lyric line belongs to; each part gets its own copy |
| Articulations (accent, staccato, tenuto, marcato, fermata, breath mark) | `Note.articulations`, a tuple of a StrEnum |
| Dynamics (p, mf, f, sf, fp), expression words ("Marcato") and clef changes inside a measure | `Measure.directions`, each placed by offset and staff number (already planned) |
| Hairpins and slurs | spanners: proposal `Part.spanners`, each with a kind, a start element id and an end element id, so it can cross bar lines, systems and pages |
| Rehearsal marks | a direction kind with its text ("E") |
| Tuplets | a `Tuplet` event grouping notes (design decision already noted in the score model) |
| Repeats and endings | barline fields on `Measure`; a view expands them for MIDI |
| Multi-measure rests | moved to v1 (Andreas, 2026-12-21, after the first test sheets): read as one measure with its number, expanded by page conversion into full-measure rests (see [transcription](../modules/transcription.md)). The score keeps no mark of the grouping yet; v5 alignment can add one if it needs the rests as anchors |

## Pipeline changes

- A new output schema version adds these fields. Each new field is a separate,
  measurable addition, so if one makes reading worse (a longer answer can
  lower note accuracy), it can be read in its own pass instead.
- **Lyrics pass (proposal).** Lyrics are read in a separate call per system
  with the notes already known, so the AI only places syllables. If
  hand-written German text is hard to read ([A7](assumptions.md)), the user
  pastes the text once and we only align it.

## New checks

- Every sung note has a syllable or lies under the extender or melisma of an
  earlier syllable; no syllable sits on a rest.
- Hyphenated syllables continue on the next note.
- Spanners have both ends, also across system and page breaks.
- Rehearsal marks run in order (A, B, C ...), and measure numbers run on.
- Dynamics: a hairpin ends no later than the next dynamic.

## Review screen

- Lyrics show under the rendered notes, like in the page image.
- Suggested fixes for lyrics are a different syllable split or a moved
  syllable.

## Export

MusicXML gets lyrics, directions, articulations and spanners (music21
supports all of them). MIDI takes dynamics as velocities and expands repeats.

## Evaluation and exit criteria

- Answer keys: a texted choir piece with dynamics and slurs; one sheet with
  repeats and tuplets.
- Exit (proposal): syllable text and alignment correct for 90% of sung notes;
  `pitch_accuracy` and `length_accuracy` no more than 2 percentage points
  below v3 on the same sheets.
- Assumptions tested: A7, A13.

## Open

- Several verses (strophic songs): planned in the model (verse number), but
  read only if Andreas has such sheets.
