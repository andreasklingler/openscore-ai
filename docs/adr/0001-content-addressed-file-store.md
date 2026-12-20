# ADR 0001: Content-addressed file store

- Status: accepted
- Date: 2026-12-20
- Spec: [jobs and storage, decisions](../spec/modules/jobs-and-storage.md#decisions-each-gets-a-short-adr)

## Context

Uploaded PDFs and the page images rendered from them must be kept: the review
screen shows each page image beside the rendered score, and page retries read
the image again. v1 runs on one server for private use. AI calls cost money, so
reading the same page image twice should be avoided.

## Decision

Files are stored in the data directory (`OPENSCORE_DATA_DIRECTORY`, a Docker
volume in production), named by the SHA-256 of their bytes:

- `pdfs/<sha256>.pdf` for uploaded PDFs
- `pages/<sha256>.png` for rendered page images

`FileStore` in `backend/app/storage/file_store.py` saves bytes and returns their
`ContentHash`, and loads bytes by hash. The database stores only the hashes.

- **Stored once.** Saving bytes whose hash is already stored writes nothing.
  Stored files are never changed.
- **Atomic writes.** A file is written to a temporary file in the same folder
  and then renamed into place, so a crash never leaves a truncated file under a
  valid hash name.
- **Checked hashes.** `ContentHash` accepts only 64 lowercase hex characters, so
  a value from the database cannot point a path outside the store.
- **Missing files** raise `StoredFileMissingError`, reported as an internal
  error: the database only refers to files it has stored, so a missing file
  means a broken volume, not a user error.

## Consequences

- The same PDF uploaded twice is stored once. A page image's hash doubles as the
  cache key for stored AI results, so a repeat upload costs no AI calls.
- The PDF renderer must stay pinned: new image bytes mean new hashes, and every
  stored AI result would miss.
- A file can be shared by several jobs. Deleting files needs reference counting
  or a sweep over the database; deletion is out of scope for v1.
- A crash during a write can leave a `*.partial` temporary file. It is never
  read and can be deleted at any time.
- Moving to object storage later changes only `FileStore`.
