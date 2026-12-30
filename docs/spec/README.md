# OpenScore AI: high-level spec

This is the top layer of the spec. Each box below has its own page one level
deeper. When a lower level shows a problem, we fix the higher level first.

> **Status:** draft for discussion. Nothing here is implemented yet.

## What the product does

Users upload a PDF of a hand-written or copied music sheet. An AI model
transcribes it into our own score model. Rule checks flag doubtful places, a
human reviews them, and the result is exported as MusicXML, MIDI and PDF.

```mermaid
flowchart LR
    user([User in the browser])
    app[OpenScore AI]
    ai[(AI provider<br/>OpenAI first)]
    files[/MusicXML, MIDI and PDF files/]

    user -- "uploads PDF,<br/>reviews issues" --> app
    app -- "page images,<br/>prompt" --> ai
    ai -- "structured<br/>transcription" --> app
    app -- "download" --> files
```

The app is being turned into a [workspace per piece](workspace.md), which replaces the
one-way review step by step.

## The pipeline

```mermaid
flowchart TD
    upload[1. Upload]
    prepare[2. Page preparation]
    transcribe[3. Transcription]
    check[4. Rule checks]
    review[5. Human review]
    export[6. Export]

    upload --> prepare --> transcribe --> check --> review --> export

    click upload "https://github.com/andreasklingler/openscore-ai/blob/main/docs/spec/stages/1-upload.md"
    click prepare "https://github.com/andreasklingler/openscore-ai/blob/main/docs/spec/stages/2-page-preparation.md"
    click transcribe "https://github.com/andreasklingler/openscore-ai/blob/main/docs/spec/stages/3-transcription.md"
    click check "https://github.com/andreasklingler/openscore-ai/blob/main/docs/spec/stages/4-rule-checks.md"
    click review "https://github.com/andreasklingler/openscore-ai/blob/main/docs/spec/stages/5-human-review.md"
    click export "https://github.com/andreasklingler/openscore-ai/blob/main/docs/spec/stages/6-export.md"
```

Drill down with these links. The boxes are clickable only in viewers that
support Mermaid links, and possibly not in GitHub's own viewer, so the list
below is the reliable way down:

1. [Upload](stages/1-upload.md): PDF in, job created
2. [Page preparation](stages/2-page-preparation.md): PDF pages become clean images
3. [Transcription](stages/3-transcription.md): AI reads each page into the score model
4. [Rule checks](stages/4-rule-checks.md): deterministic checks find doubtful places (run again after every review decision, not stored)
5. [Human review](stages/5-human-review.md): the user accepts or rejects suggested fixes
6. [Export](stages/6-export.md): score model becomes MusicXML, MIDI and PDF

Cross-cutting pages:

- [Score model](score-model.md): the typed data at the centre of everything
- [Deployment](deployment.md): containers, storage and jobs
- [Listening, voice sheets and library](sharing-and-library.md): eight features that build on the stored score
- [Visual design](visual-design.md): the look of the frontend, tokens and shared components
- [Evaluation](modules/evaluation.md): measuring reading accuracy on known sheets
- [Page layout](modules/layout.md): systems and staves found on a page image (v2)
- [Sheet survey](modules/survey.md): a first look at who sings or plays each staff (v2 add-on)
- [Work packages](work-packages.md): the implementation plan, in order
- [Roadmap](roadmap/README.md): versions after v1, up to full choir and orchestra scores, with the assumptions to test

## Scope

| | v1 | Later |
|---|---|---|
| Music | one melody line | full vocal score (Partitur) with several voices, see [roadmap](roadmap/README.md) |
| Input | multi-page PDF | part sheets as a second source, phone photos, see [roadmap](roadmap/README.md) |
| Review | rule checks, then human review | AI review layers, cross-voice consistency checks |
| Output | MusicXML, MIDI, PDF | more formats as needed |
| Users | private use, one AI API key in `.env`, backend in Docker | accounts and per-user limits if others use it |

## Principles

- **Own score model in the middle.** Every stage reads and writes typed
  models. Formats like MusicXML only exist at the edges.
- **Free checks before paid checks.** Deterministic rule checks run before any
  AI review layer.
- **Page by page.** The AI reads each page in a call of its own, so one misread
  beat can't shift the whole piece.
- **Every element knows where it came from.** Page, position on the image and
  confidence, so the review can point at the exact spot.
- **Never pay twice.** Every AI result is stored, so the same page with the
  same model and prompt is never sent again.
- **No training.** We only call existing AI models. An evaluation set of
  sheets with known correct transcriptions measures accuracy when prompts or
  models change. Real sheets stay outside the repository; only sheets with no
  personal or copyrighted content may become test fixtures.

## Open questions

- Evaluation set: which of your sheets go in (format and measures are in the
  [evaluation module](modules/evaluation.md)).
- Retention: how long we keep uploads and results (no limit for now).
