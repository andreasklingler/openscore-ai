"""What reading a page one system at a time needs: the bands, their keys and the joined result.

A band's notes are read like a page of their own, so each band has its own stored result. The
key names the page image and the band's place rather than the cropped bytes, so a stored result
is found again without cutting the image.
"""

from app.domain.jobs.content_hash import ContentHash, content_hash_of_bytes
from app.domain.sheet.system_bands import SystemBand
from app.llm.call_provenance import LlmCallProvenance
from app.llm.transcription.stage import StoredTranscription
from app.llm.transcription.system_merge import BandReading, merged_page_output


def band_image_hash(*, image_hash: ContentHash, band: SystemBand) -> ContentHash:
    """Name a band of a page image."""
    text = f"{image_hash.sha256_hex}:band:{band.top:.6f}:{band.bottom:.6f}"
    return content_hash_of_bytes(text.encode("utf-8"))


def joined_transcription(
    *, bands: tuple[SystemBand, ...], results: tuple[StoredTranscription, ...]
) -> StoredTranscription:
    """Join the results of a page's bands into the result of the page."""
    readings = tuple(
        BandReading(band=band, output=result.output)
        for band, result in zip(bands, results, strict=True)
    )
    return StoredTranscription(
        output=merged_page_output(readings),
        schema_version=results[0].schema_version,
        provenance=_joined_provenance(tuple(result.provenance for result in results)),
    )


def _joined_provenance(calls: tuple[LlmCallProvenance, ...]) -> LlmCallProvenance:
    """Sum the tokens; the calls ran at once, so the longest one is the time they took."""
    durations = [
        call.call_duration_seconds for call in calls if call.call_duration_seconds is not None
    ]
    return LlmCallProvenance(
        provider=calls[0].provider,
        model=calls[0].model,
        prompt_version=calls[0].prompt_version,
        timestamp=max(call.timestamp for call in calls),
        input_tokens=sum(call.input_tokens for call in calls),
        output_tokens=sum(call.output_tokens for call in calls),
        call_duration_seconds=max(durations) if len(durations) == len(calls) else None,
    )
