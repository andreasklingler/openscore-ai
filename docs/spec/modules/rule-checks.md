# Module: rule checks

[Back to rule checks stage](../stages/4-rule-checks.md) · [Back to overview](../README.md)

The detailed spec of `domain/review/`: the issue and fix types, the v1 check
list, and how decisions survive a re-check. Everything here is pure domain
code: no I/O, no AI, no config imports.

## Parts

```mermaid
flowchart TD
    service[Review service<br/>services/]
    layer[Rule check layer<br/>domain/review/]
    checks[One function per check]
    page_issues[/Page issues<br/>from missing pages/]
    issues[/ReviewIssue list/]

    service -- "score, settings" --> layer --> checks --> issues
    service --> page_issues --> issues
```

- `RuleCheckLayer` implements the `ReviewLayer` protocol from the
  [score model module](score-model.md#review-layers). It builds the views once
  and runs every check. Its constructor takes the run's `RuleCheckSettings`
  and `failed_page_numbers` (a `frozenset[int]` of pages that could not be
  read).
- `RuleCheckSettings` is a frozen dataclass in `domain/review/`. The service
  builds it from the app config (`review_low_confidence_threshold`,
  `review_max_ledger_lines`) and passes it in.
- `CheckContext` holds the score, the settings, the failed page numbers and
  one `PartViews` per part (effective signatures and timed events), so
  score-level checks can be added later without changing it.
- Each check is a pure function
  `check_<name>(context: CheckContext) -> tuple[ReviewIssue, ...]`. Adding a
  check means one new function plus its tests, and one line in the layer's
  list of checks.
- The service adds page issues (one per page missing from the score: its
  status is not `ok`, see [review API](review.md#api)) after
  every check run, and sorts the list.

## Issues and fixes

```mermaid
classDiagram
    class ReviewIssue {
        issue_id
        check_name
        level
        target_id?
        page_number?
        position?
        message
        suggested_action?
        other_fixes
    }
    class SuggestedFix {
        description
        edits
    }
    class RetryPage {
        page_number
    }
    ReviewIssue --> SuggestedFix
    ReviewIssue --> RetryPage
```

| Type | Fields and rules |
|---|---|
| `IssueId` | NewType of str: check name + target id (or page number) + finding key |
| `IssueLevel` | StrEnum: page, element, measure, part, score |
| `target_id` | the one element the issue is about; `None` for page and score issues |
| `page_number`, `position` | where to show it; `position` is a `ScorePosition` from the timed events; `None` where it doesn't apply |
| `message` | English text for the user; never contains AI output verbatim |
| `suggested_action` | `SuggestedFix`, `RetryPage` or `None`, matched with `assert_never` |
| `ScoreEdit` | union of `ReplaceEvent`, `RemoveTie`, `SetPrintedKeySignature`, `SetPrintedClef` (with `staff_number`), `AppendRest` (measure, voice, new rest id, duration), `RemoveEvent`, `InsertEvent` (measure, voice, new event id, the event it follows or none for the start, the note or rest); each names its target `element_id`; a `SetPrinted*` value may be `None` to remove the printed sign |
| `SuggestedFix.edits` | one or more `ScoreEdit`s, applied together |
| `other_fixes` | further `SuggestedFix`es to choose from instead of the suggested one, best first |
| `ReviewDecision` | `issue_id`, `DecisionKind` (StrEnum: accept, keep) and `fix_index` (which offered fix, 0 is the suggested one) |

- `InsertEvent`: the new event takes the measure's page and box and gets confidence 1.0. It is
  also put into the voice as read before correction, so undoing the correction keeps it.
- `apply_suggested_fix(score, fix) -> Score` applies the edits to a new
  `Score`. If a target id no longer exists it raises `StaleEditError`.
- `ReplaceEvent` keeps the target's `element_id`, even for note to rest. The
  new event keeps the old box and gets confidence 1.0 (confirmed by the user).
- New fix kinds later are new members of the `ScoreEdit` union.

## Checks

| Check | Level | Finding key | Finds | Suggested fix |
|---|---|---|---|---|
| `check_low_confidence` | element or measure | `confidence` | a note, rest or measure below `low_confidence_threshold` (0.6) | best alternative reading, if any; else none |
| `check_measure_duration` | measure | voice number | per voice line: event lengths don't match the time signature in force; an empty voice and a full-measure rest mixed with other events count as mismatches | up to three ranked ways to make it add up (see [duration fixes](#duration-fixes)) |
| `check_tie_target` | element | `tie` | a tie whose next event is a rest, a different pitch, or missing at the end of the voice line | remove the tie |
| `check_missing_start_signatures` | measure | `time` or `clef` | the first measure prints no time signature or no clef | none |
| `check_page_break_signatures` | part (target: the page's first measure) | `key`, `clef` (staff 1) or `clef-staffN` | a page's first measure prints a key or clef different from what was in force at the previous page's last measure; nothing is flagged where nothing was in force yet | remove the printed sign, so the earlier one stays in force |
| `check_extreme_pitch` | element | `range` | a note more than `max_ledger_lines` (5) outside the staff (twice that for an instrument part, meaning one with `Part.instrument` or several staves), via `staff_position(pitch, clef)` in `domain/score/instruments/staff_position.py` (diatonic steps above the bottom line), which handles `treble_octave_down`; or, on a voice line with a voice type (see [voice ranges](#voice-ranges)), a note outside that voice type's usual range; or, in an instrument part, a note whose [concert pitch](score-model.md#transposing-parts) lies outside what the instrument plays (`domain/score/instruments/instrument_ranges.py`, generous ranges; none for keyboards, harp, percussion and unknown instruments, and none while the transposition of an instrument that may be written transposed, such as a horn or a euphonium, is unknown) (WP121). A note with several findings gets one issue naming them all | none |
| `check_voice_clef` (v3, WP65) | measure | `clef` | where a clef comes into force on staff 1 that suits none of the part's voice types (soprano: treble; alto: treble, alto; tenor: treble octave down, treble, tenor, bass; bass: bass); a staff shared by voices needs to suit only one (so a treble clef on a T/B staff passes, because tenors may read it); reported once, not at repeats | none |
| `check_crossing_voices` (v3, WP77) | measure (the upper voice's) | `crossing` | voices 1 and 2 of a joint part, or the two parts of a split shared staff (the first in the score is the upper one), where a note of the lower voice is higher than one of the upper voice for longer than a beat (a dotted quarter in 6/8, 9/8 and 12/8) without a break, within the measure; instrument parts, and shared staves whose singers were not recognised as choir voices, are not checked | none |
| `check_note_alignment` (v2, WP39; off unless `review_alignment_tolerance` is set, as the boxes' precision (A4) is not measured) | measure | `alignment` | the first measure of a system where notes that start together on different staves (of one part or several) have box middles further apart than the tolerance (a share of the page width). A staff counts with its leftmost note head; the parts of a split shared staff are one staff. The staff furthest off names the part, with two staves the upper one. Padded notes and notes without a system are left out | none |
| `check_part_signatures` (WP48) | measure | `time` or `key` | a part whose time signature in force differs from the other parts', or whose key differs from the other sung parts'. A transposing instrument is compared by the key that sounds (WP121); a horn or trumpet part without a key signature is not, because they are often written so. Other instrument parts may transpose unnoticed and are not compared; reported where a part starts to differ, on that part | none |
| `check_measure_count` (WP48) | measure (the part's first of the system) | `bars` | a part with another number of bars in a system than the stored page layout shows. Only where bar lines were searched, the system has at least two staves that agree on the count, a much narrower first or last stretch may be read as a bar or not, as many systems were read as found and the system has no padded measure; the measures of a multi-measure rest share a box and count once | none |
| `check_spanner_ends` (v4, WP97) | element (a note that is there) | kind and both end ids, or the kind of an unpaired end | a slur or hairpin whose start or end was not read (not reported where the partner may be on a failed page) or whose note was removed, or that ends before it starts; one that lost both notes is not reported | none |
| `check_rehearsal_order` (v4, WP97) | measure | mark text | a rehearsal mark (a number, or one letter, also doubled) that does not come after the one before it in the same part; gaps are fine; reported once when several parts share it | none |
| `jump_targets` | measure | a D.C., D.S. or "To Coda" whose segno, coda or Fine is marked nowhere it could be | none |
| `check_broken_words` | element | verse and `unfinished` or `unstarted` | in the first voice of a part, a word that stops at its hyphen or a syllable that continues no word; not where a repeat sign, ending, jump or failed page lies between | none |
| `check_slurred_syllable` | element | both end ids of the slur | a syllable of the first verse on a note after the first one of a slur; a chord is one note; one issue per slur | none |
| `check_odd_dynamic` | measure | the time in the bar | at one time, three or more parts print a dynamic and all but one agree; `sf`, `sfz` and `fp` are left out | none |
| `transcription_failed` (from the service) | page | page number | a page that could not be read | `RetryPage` |

The AI is never asked about issues of the last three checks of words and marks.

With chords (v3): a chord counts its one duration; a tie into a chord leads to
the chord's note of the same pitch; and each chord note is an element of its
own, with its own issues and fixes. Because a chord has one duration, a fix
that gives one of its notes another duration gives it to all of them. A fix
that changes only a note's pitch leaves the other notes as they are.

A rest reading of a chord note is never suggested as a fix, and
`apply_suggested_fix` rejects a rest aimed at a chord note: replacing the whole
chord would delete notes the user was never asked about. The best reading that
is not a rest is offered instead, if there is one. Only a fix that targets the
whole chord may replace it with a rest; no such fix exists yet.

Readings of several notes of one chord that only give it the same new duration
count as one reading for `check_measure_duration`.

Skips, to avoid false findings:

- Parts with `Part.instrument` or on several staves (WP83) may use twice the
  ledger lines, a fixed factor; parts with an instrument also get no voice
  range or voice clef check, but the instrument's own range. Duration and tie checks work per voice line, so on
  a grand staff each staff's voices are checked on their own.

- Checks that need a time signature or clef skip measures where none is in
  force yet; `check_missing_start_signatures` reports that once.
- Ties and page breaks next to a failed page are not checked: a failed page
  number lies between the two pages. When a tie leads nowhere, the far end is
  the page of the next measure, or the end of the score when no measure
  follows. Assembly already drops ties before a failed page, so
  this is a safety net.
- A time signature printed at a page start is a real change, so it is not
  flagged.

Thresholds live in `RuleCheckSettings`; the usual voice ranges are domain
constants in `domain/score/instruments/voice_type.py`, not settings.

### Voice ranges

Added in v2 (WP40), in `domain/score/instruments/voice_type.py`:

- `VoiceType` (StrEnum: soprano, alto, tenor, bass) and
  `voice_type_from_part_name(part_name) -> VoiceType | None`. The first word
  of the name, lower case and without a trailing dot, decides: `soprano`,
  `sopran`, `s`; `alto`, `alt`, `a`; `tenor`, `t`; `bass`, `baß`, `basso`,
  `b`. Numbers after it are ignored (`Soprano 2`, `Tenor I`). Any other name
  (`Melody`, `Part 1`, `Bariton`) has no voice type, and its notes get only
  the ledger-line check.
- Which voice type a voice line has (`domain/score/model/part_voice_types.py`): in
  a part with `Part.voice_line_types` (a joint S/A part, WP65) the entry for
  its voice number, and none without an entry; else `Part.voice_type` when it
  is set; none when `Part.instrument` is set, so a "Bass clarinet" never gets
  a choir range; the name decides only when none of these is set.
- `VoiceRange(lowest, highest)` with `is_below(pitch)` and `is_above(pitch)`,
  both ends included, compared by `semitones_above_c0(pitch)` in
  `domain/score/basics/pitch.py` (sounding pitch, so `Cb4` counts as `B3`).
- `USUAL_VOICE_RANGES`, sounding pitches: soprano G3 to C6, alto D3 to F5,
  tenor A2 to C5, bass C2 to F4. They widen the common choir ranges
  (soprano C4 to A5, alto F3 to D5, tenor C3 to A4, bass E2 to E4) by a few
  semitones; the soprano's G3 comes from the [v2 page](../roadmap/v2-several-parts.md#new-checks).
  A read-only `Mapping`.
- The voice range does not need a clef, so it is checked also where no clef
  is in force; the ledger-line part is skipped there.
- Known gaps of the name fallback: labels like `Sop.`, `Ten.`, `S1` or `Contralto` are not
  recognised (they fall back to the ledger-line check), and a shared staff
  labelled `Tenor Bass` (v3) would count as tenor.
- Message, e.g. "This E3 is below the usual soprano range (G3 to C6). Please
  check its pitch and the clef." ("Please check its pitch." where no clef is
  in force); with both findings, "This G0 needs 7 ledger
  lines below the staff and is below the usual bass range (C2 to F4). ..."

## Duration fixes

Added with WP80, in `rule_checks/rhythm/duration_fixes.py`. No AI call is made. The
candidates for a voice that does not fill its measure:

- an alternative reading of one note or rest;
- another duration (at most one dot) for one note, chord or rest;
- for a short voice, rests added at its end (ids `<measure id>-v<voice>-fix<n>`);
- for a long voice, one rest removed; if nothing else works, notes and rests
  removed from the end, then rests added.

A tie that would then lead somewhere else is removed by the same fix. Ranking:
a rhythm another voice of the same measure already has, then the AI's
alternative, then the element the AI was least sure about, then the smallest
change. Fixes with the same result count once. The first three are offered.

A voice may be right as it is in these cases. Then nothing is worked out, and
only the one alternative reading that makes it fit is offered, if exactly one
does:

- a short first or last bar where all its voices stop at the same point
  (pickup and its completion);
- a bar where two or more voices all stop at the same point (split bar);
- more than half of at least four voices under a time signature do not fit
  (the time signature is probably misread);
- a padded measure.

An empty voice gets no fix.

## Pre-correction

Added with WP81, at Andreas's request (2026-12-22). It is the one exception to
"the app never changes a note on its own": a bar that does not add up is never
valid, so showing it as read helps nobody.

- `pre_correct_bars(score)` (`domain/review/corrections/automatic/pre_correction.py`) runs after
  assembly, on the first reading and on every page retry. It applies the best
  [duration fix](#duration-fixes) to each voice that has one and cannot be
  right as read. Changed notes keep their confidence: nobody confirmed them.
- The voice keeps what was read in `Voice.events_as_read`, stored as an
  optional field. An accepted change to one of its notes is made there too.
- `check_measure_duration` flags every such voice with the same issue id as a
  mismatch, `is_pre_corrected`, and says what was changed and what was read.
  Its fixes are the other ranked ways and "Restore what was read"
  (`RestoreReadEvents`, followed by the other way's edits).
- Keep confirms the correction. Because the id is the same, a decided bar gets
  no further duration issue, also after restoring what was read.
- On a page retry, a voice with a decided duration issue is taken over from
  the last score version after the other fixes are replayed
  (`replay_keeping_decided_bars`), so a changed ranking cannot alter it.
- Known limit: a tie that assembly dropped before a failed page does not come
  back in a decided bar.

## Decisions and re-checks

```mermaid
flowchart TD
    decide[User decides on an issue]
    store[Store ReviewDecision<br/>by issue_id]
    apply[Accepted: apply the fix<br/>to a new Score]
    recheck[Run all checks again]
    filter[Hide issues that already<br/>have a decision]
    list[/Open issues/]

    decide --> store --> apply --> recheck --> filter --> list
    store -- kept --> recheck
```

- An accepted fix usually removes the finding itself (for low confidence,
  because the event is now confirmed with confidence 1.0).
- A kept issue comes back with the same id and is hidden by its decision.
  Deliberate trade-off: a "keep" hides that finding on that element for good,
  even if later edits change why it fires. The finding key per check keeps
  this narrow.
- A new finding caused by a fix has a new id and shows up as a new issue.
- Page issues store no decision. Accepting one starts the retry; if the page
  fails again, the issue simply appears again.
- Order: page issues first by page, then the others by page and position, then
  score issues.

## Open

- Thresholds (0.6 confidence, 5 ledger lines) and the usual voice ranges are
  first guesses, to be tuned on the evaluation set.
- Pickup bars and incomplete last bars: `check_measure_duration` must allow
  them once the model supports pickups.
