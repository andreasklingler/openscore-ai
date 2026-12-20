# 3. Transcription

[Back to overview](../README.md) · Previous: [Page preparation](2-page-preparation.md) · Next: [Rule checks](4-rule-checks.md)

The AI reads each page into a `PageTranscription`. Then all pages are joined
into one `Score`.

```mermaid
flowchart LR
    images[/PageImage per page/]
    per_page[Transcribe one page]
    assemble[Assemble pages<br/>into one Score]
    score[/Score/]

    images --> per_page --> assemble --> score
```

## Transcribe one page

```mermaid
flowchart TD
    cached{Already transcribed?<br/>same image, model, prompt}
    reuse[Reuse stored result]
    prompt[Build prompt<br/>versioned prompt file]
    call_ai[Call AI provider<br/>timeout, token limit]
    record[Record provider, model,<br/>prompt version, tokens]
    valid{Output valid?<br/>Pydantic schema}
    retry{Retries left?}
    store[Store result]
    fail([Mark page failed])

    cached -- yes --> reuse
    cached -- no --> prompt --> call_ai --> record --> valid
    valid -- yes --> store
    valid -- no --> retry
    retry -- yes --> call_ai
    retry -- no --> fail
```

- **No paid call twice for the same thing.** Every result is stored in the
  database, keyed by the page image's hash, provider, model and prompt version.
  Uploading the same sheet again reuses the stored result. A new prompt version
  or model means a new call, on purpose.
- The AI returns structured output (JSON matching our schema), not free text.
- The AI gives a confidence per element and marks places it can't read.
- All calls go through the provider interface in `backend/app/llm/`, so we can
  compare OpenAI with other providers on the evaluation set.

## Assemble pages

- Measure numbers continue across pages.
- Ties and signatures carry over page breaks.
- Mismatches between pages (for example a different key) become issues for
  [rule checks](4-rule-checks.md), not silent fixes.

## Open

- Whether one page per call is fine, or we need one staff system per call for
  accuracy.
