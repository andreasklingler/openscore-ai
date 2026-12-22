# 3. Transcription

[Back to overview](../README.md) · Previous: [Page preparation](2-page-preparation.md) · Next: [Rule checks](4-rule-checks.md) · Details: [transcription module](../modules/transcription.md)

The AI reads each page, staff by staff. Each result becomes a `MultiStaffPage`,
and all pages are joined into one `Score` with one part per staff of a system.

```mermaid
flowchart TD
    images[/PageImage and<br/>PageLayout per page/]
    per_page[Transcribe one page]
    convert[Convert to MultiStaffPage]
    assign[Assign staves to parts]
    assemble[Assemble pages<br/>into one Score]
    score[/Score/]

    images --> per_page --> convert --> assign --> assemble --> score
```

Up to 3 pages are read at once (configurable), see
[reading pages in parallel](../modules/transcription.md#reading-pages-in-parallel).

## Transcribe one page

```mermaid
flowchart TD
    cached{Stored result for<br/>this exact request?}
    budget{Sheet token<br/>budget left?}
    call_ai[Call AI provider]
    transient{Timeout or<br/>server error?}
    valid{Output valid?}
    retry{Retries left?}
    store[Store result<br/>with provenance]
    result[/AI output for the page/]
    fail([Page failed])

    cached -- yes --> result
    cached -- no --> budget
    budget -- no --> fail
    budget -- yes --> call_ai --> transient
    transient -- yes --> retry
    transient -- no --> valid
    valid -- no --> retry
    valid -- yes --> store --> result
    retry -- "yes, after backoff" --> budget
    retry -- no --> fail
```

- **No paid call twice for the same thing.** Every result is stored in the
  database. The key is the page image's hash, provider, model, model
  parameters, prompt version, output schema version and the layout stated in
  the prompt. Uploading the same
  sheet again reuses the stored result. Changing any part of the key means a
  new call, on purpose.
- **Provenance** stored with each result: provider, model, prompt version,
  timestamp, token usage.
- **Limits:** every call has a timeout and a `max_tokens`. Token usage is
  summed per sheet, and a per-sheet budget stops runaway costs. Retries are
  bounded, with exponential backoff, and only for timeouts, server errors and
  invalid output.
- The AI returns structured output (JSON matching our schema), validated with
  Pydantic. It always gives a best guess, with a confidence and, where unsure,
  alternative readings.
- The AI is asked for **compact JSON of our own model, not MusicXML**. Models
  often break MusicXML, and it is far longer, which multiplies output cost.
- All calls go through the provider interface in `backend/app/llm/`, so we can
  compare OpenAI with other providers on the evaluation set. The model name
  comes from config.

## Assemble pages

- Each staff is mapped to its part or parts by labels, clefs, braces and the
  previous system, or by your confirmed choice
  ([part assignment](../modules/layout.md#part-assignment)).
- Measure numbers continue across pages.
- Ties carry over page breaks.
- Signatures are kept exactly as printed on each page. Assembly doesn't decide
  between conflicting pages; [rule checks](4-rule-checks.md) report them.

## Open

- Model choice. Research suggests OpenAI GPT-6.2 Sol as the main reader
  (about $1.50 per 10 pages) and GPT-6.3 Astra as a fallback for hard pages.
  The evaluation set decides.

- Whether one page per call is fine, or we need one staff system per call for
  accuracy.
