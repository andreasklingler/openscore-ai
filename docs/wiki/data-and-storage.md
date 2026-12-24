# Data models and storage

[Back to the overview](README.md) · Spec: [score model](../spec/score-model.md)

## The data at each level

```mermaid
flowchart TD
    ai[AI output: Pydantic] --> page[Page: dataclasses]
    page --> score[Score: dataclasses]
    score --> stored[Stored score: Pydantic JSON]
    score --> api[API response: Pydantic]
    score --> files[MusicXML, MIDI, PDF]
```

| Level | Types | Conversion |
|---|---|---|
| AI answer | [`VoicedPageOutput`](../../backend/app/llm/transcription/voiced_output_schema.py) | [voiced_page_conversion.py](../../backend/app/llm/transcription/voiced_page_conversion.py) |
| Page | [`MultiStaffPage`](../../backend/app/domain/sheet/pages.py), [`PageSystem`](../../backend/app/domain/sheet/pages.py), [`PageStaff`](../../backend/app/domain/sheet/pages.py), [`PageMeasure`](../../backend/app/domain/sheet/pages.py) | [voice_assembly.py](../../backend/app/domain/assembly/voice_assembly.py) |
| Score | [`Score`](../../backend/app/domain/score/score.py) → [`Part`](../../backend/app/domain/score/score.py) → [`Measure`](../../backend/app/domain/score/measure.py) → [`Voice`](../../backend/app/domain/score/measure.py) → [`Note`](../../backend/app/domain/score/events.py), [`Rest`](../../backend/app/domain/score/events.py), [`Chord`](../../backend/app/domain/score/events.py) | [stored_score_conversion.py](../../backend/app/storage/stored_score_conversion.py) |
| Stored | [`StoredScore`](../../backend/app/storage/stored_score.py) | |

Also on the score: [`Pitch`](../../backend/app/domain/score/pitch.py),
[`Duration`](../../backend/app/domain/score/duration.py), signatures and clefs
([signatures.py](../../backend/app/domain/score/signatures.py)), and
[`Provenance`](../../backend/app/domain/score/provenance.py): page, box, confidence, alternative
readings, origin and source (the full score or a part sheet). Score objects are immutable; a change makes a new one.

The score can also hold marks: [`Articulation`](../../backend/app/domain/score/articulation.py)s
on a note, a fermata over a rest (which the AI reading does not fill yet), [`Direction`](../../backend/app/domain/score/directions.py)s in a measure (dynamics,
words, rehearsal marks, clef changes) and a part's
[`Spanner`](../../backend/app/domain/score/spanners.py)s (slurs, hairpins). The AI reading fills
them only with `OPENSCORE_TRANSCRIPTION_READ_MARKS=true`, in a second call. The export writes them, and dynamics and hairpins set the MIDI loudness.

## Database tables

[tables.py](../../backend/app/storage/tables.py), changed only by
[migrations](../../backend/app/storage/migrations/versions). Repositories never commit; the
services do.

| Table | Holds | Repository |
|---|---|---|
| `jobs` | state, token count, part assignment, survey key | [`JobRepository`](../../backend/app/storage/job_repository.py) |
| `pages` | image hash, status, layout | [`PageRepository`](../../backend/app/storage/page_repository.py) |
| `part_sheets`, `part_sheet_pages` | further PDFs of a job, their page images and what was read from them | [`PartSheetRepository`](../../backend/app/storage/part_sheet_repository.py) |
| `reading_choices` | the confirmed choice | [`ReadingChoiceRepository`](../../backend/app/storage/reading_choice_repository.py) |
| `score_versions` | every version of a score | [`ScoreVersionRepository`](../../backend/app/storage/score_version_repository.py) |
| `review_decisions` | decisions and accepted edits | [`ReviewDecisionRepository`](../../backend/app/storage/review_decision_repository.py) |
| `job_ai_resolutions` | what the AI settled, from the first reading and from part sheets | [`AiResolutionRepository`](../../backend/app/storage/ai_resolution_repository.py) |
| `job_ai_usage` | tokens per model, for the cost shown | [`AiUsageRepository`](../../backend/app/storage/ai_usage_repository.py) |
| `stored_transcriptions` | paid page readings | [`StoredTranscriptionRepository`](../../backend/app/storage/stored_transcription_repository.py) |
| `stored_surveys` | paid survey answers | [`StoredSurveyRepository`](../../backend/app/storage/stored_survey_repository.py) |

PDFs and page images are files named by their hash
([`FileStore`](../../backend/app/storage/file_store.py)). Deleting a job
([`JobService.delete_job`](../../backend/app/services/job_service.py),
[`JobDeletionRepository`](../../backend/app/storage/job_deletion.py)) removes its rows and the
files no other job uses. Stored AI answers stay.

## Errors

The app's own errors derive from [`OpenScoreError`](../../backend/app/domain/errors.py);
[error_responses.py](../../backend/app/api/error_responses.py) turns them, invalid requests and framework
errors such as unknown routes into one JSON shape.
[`UnexpectedErrorMiddleware`](../../backend/app/api/unexpected_error_middleware.py) answers
everything else without leaking its text.
