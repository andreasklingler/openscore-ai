from tests.support.sample_surveys import sample_survey_record


def test_record_repr_leaves_out_the_sheet_contents() -> None:
    assert "soprano" not in repr(sample_survey_record())
