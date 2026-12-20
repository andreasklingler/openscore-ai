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
- **Few arguments.** At most 3 parameters per function; group more into a dataclass.
- **Keyword arguments at call sites.** Call functions with named arguments (`f(variable=variable)`), except simple single-argument ones. Variables at the call site should have the same name as the parameter, unless another name is clearly more readable.
- **Data models first.** Each abstraction level of a music sheet has its own typed models. Pydantic at boundaries (API input, LLM output, files, config); `@dataclass(frozen=True, slots=True)` internally. Conversions between levels are named, tested functions.
- **Strict typing.** Python: pyright strict. TypeScript: strict. No `Any`, `cast`, `# type: ignore`, `any` or `!` unless unavoidable, and then with a comment explaining why.
- **Every check passes.** ruff (lint + format), pyright, pytest with coverage, oxlint, Prettier and `tsc` must be green. CI blocks the merge otherwise.
- **Existing tests are a contract.** Never change or delete an existing test just to make it pass. Any change to an existing test needs a justification in the PR description.
- **LLM calls** go through the provider-agnostic interface in `backend/app/llm/`, use versioned prompt files, validate structured output with Pydantic, have timeouts, bounded retries and token limits, and record provider, model, prompt version and token usage.
- **No secrets or sheet contents in code, logs or fixtures.**
- English only for code, comments, docs and commits.

## Workflow

- Branches: `<type>/<short-topic>`. Commits and PR titles: Conventional Commits (`feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`).
- Small, focused PRs. Squash merge.
- Before asking Andreas for review, run the independent review agent (`.claude/agents/code-reviewer.md`) and fix or answer its findings. Andreas does the final review and merges.

## Commands

```bash
# backend (from backend/)
ruff format --check . && ruff check . && pyright && pytest

# frontend (from frontend/)
npm run format:check && npm run lint && npm run build
```
