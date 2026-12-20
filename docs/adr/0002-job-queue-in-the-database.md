# 0002. Job queue: the jobs and pages tables, one worker process

- Status: accepted
- Date: 2026-12-20
- Spec: [jobs and storage](../spec/modules/jobs-and-storage.md#worker)

## Context

Reading a sheet takes seconds to minutes per page, so it runs in a worker, not in the request.
v1 has one private user and a few jobs at a time.

## Decision

- There is no separate queue service. The `jobs` and `pages` tables are the queue: a job in
  state `uploaded` or a page in `retry_queued` is waiting work.
- One worker process polls the tables and claims work with one conditional `UPDATE` (from
  `uploaded` to `preparing`, or from `retry_queued` to `reading`), so nothing runs twice.
- Job and page states are the queue's whole memory, so the worker recovers from a crash by
  resetting unfinished states on start.

Claiming and crash recovery are built with the worker (work package 10); this ADR only fixes
where the queue lives.

## Consequences

- No Redis or broker container; the queue is backed up with the database.
- Polling adds up to one poll interval of delay, which is small next to the AI calls.
- More workers or many users would need row locking that SQLite lacks, or a real queue. That is
  a later decision.
