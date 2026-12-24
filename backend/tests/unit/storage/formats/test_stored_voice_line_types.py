"""The voice line types of a shared part in stored score JSON."""

import json
from dataclasses import replace

from app.domain.score.instruments.voice_type import VoiceLineType, VoiceType
from app.domain.score.model.score import Score
from app.storage.formats.stored_score import stored_score_from_json
from app.storage.formats.stored_score_conversion import stored_score_from_score
from app.storage.formats.stored_score_loading import score_from_stored_score
from tests.support.sample_scores import smallest_score


def shared_part_score() -> Score:
    (part,) = smallest_score().parts
    voice_line_types = (
        VoiceLineType(voice_number=1, voice_type=VoiceType.SOPRANO),
        VoiceLineType(voice_number=2, voice_type=VoiceType.ALTO),
    )
    return Score(parts=(replace(part, voice_line_types=voice_line_types),))


def test_voice_line_types_survive_a_round_trip_through_json() -> None:
    score = shared_part_score()
    json_text = stored_score_from_score(score).model_dump_json()

    stored_score = stored_score_from_json(json_text)

    assert score_from_stored_score(stored_score) == score


def test_voice_line_types_are_stored_only_when_set() -> None:
    shared = json.loads(stored_score_from_score(shared_part_score()).model_dump_json())
    plain = json.loads(stored_score_from_score(smallest_score()).model_dump_json())

    assert shared["parts"][0]["voice_line_types"] == [
        {"voice_number": 1, "voice_type": "soprano"},
        {"voice_number": 2, "voice_type": "alto"},
    ]
    assert "voice_line_types" not in plain["parts"][0]
