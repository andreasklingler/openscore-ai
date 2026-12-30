from dataclasses import replace

from app.domain.part_sheets.reviewing.issue_builder import ConfirmedPartSheet
from app.domain.part_sheets.reviewing.review_layer import (
    PartSheetComparisonLayer,
    filled_words_issues,
    score_with_sheet_words,
)
from app.domain.review.handling.apply_fix import apply_suggested_fix
from app.domain.review.model.issues.review_issue import SuggestedFix
from app.domain.score.basics.element_id import ElementId
from app.domain.score.marks.lyrics import Lyric, Syllabic
from app.domain.score.model.events import notes_of_event
from app.domain.score.model.score import Score
from app.storage.formats.stored_score_edit import (
    edits_from_stored_accepted_edits,
    stored_accepted_edits_from_edits,
)
from tests.support.sample_part_scores import PartNotes, score_of_parts


def sung_score(*measures: str) -> Score:
    """One part; each measure is written as its syllables, one per quarter note."""
    words = tuple(measure.split() for measure in measures)
    steps = tuple("CDEF"[: len(measure)] for measure in words)
    score = score_of_parts(PartNotes(part_id="P1", name="Bass", measures=steps))
    part = score.parts[0]
    sung_measures = tuple(
        replace(
            measure,
            voices=(
                replace(
                    measure.voices[0],
                    events=tuple(
                        replace(note, lyrics=_lyrics(text))
                        for event, text in zip(measure.voices[0].events, texts, strict=True)
                        for note in notes_of_event(event)
                    ),
                ),
            ),
        )
        for measure, texts in zip(part.measures, words, strict=True)
    )
    return replace(score, parts=(replace(part, measures=sung_measures),))


def _lyrics(text: str) -> tuple[Lyric, ...]:
    """A `.` stands for a note without a syllable."""
    return () if text == "." else (Lyric(text=text, syllabic=Syllabic.SINGLE),)


def with_a_syllable_added(*, score: Score, syllable: Lyric) -> Score:
    """The score with the syllable added to its very first note."""
    part = score.parts[0]
    measure = part.measures[0]
    first_note, *other_events = measure.voices[0].events
    (note,) = notes_of_event(first_note)
    sung_note = replace(note, lyrics=(*note.lyrics, syllable))
    voice = replace(measure.voices[0], events=(sung_note, *other_events))
    new_measure = replace(measure, voices=(voice,))
    new_part = replace(part, measures=(new_measure, *part.measures[1:]))
    return replace(score, parts=(new_part,))


def words_of(score: Score) -> list[str]:
    return [
        " ".join(
            "".join(lyric.text for note in notes_of_event(event) for lyric in note.lyrics) or "."
            for event in measure.voices[0].events
        )
        for measure in score.parts[0].measures
    ]


def sheet(score: Score) -> ConfirmedPartSheet:
    return ConfirmedPartSheet(
        source_number=2, name="bass.pdf", part_id=ElementId("P1"), sheet_score=score
    )


def test_a_bar_without_words_takes_those_of_the_part_sheet() -> None:
    score = sung_score(". .", "Ru he")

    filled = score_with_sheet_words(score=score, sheets=(sheet(sung_score("e wi", "Ru he")),))

    assert words_of(filled) == ["e wi", "Ru he"]


def test_a_bar_with_words_keeps_them() -> None:
    score = sung_score("e .")

    filled = score_with_sheet_words(score=score, sheets=(sheet(sung_score("e wi")),))

    assert words_of(filled) == ["e ."]


def test_differing_words_are_an_issue_whose_fix_takes_the_sheets_words() -> None:
    score = sung_score("e we")
    layer = PartSheetComparisonLayer(sheets=(sheet(sung_score("e wi")),))

    (issue,) = layer.find_issues(score)

    assert issue.check_name == "part_sheet_words"
    assert isinstance(issue.suggested_action, SuggestedFix)
    fixed = apply_suggested_fix(score=score, fix=issue.suggested_action)
    assert words_of(fixed) == ["e wi"]
    assert layer.find_issues(fixed) == ()


def test_punctuation_and_capitals_are_no_difference() -> None:
    layer = PartSheetComparisonLayer(sheets=(sheet(sung_score("herr gib")),))

    assert layer.find_issues(sung_score("Herr, gib")) == ()


def test_a_words_fix_survives_storage() -> None:
    layer = PartSheetComparisonLayer(sheets=(sheet(sung_score("e wi")),))
    (issue,) = layer.find_issues(sung_score("e we"))
    assert isinstance(issue.suggested_action, SuggestedFix)
    edits = issue.suggested_action.edits

    stored = stored_accepted_edits_from_edits(edits)

    assert edits_from_stored_accepted_edits(stored) == edits


def test_a_one_verse_sheet_leaves_the_second_verse_alone() -> None:
    score = sung_score("e we")
    second_verse = Lyric(verse_number=2, text="zwo", syllabic=Syllabic.SINGLE)
    score = with_a_syllable_added(score=score, syllable=second_verse)

    (issue,) = PartSheetComparisonLayer(sheets=(sheet(sung_score("e wi")),)).find_issues(score)

    assert isinstance(issue.suggested_action, SuggestedFix)
    fixed = apply_suggested_fix(score=score, fix=issue.suggested_action)
    assert words_of(fixed) == ["ezwo wi"]


def test_the_filled_bars_are_listed_once_per_sheet() -> None:
    score = sung_score(". .", "A men", ". .")

    (issue,) = filled_words_issues(
        score=score, sheets=(sheet(sung_score("Ky ri", "A men", "e le")),)
    )

    assert issue.message == "Words of bars 1, 3 come from part sheet 'bass.pdf'."
    assert issue.is_settled


def test_a_score_with_its_own_words_lists_nothing_filled() -> None:
    score = sung_score("A men")

    assert filled_words_issues(score=score, sheets=(sheet(sung_score("A men")),)) == ()
