# Work packages

[Back to overview](README.md)

The spec split into packages. **One package = one feature = one PR.** Each
package names the spec pages it implements; its PR is reviewed against them.

## Order

Packages in the same wave can run in parallel. Each package needs only
packages from earlier waves; the table lists exactly which.

```mermaid
flowchart LR
    subgraph w1[Wave 1]
        wp1[1 Score model]
        wp4[4 Storage base]
        wp7[7 LLM client]
    end
    subgraph w2[Wave 2]
        wp2[2 Score views]
        wp5[5 Upload and jobs]
        wp6[6 Exporter]
        wp8[8 Transcription stage]
        wp9[9 Page assembly]
    end
    subgraph w3[Wave 3]
        wp10[10 Transcription service]
        wp11[11 Review types and fixes]
        wp13[13 Frontend shell]
        wp16[16 Docker]
    end
    subgraph w4[Wave 4]
        wp3[3 Evaluation]
        wp12[12 Rule checks]
    end
    subgraph w5[Wave 5]
        wp14[14 Review service and API]
    end
    subgraph w6[Wave 6]
        wp15[15 Review screen]
        wp17[17 Export download]
    end
```

## Packages

| # | Package | Implements | Needs |
|---|---|---|---|
| 1 | **Score model types**: `Score`, `Part`, `Measure`, `Voice`, `Note`, `Rest`, `Pitch`, `Duration`, signatures, `Provenance`, `ElementId` with format check | [score model module](modules/score-model.md#v1-types) | none |
| 2 | **Score views**: `effective_signatures`, `timed_events`, `ScorePosition` | [derived views](modules/score-model.md#derived-views) | 1 |
| 3 | **Evaluation**: answer-key format (MusicXML made in MuseScore, read with music21), a `compare_scores` accuracy measure, a script that runs the evaluation set outside the repo | [principles](README.md#principles), conventions §6 | 2, 6, 10 |
| 4 | **Storage base**: settings, SQLAlchemy and Alembic on SQLite, content-addressed file store, `jobs` and `pages` tables and repositories, `JobState`, `PageStatus` | [jobs and storage](modules/jobs-and-storage.md) | none |
| 5 | **Upload and jobs**: `POST/GET /api/v1/jobs`, page preparation with pypdfium2, worker loop with claiming and crash recovery (preparing only) | [jobs and storage](modules/jobs-and-storage.md#worker), [upload](stages/1-upload.md) | 4 |
| 6 | **Exporter**: `music21_export.py` with `musicxml_from_score` and `midi_from_score`, id check, round-trip tests | [export module](modules/export.md) | 1 |
| 7 | **LLM client**: `LlmClient` protocol, `LlmRequest`/`LlmResponse`, OpenAI provider, errors with usage | [LLM client interface](modules/transcription.md#llm-client-interface) | none |
| 8 | **Transcription stage**: output schema, prompt v1, retry loop with `SheetBudget`, `transcribed_page_from_ai_output` | [transcription module](modules/transcription.md) | 1, 7 |
| 9 | **Page assembly**: `assemble_score_from_pages`, `FailedPage` handling | [conversion and assembly](modules/transcription.md#conversion-and-assembly) | 1 |
| 10 | **Transcription service**: stored results and cache key, tokens per job, page progress, worker runs transcription and assembly, score versions | [transcription stage](stages/3-transcription.md), [jobs and storage](modules/jobs-and-storage.md) | 5, 8, 9 |
| 11 | **Review types and fixes**: `ReviewIssue`, `IssueId`, `ScoreEdit` union, `apply_suggested_fix`, `ReviewDecision` | [issues and fixes](modules/rule-checks.md#issues-and-fixes) | 2 |
| 12 | **Rule checks**: `RuleCheckLayer`, the six v1 checks, ordering | [v1 checks](modules/rule-checks.md#v1-checks) | 11 |
| 13 | **Frontend shell**: generated API types, TanStack Query, upload page, job list with page progress | [upload](stages/1-upload.md), conventions §4 | 5 |
| 14 | **Review service and API**: decisions with optimistic lock, page retry with replay, finish, issue responses | [review module](modules/review.md) | 10, 12, 6 |
| 15 | **Review screen**: page image and Verovio side by side, highlights, Accept/Keep/Retry, keyboard | [the screen](modules/review.md#the-screen) | 13, 14 |
| 16 | **Docker**: images and compose for API, worker, frontend; data volume; `.env.example` | [deployment](deployment.md) | 5 |
| 17 | **Export download**: export route and download buttons | [export API](modules/export.md#api) | 6, 14, 13 |

Package 3 starts once transcription works end to end; until then sheets and
answer keys can be collected.

## How a package is done

1. Read the spec pages it implements. If something is unclear or wrong, ask
   the spec keeper before coding around it.
2. One branch, one PR, Conventional Commit title naming the package
   (`feat: add score model types (WP1)`).
3. Before asking Andreas: the code-reviewer agent reviews the PR against the
   conventions **and** the spec pages listed above, and every finding is fixed
   or answered.
4. CI green. Andreas reviews and merges.

## Spec changes

- The spec keeper owns `docs/spec/`. Feature PRs don't change it.
- When implementation shows the spec is wrong, the developer raises it with the
  spec keeper. They agree on the change first; the keeper then updates the
  spec in a small `docs:` PR, and the feature PR follows it.
- Changes that alter what the product does go to Andreas before the spec
  changes.
