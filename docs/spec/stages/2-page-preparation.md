# 2. Page preparation

[Back to overview](../README.md) · Previous: [Upload](1-upload.md) · Next: [Transcription](3-transcription.md)

Each PDF page becomes one clean image that the AI can read well.

```mermaid
flowchart LR
    pdf[/Stored PDF/]
    split[Split into pages]
    render[Render each page<br/>at fixed resolution]
    clean[Grayscale and<br/>crop margins]
    images[/PageImage per page/]

    pdf --> split --> render --> clean --> images
```

- Output: one `PageImage` per page (page number, image, size).
- The same images are shown in [human review](5-human-review.md), so
  positions from the AI match what the user sees.

## Open

- Input is real scans, not phone photos, so v1 only crops margins. Whether
  straightening helps, we measure on the evaluation set. Details in the
  [jobs and storage module](../modules/jobs-and-storage.md#page-preparation).
