# ADR 0005: PDF engraving with Verovio and Typst

- Status: proposed (accepted when merged)
- Date: 2026-12-22
- Spec: [export module, PDF](../spec/modules/export.md#pdf)

## Context

A reviewed job should be downloadable as a printable PDF. The backend already
writes MusicXML, and the review screen already draws it with Verovio. The
repository has no license yet, so no library may force one on it.

## Decision

`pdf_from_musicxml` in `backend/app/exporters/pdf/pdf_export.py`:

- **Engraver: Verovio** (LGPL-3.0, used unmodified), the same as in the browser.
  Rejected: LilyPond and MuseScore (GPL, large system installs).
- **PDF writer: Typst** (Apache-2.0). It places Verovio's SVG pages into a
  vector PDF and embeds its own serif font. Rejected: CairoSVG (needs the cairo
  system library and fonts, missing on Windows), svglib (misplaced Verovio's
  texts and lines in a test), PyMuPDF (AGPL).
- **Not pinned:** unlike the page renderer (ADR 0004), nothing is cached by the
  PDF's bytes. The PDF export tests run every call of the hand-written Verovio
  stub against the installed version.

## Consequences

- No system dependencies: the same `pip install` works on Windows, Linux and in
  Docker. The two packages add about 100 MB to the backend image.
- Verovio never wraps the texts above the music, so the exporter wraps them.
