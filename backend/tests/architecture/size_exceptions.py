"""Code that is over a size limit today, because the workspace redesign rewrites it.

The redesign gives every piece its own workspace; its draft spec is at
https://claude.ai/artifact/RfuAngVhqoQfoPY7Jb4inp.

The list may only get shorter: the checks fail for an entry that is no longer over its limit,
and nothing is added to it instead of splitting new code. Remove it when the redesign is built.
"""

LONG_MODULES: frozenset[str] = frozenset(
    {
        "app/api/review/review.py",
        "app/services/review/review_service.py",
        "app/services/worker/worker.py",
        "app/storage/repositories/part_sheet_repository.py",
    }
)

LONG_FUNCTIONS: frozenset[str] = frozenset(
    {
        "app/api/uploads/jobs.py::create_jobs_router",
        "app/api/uploads/part_sheets.py::create_part_sheets_router",
        "app/api/review/review.py::create_review_router",
        "app/services/worker/worker.py::JobWorker.__init__",
    }
)
