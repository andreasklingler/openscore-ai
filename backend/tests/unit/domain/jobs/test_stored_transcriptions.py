from tests.support.sample_transcriptions import sample_cache_key, sample_record


def test_record_repr_leaves_out_the_output() -> None:
    record = sample_record(cache_key=sample_cache_key())

    assert "measures" not in repr(record)
