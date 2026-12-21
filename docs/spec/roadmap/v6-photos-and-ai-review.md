# v6: photos and AI review

[Back to roadmap](README.md) · Previous: [v5 part sheets](v5-part-sheets.md)

## Goal

Two independent topics that complete the target: reading **phone photos**
like the example page, and **AI review layers** that check the music itself
after the deterministic checks.

## Photos and ink colours

The example page is a photo: the page is curved, a neighbouring page and the
table are in view, and the light is uneven. Red ink was added over the blue.

```mermaid
flowchart LR
    photo[/Photo or PDF page/]
    find[Find the page<br/>crop the rest away]
    flatten[Flatten<br/>straighten staff lines]
    light[Even out light]
    quality[Quality checkpoint]
    image[/PageImage/]

    photo --> find --> flatten --> light --> quality --> image
```

- **First test the cheap way** ([A10](assumptions.md)): a phone scanner app
  (it finds, flattens and evens the page, then saves a PDF). If its pages read
  as well as a flatbed scan, v6 only documents that, and the steps above are
  not built.
- **Flatten.** Staff lines are straight on the paper, so their curves in the
  photo show how to flatten it. Image analysis, no AI.
- **Quality checkpoint.** Resolution, blur and remaining tilt within limits;
  otherwise the user is asked for a better photo before any paid call.
- **Keep colour.** v1 makes pages grey. v6 keeps colour where the page has
  more than one ink, so the AI and the user can see it.
- **Ink colour per element.** Optional `Provenance.ink`, filled by image
  analysis ([A11](assumptions.md)) or by the AI. The user decides per job
  what added ink means: part of the music, a separate layer (exported as
  MusicXML elements marked editorial with `<level>`), or ignored.

## AI review layers

Rule checks find what breaks a rule. AI layers find what is legal but
unlikely, the way a musician spots a wrong note by ear. They implement the
`ReviewLayer` protocol and live in `llm/review/`, as planned in the
[score model](../modules/score-model.md#review-layers).

| Layer | Reads | Finds |
|---|---|---|
| Harmony | vertical slices (all notes sounding at a beat) | a note that doesn't fit the chord at that beat, e.g. a C natural where all other parts imply C sharp |
| Voice leading | each part's line with its neighbours | unlikely leaps, a part suddenly an octave off |
| Copy consistency | repeated passages (the same music twice) | a passage that differs slightly from its repeat |

- They run only after the free checks. The `ReviewLayer` protocol stays as
  it is; the review service drops AI findings on elements that a rule check
  already flagged, so the user sees each place once.
- They send music as text (our model as compact JSON), not images, so they
  are cheap.
- The AI returns a structured finding: a reason category (StrEnum, e.g.
  `outside_chord`, `unlikely_leap`, `differs_from_repeat`), the element ids
  involved and a suggested replacement. Our code writes the issue message
  from that, so `ReviewIssue.message` still never holds AI text verbatim. An
  AI layer never changes the score itself.
- Versioned prompts, Pydantic output, budget and stored results, like
  transcription.

## Evaluation and exit criteria

- Photos: the evaluation set gets each of a few sheets as scan and as photo.
  Exit: `event_error_rate` on the photo no more than 3 percentage points
  above the scan.
- AI review: share of its findings that are real errors (precision) and share
  of remaining errors it finds (recall), on sheets with known errors left
  after rule checks. Exit (proposal): precision above 50%, so it doesn't flood
  the review.
- Assumptions tested: A10, A11, A12.

## Open

- What red ink means for Andreas's sheets (see
  [roadmap open questions](README.md#open-questions-for-andreas)).
- Whether photos move up to right after v2.
