"""Which bar a bar is said to repeat, as the AI is shown it."""

import asyncio
from collections.abc import Iterator

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppSettings
from app.domain.proposals.selection import BarSelection
from app.domain.review.ai_solving.resolutions import ToldFact
from app.services.checking.check_settings import review_check_settings_from_app_settings
from app.services.review.bars_to_judge import BarFinder, CheckRequest, UserFact
from app.services.review.review_service import ReviewService
from app.storage.engine.database import create_database_engine, create_session_factory
from app.storage.engine.file_store import FileStore
from tests.integration.api.stored_jobs import StoredJobs
from tests.support.sample_scores import score_with_a_short_middle_measure


@pytest.fixture
def session_factory(app_settings: AppSettings) -> Iterator[sessionmaker[Session]]:
    engine = create_database_engine(app_settings.database_url)
    yield create_session_factory(engine)
    engine.dispose()


def test_repeated_bars_are_as_far_on_as_the_named_bar_is_from_the_first_selected_one(
    app_settings: AppSettings, session_factory: sessionmaker[Session]
) -> None:
    file_store = FileStore(data_directory=app_settings.data_directory)
    stored_jobs = StoredJobs(session_factory=session_factory, file_store=file_store)
    job = stored_jobs.create_job_ready_for_review(score=score_with_a_short_middle_measure())
    review_service = ReviewService(
        session_factory=session_factory,
        file_store=file_store,
        check_settings=review_check_settings_from_app_settings(app_settings),
    )
    finder = BarFinder(session_factory=session_factory, review_service=review_service)
    second_bar = BarSelection(measure_indices=frozenset({1}), part_ids=frozenset())
    request = CheckRequest(
        job_id=job.id,
        selection=second_bar,
        basis=UserFact(statement="The same again.", same_as_bar_index=2),
    )

    bars_to_judge = asyncio.run(finder.find(request))

    (part,) = bars_to_judge.review_state.score.parts
    assert bars_to_judge.fact == ToldFact(
        statement="The same again.", voice_names=(part.name,), repeat_offset=1
    )
