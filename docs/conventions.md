# OpenScore AI: Implementation Rules (v1)

> These rules apply to all code in this repository, written by people or AI agents.
> `CLAUDE.md` holds the short summary; this file is the full text. Items marked *(revisit in spec)* depend on the spec.

## 0. Priorities (decided by Andreas)

When rules conflict, decide in this order:
1. **Readability**
2. **Strict typing and safety**
3. Test quality
4. Delivery speed (explicitly the lowest priority: we accept slower delivery for cleaner code)

Solo project for now; rules are still written down explicitly so AI agents follow them. The sheets are **music sheets** (handwritten scores).

## 1. General principles

- Readability over cleverness. Code is written for the next reader, not the compiler.
- **Descriptive names over short names.** Prefer `extract_measures_from_staff_region()` to `proc()`. Longer class and function names are fine if they say exactly what the thing is or does.
- **Explicit steps over compact code.** Split work into named intermediate steps (well-named local variables or helper functions) instead of chaining, nesting or one-liners. Shorter is not better if it is harder to read.
- **Few function arguments.** At most 3 parameters (excluding `self`/`cls`; enforced by ruff `PLR0913`). When more are needed, group related values into a dataclass (parameter object).
- **Call functions with keyword arguments.** Pass arguments by name, e.g. `build_measures(symbols=symbols, time_signature=time_signature)`. Positional calls are fine only for simple, obvious functions with a single argument (e.g. `len(items)`, `Path(raw_path)`). This applies to our own code, dataclass and Pydantic constructors, and to third-party calls with several arguments where the library allows names. Our own definitions mark parameters keyword-only (`*`, or `kw_only=True` on dataclasses) so the type checker enforces it; other call sites are checked by the review agent.
- **Same name inside and outside.** Ideally a variable at the call site has the same name as the parameter it is passed to (`f(variable=variable)`). Deviate only when a different name makes the calling code clearly more readable.
- Small units: functions do one thing. At most 40 lines per function and 400 lines per module (section 2).
- No dead code, no commented-out code, no speculative abstractions (YAGNI). Abstract on the third repetition, not the first.
- Pure logic is separated from I/O (HTTP, files, LLM calls) so it can be tested without mocks.
- Explicit over implicit: typed signatures, no magic numbers (use named constants).
- All code, comments, docs, commit messages and identifiers in **English**.
- Every change leaves lint, format, type check, tests and coverage green; CI blocks the merge otherwise. Suppression comments (`# noqa`, `# type: ignore`, `# pyright: ignore`) must name the specific rule and have a comment saying why. No "fix later" TODOs without an issue link (`# TODO(#12): ...`).
- Dev setup must work on Windows and Linux (no bash-only scripts as the only way to run things). CI runs on Linux only; Windows is checked by hand for now.

## 1a. Data models first

Data models are the backbone of the project: music sheets are reviewed at several levels of abstraction, and each level gets its own explicit, typed model.

- Model each abstraction level as its own set of types (e.g. scanned page -> detected symbols -> measures/voices -> full score; exact levels defined in the spec). Never reuse one loose model across levels.
- Converting between levels is done by explicit, named, tested functions (`build_measures_from_symbols(...)`), not by mutating objects in place.
- **Pydantic** for anything coming from outside and needing runtime validation: API input, LLM output, files on disk, config.
- **`@dataclass(frozen=True, slots=True, kw_only=True)`** for internal domain models; correctness is enforced by the static type checker.
- Prefer immutable models; produce new objects instead of mutating.
- Use precise types: `StrEnum` for closed value sets, `NewType` or small value classes for IDs and units (e.g. `MeasureNumber`), `Literal` only for small local flags or discriminator fields. Value sets that belong to the domain, are reused or are serialised use `StrEnum`. No bare `dict`/`tuple` as ad-hoc records.
- Data models get unit tests for their conversions and for the rules that take logic (section 5).
- **No `Any`, `cast()`, or `# type: ignore` unless truly unavoidable** (e.g. an untyped third-party API at a boundary). Each one needs a comment explaining why, and is wrapped so the untyped value does not spread.

## 1b. No code for cases that cannot happen

A check, fallback or `None` tells the reader that the case can occur. When it cannot, they look for a case that does not exist.

- **Check outside input once, where it comes in:** uploads, AI answers, files, the database, API requests and writes by another process. After that, trust the types and models; do not check the same thing again further in.
- **Narrow types.** A parameter, return value or field is `X | None` only if the value can really be missing. If every caller has a value, ask for `X`. A function that never returns `None` does not declare it.
- **A default that is a value, not `None`,** where one exists: an empty tuple or mapping, or a named constant such as `NO_STAFF_CHOICE`.
- **API responses** declare every field the server always sends as required (no `= None` default), so the frontend needs no fallback for it.
- **No shortcut the code below already handles,** such as an early return for an empty list before a loop over it. A shortcut stays if it changes the result or saves real work.
- **A new guard handles a real case:** say which, in a test or a comment.

Data-model invariants (section 1a) and guards that stop a coding mistake from silently corrupting stored data stay.

## 1c. Low cognitive load

Take specific care that the reader has to keep as little in mind as possible. The test: **someone who does not know the code understands a function in one pass, top to bottom, without re-reading it or opening another function to follow it.** The line limits of section 2 do not show this; a short function can fail it.

**Business logic comes first: it must be obvious from reading the code.** A business rule is anything the app decides about the music or the user's work (which notes are doubtful, when a bar is too long, which part a staff belongs to, what may be corrected without asking). For each rule:
- It lives in one place, in a function or predicate named after the rule in the words of the domain.
- Its conditions and limits have names, not bare numbers or raw field checks.
- It is kept apart from storage, AI calls and format handling, so it can be read on its own.
- Where the code cannot show the reason, a comment says why.
- Its docstring starts with the rule as one plain sentence, in everyday words.

This is the bar (agreed with Andreas): the rule on top, one plain loop, each condition named, nothing negated.

```python
def _suggestions_to_offer(*, suggestions, notes_changed_by_app):
    """A note gets at most one suggestion, and only if the app leaves it unchanged."""
    taken_notes = set(notes_changed_by_app)
    offered = []
    for suggestion in suggestions:
        notes = _notes_changed_by(suggestion)
        is_every_note_free = taken_notes.isdisjoint(notes)
        if is_every_note_free:
            offered.append(suggestion)
            taken_notes |= notes
    return offered
```

Whoever implements checks their own diff against these points before committing; the review agent checks every changed function against them. The points cover production code; tests follow section 5. A breach that a change adds or makes worse must be fixed. One that was there before is only a suggestion, so a small fix does not force a refactor.

1. **Few things to track.** Declare a variable right before its first use. Do not reuse a name for a second meaning. A function reassigns or mutates at most 2 of its local variables (loop variables not counted); beyond that, split it or group the values in a type.
2. **Flat flow.** At most 2 levels of nested blocks inside a function: each `if`, `for`, `while`, `with`, `try`, `switch`, `match` and inline callback body counts as one; the function body, `elif`/`else if`, `case` and JSX elements do not. Handle the exceptional cases first and return, so the normal path is not indented. Guards only for real cases (section 1b).
3. **Named, positive conditions.** A condition with more than one `and`/`or`, or one whose meaning is not obvious, gets a name (a variable or a predicate function). Ask what is true rather than what is not, wherever the code can: name the positive case (`is_new`, `is_note_free`), and return what is kept or offered rather than what is dropped. `not`, `not in` and `if not ...: continue` need a reason.
4. **One level of detail per function.** A function either lists the steps of a task or does one of them in detail, not both.
5. **No surprises.** The name says everything the function does. No hidden writes, no changing of arguments, no boolean parameter that switches between two behaviours.
6. **No needless jumps.** Extract a helper only when its name lets the reader skip its body. No wrappers that only pass a call on (unless a layer rule or an interface needs one), and no chain of tiny functions the reader must open one after another.
7. **One word per concept.** The same thing has the same name everywhere; different things have different names.
8. **Nothing dense.** Where a business rule decides what is taken, write a plain loop with named conditions. A comprehension or `map`/`filter` chain is for simple picking or converting: at most one loop and one simple condition. Do not stack several of them, or join their results with set operators, in one expression. No nested ternaries.
9. **Nothing to guess.** An order of steps that matters, or a constraint the code cannot show, gets a comment saying why.

## 2. Repository layout and structure rules

```
openscore-ai/
├── CLAUDE.md            short rules summary for humans and AI assistants
├── docs/                spec, conventions, architecture decisions (docs/adr/NNNN-title.md), code wiki
├── backend/
│   ├── app/
│   │   ├── main.py, worker_main.py, openapi_schema_export.py   entry points, wiring only
│   │   ├── core/        config (pydantic-settings), logging setup
│   │   ├── api/         FastAPI routers + request/response schemas (thin)
│   │   ├── domain/      pure models, business rules and error types (no I/O)
│   │   │                shared, score, sheet, parts, assembly, review, part_sheets, comparison, jobs
│   │   ├── services/    use cases: common, jobs, survey, reading, review, part_sheets, export, worker
│   │   ├── llm/         calls, providers, survey, transcription, review, prompts
│   │   ├── storage/     engine, formats, repositories, migrations
│   │   ├── exporters/   notation, sound, pdf
│   │   ├── imaging/     pixels, layout, notes (numpy, pure, no I/O)
│   │   └── evaluation/  accuracy runs (command line only): answers, runs, reports, command
│   └── tests/
│       ├── architecture/  the structure checks
│       ├── unit/          mirrors app/ (tests/unit/domain/score/model/...)
│       ├── integration/   API and cross-layer tests, mirrors app/ too
│       └── support/       shared sample data and fake clients
└── frontend/
    └── src/
        ├── main.tsx     starts the app (with testSetup.ts, the only loose files)
        ├── app/         root component, routing, start page
        ├── features/    one folder per screen or task (jobs, confirm, piece, review, partSheets, history, export, share)
        ├── components/  shared, presentational UI components
        ├── lib/         framework-free helpers that several areas share
        ├── listening/   the context between the player and the drawn score
        ├── api/         typed API client and DTO types
        ├── styles/      design tokens and base styles
        └── testing/     test helpers and the structure checks
```

Which code may import which is checked by [import-linter](https://import-linter.readthedocs.io/) (`lint-imports` in `backend/`), the other structure rules of `backend/app` by `backend/tests/architecture/` (rule 5's docstrings by ruff). Both run in CI.

1. **Layers, at every level.** The contracts in [`pyproject.toml`](../backend/pyproject.toml) order the children of every folder with subfolders: a child imports only from lines below its own, and children split by `|` do not import each other. The API also may not import storage, AI calls, imaging or exporters directly. A new folder must take a place in a contract, and moving one is a design decision: say why in the pull request.
2. **No circles** between folders, which the layers rule out.
3. **Modules or subfolders, never both.** A folder holds code files or subfolders. The only exception is `app/` itself with its entry points. `migrations/` follows Alembic and is not checked.
4. **At most 10 modules per folder** (without `__init__.py`). A folder that grows past it is split by topic. No test checks this; the review agent does.
5. **Every folder says what belongs in it**, in the first line of its `__init__.py` docstring; the [module index](wiki/modules.md) shows it. An `__init__.py` holds nothing else (review agent).
6. **Tests sit where the code sits:** a test file's folder matches a folder of `app/` (review agent).
7. **At most 400 lines per module and 40 lines per function** (signature and docstring not counted). Code the [workspace-per-piece redesign](https://claude.ai/artifact/RfuAngVhqoQfoPY7Jb4inp) rewrites is listed in [`size_exceptions.py`](../backend/tests/architecture/size_exceptions.py); that list only gets shorter.

Which code of `frontend/src` may import which is checked by [dependency-cruiser](https://github.com/sverweij/dependency-cruiser) (`npm run lint:architecture`), the file length by oxlint and the other structure rules by `src/testing/architecture.node.test.ts`. All run in CI.

1. **Declared dependencies.** [`.dependency-cruiser.cjs`](../frontend/.dependency-cruiser.cjs) lists what each area (each feature, `app`, `components`, `lib`, `api`) may import from; tests follow the same list and may also use `testing`. `components`, `lib` and `api` know nothing about features. A new dependency is a design decision: add it there and say why in the pull request.
2. **No circles** between files or folders.
3. **Files or folders, never both;** only `main.tsx` and `testSetup.ts` lie directly in `src`.
4. **At most 200 lines per file** (tests and styles not counted), checked by oxlint's `max-lines`. The exceptions, code the workspace redesign replaces, are listed in [`.oxlintrc.json`](../frontend/.oxlintrc.json); that list only gets shorter.
5. **At most 10 files per folder** (tests and styles not counted). No test checks this; the review agent does.

Architecture decisions that are hard to reverse get a short ADR in `docs/adr/`.

## 3. Backend (Python 3.12+, FastAPI)

### Style and tooling
- Formatter and linter: **ruff** (`ruff format`, `ruff check`). Line length 100 (already set).
- Ruff rule sets: `E, F, W, I, N, UP, B, SIM, C4, RUF, PTH, S, ANN, D` (pydocstyle, Google convention).
- Type checker: **pyright** in `strict` mode.
- Dependency management: pip + `pyproject.toml` for now; switching to **uv** with a lockfile is *(revisit in spec)*.

### Naming
- PEP 8: `snake_case` functions/variables/modules, `PascalCase` classes, `UPPER_SNAKE` constants.
- Private helpers start with `_`. No abbreviations except well-known ones (`id`, `url`, `llm`, `api`).
- Booleans read as questions: `is_valid`, `has_errors`.

### Typing and data
- Every function has full type hints, including return types. See section 1a for `Any`, Pydantic vs dataclasses.
- Use `enum.StrEnum` for closed sets of values, never bare strings (see section 1a for `Literal`).
- Config only via `pydantic-settings` (`app/core/config.py`), read from env / `.env`. No `os.environ` elsewhere.

### API
- Routers are thin: parse input, call one service, map the result. No business logic in routes.
- All routes under `/api/v1/...` (see [deployment](spec/deployment.md)). Explicit `response_model` on every route, except file downloads, which use an explicit `response_class`.
- Errors: every error answer uses one JSON shape: `{"error": {"code": "...", "message": "..."}}` (handlers in `api/shared/error_responses.py`).
  - Domain code and services raise domain exceptions, which subclass `OpenScoreError` from `domain/shared/errors.py` (it imports nothing, so every layer can use it); each subclass sets its code and HTTP status. Invariant violations in domain constructors stay plain `ValueError`s and answer 500 `internal_error`.
  - Request validation errors answer 422 `invalid_request`, with an optional `error.details` list of `{location, message}` items. Input values are never echoed.
  - Framework HTTP errors keep their status: unknown route 404 `not_found`, wrong method 405 `method_not_allowed`.
  - Unexpected exceptions answer 500 `internal_error` with a generic message. Only the exception type and request path are logged, never request bodies.
- Long-running work (multi-stage LLM review) runs as a background job with a status endpoint, not inside one request (see [upload and job lifecycle](spec/stages/1-upload.md)).

### Error handling and logging
- Never `except:` or `except Exception: pass`. Catch the narrowest exception, and either handle it or re-raise with context (`raise X from e`).
- Fail fast on invalid input; don't return `None` to signal errors.
- Use the `logging` module (structured/JSON in production), never `print`. Log at boundaries, not in every function.
- Never log secrets, API keys, or full sheet contents (sheets may contain personal data). Log IDs instead.

### Docstrings and comments
- Public modules, classes and functions get a docstring (Google style). Comments explain *why*, not *what*.

## 4. Frontend (React + TypeScript + Vite)

### Style and tooling
- TypeScript **strict** mode on (`"strict": true`), plus `noUncheckedIndexedAccess`.
- Linter: **oxlint** (already set up). Formatter: **Prettier**.
- No `any`; use `unknown` and narrow. No non-null assertions (`!`), no `as` type assertions on outside data; check for `null` or validate instead. Enforced by oxlint, together with no default exports.

### Components and naming
- Function components only, named exports (no default exports, except where a tool requires them).
- File names: `PascalCase.tsx` for components, `camelCase.ts` for everything else. One component per file.
- Hooks start with `use` and live next to the feature that uses them.
- Props get an explicit `type XxxProps = {...}`. Keep components under ~150 lines; split otherwise.
- Feature folders own their components, hooks and tests; only truly shared pieces go to `components/`.

### Data and state
- All HTTP goes through `src/api/` (typed client). No `fetch` in components.
- Server state via **TanStack Query** (see the [review module](spec/modules/review.md#api)); local UI state via `useState`/`useReducer`. No global store until needed.
- API types generated from the backend's OpenAPI schema (`openapi-typescript`) so frontend and backend can't drift. After a backend API change, run `python -m app.openapi_schema_export ../frontend/openapi.json` in `backend/` and `npm run api:generate` in `frontend/`, and commit both files; CI fails while either is stale. The generator lives in `frontend/tools/api-type-generator/` with its own lockfile, because `openapi-typescript` needs TypeScript 5 while the app builds with TypeScript 7.

### Styling and accessibility
- Styling: hand-written CSS Modules on shared design tokens; see [visual design](spec/visual-design.md).
- Semantic HTML, labelled form controls, keyboard-usable. Every image (e.g. sheet previews) has alt text.

## 5. Testing

- Backend: **pytest**. Frontend: **Vitest + React Testing Library** (added with the first frontend feature). E2E later with Playwright, once flows exist.
- **Test behaviour, not everything.** Per feature or function, test the basic behaviour and only the few edge cases that matter most: usually a handful of tests, not one per branch or message. A small set of tests that is easy to understand beats full coverage; do not write a test only to raise the number.
- **What needs no test of its own:** a limit or default that a model's declaration already states, copying a field from one object to another, a library's behaviour, and behaviour another test already shows. Do keep tests for errors seen on real sheets, stored data formats and migrations, and the rules on logs and secrets.
- **Existing tests are a contract.** Changing or deleting an existing test needs an explicit justification in the PR description (what behaviour changed and why). Never adapt a test just to make it pass.
- Every bug fix comes with a test that fails without the fix. New features come with tests in the same PR.
- Unit tests never hit the network or real LLM APIs. LLM calls are faked via the provider interface or recorded fixtures.
- Test names describe behaviour: `test_export_rejects_unreviewed_sheet`.
- Arrange / Act / Assert structure; one behaviour per test; no logic (loops/ifs) in tests.
- Coverage is enforced in CI (merge blocked below threshold). Threshold: 80% lines on the backend and on the frontend.
- Sample sheets for tests live in `backend/tests/fixtures/` and contain no real personal data.

## 6. LLM-call conventions

- All providers sit behind one interface (`llm/calls/client.py`, `LlmClient.complete(request) -> LlmResponse`, see the [transcription module](spec/modules/transcription.md)). Services never import a vendor SDK directly.
- Each review stage is its own module with: input model, output model, prompt, and a run function named after the stage (e.g. `run_transcription_stage()`). Stages are composable and individually testable.
- Prompts live in versioned files (`llm/prompts/<stage>/v1.md`), not inline strings. Changing a prompt = new version.
- LLM output is always requested as structured JSON (tool/JSON schema mode where available) and validated with Pydantic. Invalid output is retried a bounded number of times, then surfaced as an error, never silently accepted.
- Every call has an explicit timeout, bounded retries with exponential backoff (only on transient errors), and a model name from config, not hard-coded.
- Each result records provenance: provider, model, prompt version, timestamp, token usage. This makes reviews reproducible and costs visible.
- **Budgets:** hard spending caps are set in each provider's console. In code: every call has a configured `max_tokens`, token usage is logged per call and summed per sheet, and a configurable per-sheet token limit stops a review before it runs away.
- Low temperature (0 or close) for extraction/validation stages unless a stage explicitly needs variety; models that reject the parameter (reasoning models) get none.
- API keys only via env/config; never in code, logs, or test fixtures.
- An evaluation set (sample sheets + expected output) is used to check prompt/model changes before merging. Real sheets stay outside the repository; see the [evaluation module](spec/modules/evaluation.md).

## 7. Git and PR workflow

- `main` is always releasable; all changes go through PRs. Branch protection on GitHub requires the `backend` and `frontend` CI checks and resolved review conversations before merging.
- Branch names say what the branch does: `<type>/<short-topic>` in lowercase kebab case, e.g. `fix/export-encoding`. Work packages add their number: `feat/wp08-musicxml-midi-export`. No random or session names (`claude/project-thread-x7k2p`); if a tool insists on a prefix, keep a meaningful topic after it (`claude/wp08-musicxml-midi-export`).
- **Delete the branch after merge.** Whoever merges deletes the head branch right away, unless another open PR is based on it.
- Commits: **Conventional Commits**: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `build`, `ci`, `perf`, `style`.
- **Review process:** every PR first gets an automated review by an independent review agent (a Claude Code subagent in `.claude/agents/code-reviewer.md`) that checks, in priority order: readability, naming and cognitive load (section 1c), type strictness (no `Any`/ignores), data model design, tests (and any changed existing tests), then everything else. Its findings are fixed or answered. The agent runs on Sonnet.
- **Review depth:** keeps token use low. **Core logic** is the code where a mistake silently gives wrong results or loses data: `backend/app/domain/`, `services/`, `llm/` (including prompts), `storage/` (including migrations), `imaging/` and `exporters/`. A PR is **small** if it changes at most 50 lines of core logic (added plus removed; tests and generated files do not count) and no database migration.
  - **Small PRs get a single round.** Fix the findings and do not run the agent again; say in the PR how each must-fix was fixed, which closes it: for the merge condition below, a must-fix fixed and noted this way is not open. A second round on the open findings is needed if you dispute a must-fix. If the fixes make the PR no longer small, it gets a full review.
  - **All other PRs get a full review:** repeat the review after fixes until no must-fix is open.
- **Merging:** Claude may squash-merge a PR itself when the review agent reports no open must-fix finding, every CI check is green and all review conversations are resolved. Andreas can review any PR at any time. A PR that carries a big product or design decision (what the product does, a hard-to-reverse architecture choice) waits for his OK before merging.
- PRs: small and focused (aim < 400 changed lines), description says *what* and *why*, links the issue/spec section. Feature work follows the [work packages](spec/work-packages.md): one package per PR.
- **Spec keeper:** one agent owns `docs/spec/` and keeps the design consistent. When implementation shows the spec is wrong or unclear, the developer discusses it with the keeper first. The agreed change then goes into the spec, either in the feature PR or in a small `docs:` PR by the keeper. Changes to what the product does go to Andreas first. Spec PRs follow the same merge rule as other PRs.
- Merge strategy: **squash merge** (one commit per PR on `main`; the PR title becomes the commit message, so it follows Conventional Commits).
- CI (GitHub Actions, `.github/workflows/ci.yml`) on every PR. Backend: `ruff format --check`, `ruff check`, `pyright`, `lint-imports`, `pytest` with an 80% coverage gate. Frontend: Prettier check, generated API types up to date, oxlint, dependency-cruiser, `tsc` + build, Vitest with an 80% coverage gate. Merge only when every check is green.
- Pre-commit hooks (ruff, formatter) to catch issues locally.
- No secrets committed; `.env` is git-ignored, `.env.example` documents every variable.

## 8. Definition of done

A change is done when: it meets the spec, has tests, lint + types + tests pass in CI, the affected spec diagrams in `docs/spec/`, the affected code wiki pages in `docs/wiki/` and any ADR updated if behaviour or architecture changed (spec changes agreed with the spec keeper), and the PR was reviewed.
