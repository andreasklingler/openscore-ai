# CLAUDE.md

Rules for anyone (human or AI agent) writing code in this repository.
Full text: [docs/conventions.md](docs/conventions.md). When in doubt, the full text wins.

## Priorities

1. Readability
2. Strict typing and safety
3. Test quality
4. Delivery speed (lowest: we accept slower delivery for cleaner code)

## Must-follow rules

- **Readable over short.** Descriptive class and function names. Split work into named, explicit steps instead of compact one-liners.
- **Low cognitive load, business logic first.** A business rule must be obvious from reading the code. Take specific care that a reader understands each function in one pass: little to keep in mind, flat flow, plain loops, named and positive conditions, one level of detail per function, no hidden effects, no needless jumps. Check your own diff against [docs/conventions.md](docs/conventions.md), section 1c, before committing.
- **No code for cases that cannot happen.** Check outside input once, at the boundary; after that trust types and models. Keep types as narrow as the callers allow: no `| None` and no optional field unless a value can really be missing. Full rule: [docs/conventions.md](docs/conventions.md), section 1b.
- **Few arguments.** At most 3 parameters per function (excluding `self`/`cls`); group more into a dataclass.
- **Keyword arguments at call sites.** Call functions with named arguments (`f(variable=variable)`), except simple single-argument ones. Variables at the call site should have the same name as the parameter, unless another name is clearly more readable.
- **Structure.** A folder holds modules or subfolders, not both, at most 10 modules (review agent checks this) of at most 400 lines (functions at most 40), and imports only downwards in the import-linter layers in `backend/pyproject.toml`. The frontend has the same kind of rules in `frontend/.dependency-cruiser.cjs`. Full rules: [docs/conventions.md](docs/conventions.md), section 2.
- **Data models first.** Each abstraction level of a music sheet has its own typed models. Pydantic at boundaries (API input, LLM output, files, config); `@dataclass(frozen=True, slots=True, kw_only=True)` internally. Conversions between levels are named, tested functions.
- **Strict typing.** Python: pyright strict. TypeScript: strict. No `Any`, `cast`, `any`, `!` or `as` assertions on outside data. Suppression comments (`# noqa`, `# type: ignore`, `# pyright: ignore`) only when unavoidable, naming the specific rule, with a comment explaining why.
- **Few, clear tests.** Cover basic behaviour and the edge cases that can happen; do not aim for full coverage (the 80% gate stays). Full rule: [docs/conventions.md](docs/conventions.md), section 5.
- **Every check passes.** ruff (lint + format), pyright, import-linter, pytest with coverage, oxlint, dependency-cruiser, Prettier and `tsc` must be green. CI blocks the merge otherwise.
- **Existing tests are a contract.** Never change or delete an existing test just to make it pass. Any change to an existing test needs a justification in the PR description.
- **LLM calls** go through the provider-agnostic interface in `backend/app/llm/`, use versioned prompt files, validate structured output with Pydantic, have timeouts, bounded retries and token limits, and record provider, model, prompt version and token usage.
- **No secrets or sheet contents in code, logs or fixtures.**
- English only for code, comments, docs and commits.

## Workflow

- Branches: meaningful names, `<type>/<short-topic>`, for work packages `feat/wp08-musicxml-midi-export`. No random session names; a tool-required prefix is fine if a meaningful topic follows (`claude/wp08-musicxml-midi-export`). Delete the branch right after merging, unless another open PR is based on it. Commits and PR titles: Conventional Commits (`feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `build`, `ci`, `perf`, `style`).
- Small, focused PRs. Squash merge.
- [docs/wiki](docs/wiki/README.md) explains how the code works today. A PR that changes a flow described there, or adds or removes a backend module, updates it in the same PR.
- Run the independent review agent (`.claude/agents/code-reviewer.md`, on Sonnet) on every PR and fix or answer its findings. Small PRs (at most 50 changed lines of core logic, no migration) get one review round (exceptions in section 7); all others are re-reviewed until no must-fix is open. Definitions: [docs/conventions.md](docs/conventions.md), section 7. Claude may squash-merge a PR once the review agent reports no open must-fix finding, every CI check is green and all review conversations are resolved. Andreas can still review any PR. A PR that carries a big product or design decision waits for his OK before merging.

## Commands

```bash
# backend (from backend/)
ruff format --check . && ruff check . && pyright && lint-imports && pytest --cov-fail-under=80
# a partial run (pytest tests/unit/...) skips the coverage gate

# frontend (from frontend/)
npm run format:check && npm run lint && npm run lint:architecture && npm run build && npm run test:coverage
```
