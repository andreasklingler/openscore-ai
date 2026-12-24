# 0001. Database: SQLite with SQLAlchemy 2 and Alembic

- Status: accepted
- Date: 2026-12-20
- Spec: [jobs and storage](../spec/modules/jobs-and-storage.md#decisions-each-gets-a-short-adr)

## Context

v1 is for one private user on one server. The backend stores jobs, pages, stored AI results,
score versions and review decisions. Pyright runs in strict mode, so database access has to be
typed. Others may use the app later, which would need a server database.

## Decision

- **SQLite**, one file in the Docker data volume (`OPENSCORE_DATABASE_URL`).
- **SQLAlchemy 2** with typed table models (`Mapped[...]`) in `app/storage/engine/tables.py`. Rows
  stay inside `app/storage`; repositories return domain dataclasses.
- **Alembic** migrations in `app/storage/migrations/`. `upgrade_database_to_latest` applies them;
  `alembic upgrade head` from `backend/` does the same by hand. Migrations spell out their
  column types and enum values, so later model changes cannot change an old migration. A test
  checks that the migrations create exactly the schema of the table models.
- Enums are stored as their string values in text columns with a CHECK constraint of the
  allowed values, not as native database enums. Timestamps are stored as UTC and read back as
  aware `datetime`s.
- Repositories flush but never commit. The caller commits once, so steps that belong together
  share one transaction.
- Every SQLite connection switches on foreign key checks, write-ahead logging (the API reads
  while the worker writes) and a short busy timeout.

## Consequences

- No extra container and no database server to run or back up: copying the volume is a backup.
- Moving to PostgreSQL is a change of `OPENSCORE_DATABASE_URL` plus a test run, not a rewrite.
- SQLite allows one writer at a time. With one API process and one worker this is enough;
  many users would need PostgreSQL.
- A new enum value needs a migration, because the column's allowed values are part of the schema.
