# 2. Page preparation

[Back to overview](../README.md) · Previous: [Upload](1-upload.md) · Next: [Transcription](3-transcription.md)

Each PDF page becomes one clean image that the AI can read well, and its layout
(systems, staves, bar lines) is found on that image.

```mermaid
flowchart LR
    pdf[/Stored PDF/]
    split[Split into pages]
    render[Render each page<br/>at fixed resolution]
    clean[Grayscale and<br/>crop margins]
    images[/PageImage per page/]
    find[Find the layout]
    layouts[/PageLayout per page/]

    pdf --> split --> render --> clean --> images --> find --> layouts
```

- Output: one `PageImage` per page (page number, image, size).
- The same images are shown in [human review](5-human-review.md), so
  positions from the AI match what the user sees.
- The [layout](../modules/layout.md) is found without AI and stored with the
  page. The prompt states it, and a page retry uses the stored one.
- If finding the layout fails on a page, the page has no layout and is read
  without a layout hint; the job goes on.
- Jobs prepared before the switch to parts (WP37) have no stored layout, so a
  retry reads their page without a hint, as after a failed analysis. Pages
  they read before have no stored result for the new prompt either, so a
  retry in such a job fails with `internal_error` (see
  [retrying a page](../modules/review.md#retrying-a-page)). Uploading the
  sheet again reads it into parts.

## Open

- Input is real scans, not phone photos, so v1 only crops margins. Whether
  straightening helps, we measure on the evaluation set. Details in the
  [jobs and storage module](../modules/jobs-and-storage.md#page-preparation).
