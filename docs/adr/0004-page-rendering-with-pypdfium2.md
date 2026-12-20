# ADR 0004: Page rendering with pypdfium2

- Status: proposed (accepted when merged)
- Date: 2026-12-20
- Spec: [jobs and storage, decisions](../spec/modules/jobs-and-storage.md#decisions-each-gets-a-short-adr), [page preparation](../spec/modules/jobs-and-storage.md#page-preparation)

## Context

Each page of an uploaded PDF becomes one image that the AI reads and that review
shows beside the rendered score. The image must be readable for the AI, small in
tokens, and the same bytes every time the same PDF is prepared: the image hash
is the cache key of stored AI results (ADR 0003), so changed bytes mean new,
paid AI calls. The repository has no license yet, so the renderer's license must
not force one on it.

## Decision

`page_images_from_pdf` in `backend/app/services/page_preparation.py`:

- **Renderer: pypdfium2** (PDFium, Apache-2.0/BSD-3), wheels for Linux and
  Windows, no system packages. Rejected: PyMuPDF (AGPL), pdf2image (needs the
  Poppler binaries installed).
- **200 DPI, grayscale** (`OPENSCORE_PAGE_RENDER_DPI`). Grayscale is enough for
  handwritten notes and keeps PNGs small.
- **Margins cropped** to the smallest rectangle holding ink (gray value below
  200), so light scanner noise does not stop the crop. A blank page stays whole.
  No straightening in v1 (input is real scans).
- **PNG via Pillow**, which writes no timestamp, so equal pages give equal bytes.
- **Pinned versions:** `pypdfium2` and `pillow` are pinned exactly in
  `pyproject.toml`. Both decide the image bytes; upgrading either is a
  deliberate change that invalidates the stored AI results.
- **Types:** pypdfium2 ships incomplete type hints, so `backend/typings/pypdfium2`
  holds a small stub with only the calls we use. The page preparation tests run
  every stubbed call against the real library.
- **One thread at a time:** PDFium is not thread-safe, so every use goes through
  one lock (the API checks uploads on several threads).
- **Upload check:** the API opens the PDF to count its pages, so a file that is
  not a PDF, or has too many pages, is rejected at once with `invalid_upload`.
  If the worker still cannot render it, the job fails with `pdf_unreadable`.

## Consequences

- No system dependencies: the same `pip install` works on Windows, Linux and in
  Docker.
- Changing the DPI or the crop threshold changes every image hash; already read
  pages are then read again.
- All pages are rendered into memory before they are stored. At 50 pages of
  200 DPI grayscale that is a few hundred MB at most; we render page by page
  into the store if that becomes a problem.
