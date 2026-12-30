# 3. Reading pages with the AI

[Back to the overview](README.md) · Spec: [transcription stage](../spec/stages/3-transcription.md), [transcription module](../spec/modules/transcription.md)

```mermaid
flowchart TD
    page[Page image + layout] --> cache{Stored answer?}
    cache -- yes --> out[Validated page output]
    cache -- no --> ask[AI call with retries]
    ask --> store[Store the answer]
    store --> out
```

By default a page is read for its notes only (prompt v4, schema 4). With
`OPENSCORE_TRANSCRIPTION_SHORT_ANSWERS=true` the notes come back in a short form (prompt v6,
schema 8), which [`voiced_output_from_short_answer`](../../backend/app/llm/transcription/conversion/short_answer_conversion.py)
turns into the same page output, for about a third of the cost and time. With
`OPENSCORE_TRANSCRIPTION_READ_BY_SYSTEM=true` a page with several systems gets one notes call per
system, all at once, each with the whole page
([`systems_to_read`](../../backend/app/domain/sheet/system_selection.py)); the marks and lyrics
calls are made once per page as before. With
`OPENSCORE_TRANSCRIPTION_SHORT_MARKS_AND_LYRICS=true` the marks and lyrics calls below answer
in short strings too. With
`OPENSCORE_TRANSCRIPTION_READ_MARKS=true` a second call per page follows
([page_marks.py](../../backend/app/services/reading/pages/page_marks.py)): it gets the page image and the list
of notes just read, and returns only dynamics, slurs, hairpins and other marks, tuplets, repeat signs, double and final bar lines and jump signs
([marks_stage.py](../../backend/app/llm/transcription/marks/marks_stage.py)). The notes are read
exactly as without it. If the marks call fails, the page keeps its notes without marks.

With `OPENSCORE_TRANSCRIPTION_READ_LYRICS=true` one more call per page, made at the same time
as the marks call, reads the sung words
([page_lyrics.py](../../backend/app/services/reading/pages/page_lyrics.py),
[lyrics_stage.py](../../backend/app/llm/transcription/lyrics/lyrics_stage.py)). It gets the page image,
the language of the words (confirmed, or else from the survey) and the list of notes, and says
which syllable is sung on which note.
[`page_with_lyrics`](../../backend/app/llm/transcription/lyrics/lyrics_conversion.py) puts them on the
converted page. If the call fails, the page keeps its notes without words.

## Entry point

The worker builds a [`SheetTranscriptionRequest`](../../backend/app/services/reading/transcription/transcription_types.py)
and calls [`SheetTranscriptionService.transcribe_whole_sheet`](../../backend/app/services/reading/transcription/sheet_transcription.py),
as the evaluation runner does. It reads every page, and reads them again if the confirmed choice
turns out not to fit. A page retry reads its one page with
[`transcribe_sheet_pages`](../../backend/app/services/reading/transcription/sheet_transcription.py). The service only
reads; [step 4](4-assembly.md) turns the read pages into the score.

- Up to 3 pages are read at once ([`PageReadingTurns`](../../backend/app/services/reading/pages/parallel_page_reading.py)).
  Two identical page images are never read at the same time, so the second one uses the stored answer.
- [`JobPageProgress`](../../backend/app/services/reading/arrangement/job_transcription_progress.py) stores each
  page's status, which the start page shows.
- A page that cannot be read becomes a [`FailedPage`](../../backend/app/domain/sheet/pages.py) with a
  reason ([`page_failure_reason_for_error`](../../backend/app/services/reading/transcription/transcription_types.py)).
  The other pages go on.

## The stored answer

[`multi_staff_cache_key`](../../backend/app/llm/transcription/notes/stored_results.py) builds the key
from: image hash, provider, model, temperature, reasoning effort, prompt version, schema version
and a hash of the text added to the prompt (layout hint and confirmed choice). Change any of them and the page is paid for again.
The AI's own output is stored, not the converted page, so a fix in the conversion costs nothing.

## The call

```mermaid
flowchart TD
    budget{Tokens left?} --> send[Send once]
    send --> record[Record tokens]
    record --> valid{Output valid?}
    valid -- yes --> done[Done]
    valid -- no --> retry[Wait, try again]
    retry --> budget
```

| Part | Code |
|---|---|
| Retry loop | [`run_stage_call`](../../backend/app/llm/calls/stage_call.py), shared with the sheet survey; called by [`run_transcription_stage`](../../backend/app/llm/transcription/notes/stage.py) |
| Request: prompt, layout hint, image, schema | [`voiced_llm_request_for_page`](../../backend/app/llm/transcription/notes/voiced_request.py) |
| Prompt | [transcription/v4](../../backend/app/llm/prompts/transcription/v4.md), loaded by [`load_prompt_instructions`](../../backend/app/llm/calls/prompt_files.py) |
| Layout hint text | [`voiced_layout_hint_from_page_layout`](../../backend/app/llm/transcription/notes/page_layout_hint.py) |
| Your confirmed staves, if you skipped one | [`reading_choice_hint`](../../backend/app/llm/transcription/notes/reading_choice_hint.py) with [choice-v1](../../backend/app/llm/prompts/transcription/choice-v1.md) |
| Required answer shape | [`VoicedPageOutput`](../../backend/app/llm/transcription/schemas/voiced_output_schema.py) |
| Validation | [`page_output_from_text`](../../backend/app/llm/transcription/notes/stage.py): the schema, then whether it converts into the score model |
| Provider interface | [`LlmClient`](../../backend/app/llm/calls/client.py), [`LlmRequest`](../../backend/app/llm/calls/client.py) |
| OpenAI | [`OpenAiLlmClient`](../../backend/app/llm/providers/openai_provider.py), the module that sends; only `llm/providers/` imports the SDK |
| No API key | [`UnconfiguredLlmClient`](../../backend/app/llm/providers/unconfigured_client.py) rejects every call |

A request with a `completion_window` of 2 or 8 hours is a delayed one: OpenAI answers later for
less money, and the client asks every minute until the answer is there. Nothing sets it yet.

Timeouts, server errors, rate limits and invalid output are retried (3 attempts in total).
Refusals, rejected requests and cut-off output are not. The error classes are in
[errors.py](../../backend/app/llm/calls/errors.py).

## Token budget

The job may use 800,000 tokens, survey included
([`JobTokenBudget`](../../backend/app/services/reading/arrangement/job_transcription_progress.py)). Every attempt is
written to the job at once, so a crash cannot reset the budget. Pages that run out fail with
`budget_exceeded`. Because pages run in parallel, the limit can be exceeded by the calls
already running.

## What the AI returns

One page holds staves, identified by system and staff number. Each staff has a part label and
measures; each measure has up to two voices of notes, rests and chords. Every note has a box on
the page, a confidence and possibly alternative readings. No part ids yet: those need the whole
sheet, which is the next step.
