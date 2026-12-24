"""Code that is over a size limit today, because the workspace redesign rewrites it.

The list may only get shorter: the checks fail for an entry that is no longer over its limit,
and nothing is added to it instead of splitting new code. Remove it when the redesign is built.
"""

LONG_MODULES: frozenset[str] = frozenset(
    {
        "app/api/review.py",
        "app/services/review/review_service.py",
        "app/services/worker/worker.py",
        "app/storage/repositories/part_sheet_repository.py",
    }
)

LONG_FUNCTIONS: frozenset[str] = frozenset(
    {
        "app/api/jobs.py::create_jobs_router",
        "app/api/part_sheets.py::create_part_sheets_router",
        "app/api/review.py::create_review_router",
        "app/services/review/review_service.py::_run_checks",
        "app/services/worker/worker.py::__init__",
    }
)
