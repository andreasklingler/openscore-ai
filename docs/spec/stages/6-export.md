# 6. Export

[Back to overview](../README.md) · Previous: [Human review](5-human-review.md) · Details: [export module](../modules/export.md)

The `Score` is converted to files the user can download, during the review or after
it.

```mermaid
flowchart LR
    score[/Score/]
    to_xml[Convert to MusicXML]
    to_midi[Convert to MIDI]
    engrave[Engrave as PDF]
    xml[/.musicxml file/]
    midi[/.mid file/]
    pdf[/.pdf file/]

    score --> to_xml --> xml
    score --> to_midi --> midi
    to_xml --> engrave --> pdf
```

- Each converter is one named, tested function from our model to the format.
- Round-trip tests: export to MusicXML, read it back, compare with the score.
- The MusicXML exporter writes our element ids as MusicXML `id` attributes, so
  [review](../modules/review.md#element-ids-in-the-drawing) can highlight
  notes. A test checks that the ids survive.
- The PDF is engraved from the same MusicXML the user can download, on A4
  pages, for printing and reading.
- A job is exported from its last score version.

## Library

- **music21** writes MusicXML and MIDI (decided by Andreas, 2026-12-20).
- music21 doesn't pass pyright strict, so it lives in **one adapter** (the
  export module and its module for marks) with documented suppressions. Our score model never imports it; only the
  converters do.
- **Verovio** (LGPL, unmodified) engraves the PDF's pages and **Typst**
  (Apache) puts them into one PDF ([details](../modules/export.md#pdf)).
