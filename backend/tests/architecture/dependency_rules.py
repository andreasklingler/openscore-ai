"""Which part of the app may use which: the one place where that is decided.

For every folder of `app` with subfolders, each child lists the siblings it imports from. The
structure checks fail on any difference, so a new dependency is a design decision: add it here
in the same change and say why in the pull request. Dependencies must never form a circle.

The structure rules themselves are in docs/conventions.md, section 2.
"""

ALLOWED_DEPENDENCIES: dict[str, dict[str, frozenset[str]]] = {
    # Entry points (api, worker_main, evaluation) use services; services use the technical
    # folders; everything builds on domain and core.
    "app": {
        "api": frozenset({"core", "domain", "services"}),
        "core": frozenset(),
        "domain": frozenset(),
        "evaluation": frozenset({"core", "domain", "llm", "services", "storage"}),
        "exporters": frozenset({"core", "domain"}),
        "imaging": frozenset({"domain"}),
        "llm": frozenset({"core", "domain"}),
        "main": frozenset({"api", "core", "exporters", "services", "storage"}),
        "openapi_schema_export": frozenset({"core", "main"}),
        "services": frozenset({"core", "domain", "exporters", "imaging", "llm", "storage"}),
        "storage": frozenset({"core", "domain"}),
        "worker_main": frozenset({"core", "llm", "services", "storage"}),
    },
    # The music itself, from the score model up to reviewing and comparing it.
    "app/domain": {
        "assembly": frozenset({"parts", "score", "shared", "sheet"}),
        "comparison": frozenset({"parts", "review", "score", "shared", "sheet"}),
        "jobs": frozenset({"score", "shared"}),
        "part_sheets": frozenset({"review", "score"}),
        "parts": frozenset({"score", "shared", "sheet"}),
        "review": frozenset({"jobs", "parts", "score", "shared", "sheet"}),
        "score": frozenset({"shared"}),
        "shared": frozenset(),
        "sheet": frozenset({"jobs", "score", "shared"}),
    },
    "app/domain/part_sheets": {
        "comparing": frozenset(),
        "reviewing": frozenset({"comparing"}),
    },
    "app/domain/parts": {
        "assignment": frozenset({"mapping", "model"}),
        "mapping": frozenset({"model"}),
        "model": frozenset(),
    },
    "app/domain/review": {
        "ai_solving": frozenset({"handling", "harmony", "model", "rule_checks"}),
        "corrections": frozenset({"ai_solving", "handling", "model", "rule_checks"}),
        "handling": frozenset({"model"}),
        "harmony": frozenset(),
        "model": frozenset(),
        "rule_checks": frozenset({"handling", "model"}),
    },
    "app/domain/review/rule_checks": {
        "basics": frozenset(),
        "layer": frozenset({"basics", "pitch", "rhythm", "structure"}),
        "pitch": frozenset({"basics"}),
        "rhythm": frozenset({"basics"}),
        "structure": frozenset({"basics"}),
    },
    "app/domain/score": {
        "basics": frozenset(),
        "instruments": frozenset({"basics"}),
        "marks": frozenset({"basics"}),
        "model": frozenset({"basics", "instruments", "marks"}),
        "views": frozenset({"basics", "marks", "model"}),
    },
    "app/evaluation": {
        "answers": frozenset(),
        "command": frozenset({"answers", "reports", "runs"}),
        "reports": frozenset({"answers", "runs"}),
        "runs": frozenset({"answers"}),
    },
    "app/exporters": {
        "musicxml": frozenset({"notation", "sound"}),
        "notation": frozenset(),
        "pdf": frozenset(),
        "sound": frozenset(),
    },
    "app/imaging": {
        "layout": frozenset({"pixels"}),
        "notes": frozenset({"pixels"}),
        "pixels": frozenset(),
    },
    # `calls` is how any AI call is made; each other folder is one kind of call.
    "app/llm": {
        "calls": frozenset(),
        "providers": frozenset({"calls"}),
        "review": frozenset({"calls", "transcription"}),
        "survey": frozenset({"calls"}),
        "transcription": frozenset({"calls"}),
    },
    "app/llm/transcription": {
        "conversion": frozenset({"schemas"}),
        "lyrics": frozenset({"conversion", "marks", "notes", "schemas"}),
        "marks": frozenset({"conversion", "notes", "schemas"}),
        "notes": frozenset({"conversion", "schemas"}),
        "schemas": frozenset(),
    },
    # One folder per use case. `common` holds the steps several of them share.
    "app/services": {
        "common": frozenset(),
        "export": frozenset({"common"}),
        "jobs": frozenset({"common"}),
        "part_sheets": frozenset({"common", "reading", "review", "survey"}),
        "reading": frozenset(),
        "review": frozenset({"common", "jobs"}),
        "survey": frozenset({"reading"}),
        "worker": frozenset({"common", "part_sheets", "reading", "review", "survey"}),
    },
    "app/services/reading": {
        "arrangement": frozenset(),
        "pages": frozenset(),
        "transcription": frozenset({"arrangement", "pages"}),
    },
    "app/storage": {
        "engine": frozenset(),
        "formats": frozenset(),
        "repositories": frozenset({"engine", "formats"}),
    },
}
