from app.domain.library.score_summary import summarize_score
from app.domain.score.basics.duration import Duration, NoteValue
from app.domain.score.basics.element_id import element_id_from_text
from app.domain.score.basics.instrument import Instrument
from app.domain.score.basics.pitch import Pitch, Step
from app.domain.score.basics.provenance import BoundingBox, Provenance
from app.domain.score.instruments.voice_type import VoiceType
from app.domain.score.marks.lyrics import Lyric, Syllabic
from app.domain.score.model.events import Note
from app.domain.score.model.measure import Measure, Voice
from app.domain.score.model.score import Part, Score

PROVENANCE = Provenance(
    page_number=1, bounding_box=BoundingBox(x0=0.1, y0=0.1, x1=0.2, y1=0.2), confidence=1.0
)


def sung_part(*, part_id: str, name: str, syllables: list[tuple[str, Syllabic]]) -> Part:
    notes = tuple(
        Note(
            element_id=element_id_from_text(f"{part_id}-n{number}"),
            pitch=Pitch(step=Step.C, alteration=0, octave=4),
            duration=Duration(note_value=NoteValue.QUARTER),
            lyrics=(Lyric(text=text, syllabic=syllabic),),
            provenance=PROVENANCE,
        )
        for number, (text, syllabic) in enumerate(syllables)
    )
    measure = Measure(
        element_id=element_id_from_text(f"{part_id}-m1"),
        index=0,
        voices=(Voice(voice_number=1, events=notes),),
        provenance=PROVENANCE,
    )
    return Part(element_id=element_id_from_text(part_id), name=name, measures=(measure,))


def test_first_words_join_syllables_and_stop_after_six_words() -> None:
    syllables = [("Ky", Syllabic.BEGIN), ("ri", Syllabic.MIDDLE), ("e", Syllabic.END)]
    syllables += [(word, Syllabic.SINGLE) for word in ["one", "two", "three", "four", "five"]]
    syllables += [("six", Syllabic.SINGLE)]
    part = sung_part(part_id="P1", name="Sopran", syllables=syllables)

    summary = summarize_score(Score(title="Messe", parts=(part,)))

    assert summary.texts.title == "Messe"
    assert summary.texts.first_words == "Kyrie one two three four five"


def test_voices_come_from_part_names_in_choir_order_and_instruments_once() -> None:
    bass = sung_part(part_id="P1", name="Bass", syllables=[])
    soprano = sung_part(part_id="P2", name="S.", syllables=[])
    organ = Part(
        element_id=element_id_from_text("P3"),
        name="Organ",
        instrument=Instrument.ORGAN,
        measures=sung_part(part_id="P3", name="Organ", syllables=[]).measures,
    )

    summary = summarize_score(Score(parts=(bass, soprano, organ)))

    assert summary.voice_types == (VoiceType.SOPRANO, VoiceType.BASS)
    assert summary.instruments == (Instrument.ORGAN,)
    assert summary.texts.first_words is None
