# Module: sheet survey

[Back to overview](../README.md) · Roadmap: [sheet survey](../roadmap/sheet-survey.md), [work packages](../roadmap/v2-work-packages.md#add-on-sheet-survey) · Related: [transcription](transcription.md)

A cheap first look at a sheet before its notes are read: title, composer and
date, who sings or plays each staff, and which kinds of notation are used. Why
and how it is used is on the [roadmap page](../roadmap/sheet-survey.md).

Built so far: the output schema, the prompt and the survey types (WP50). No
call is made yet; the survey stage, its settings and its stored results follow
in WP51.

## From the AI output to the survey

```mermaid
flowchart LR
    prompt[/Prompt survey/v1/]
    output[/SheetSurveyOutput/]
    convert[sheet_survey_from_output]
    survey[/SheetSurvey/]

    prompt -- "one page image" --> output --> convert --> survey
```

| Part | Where |
|---|---|
| Prompt | `llm/prompts/survey/v1.md` |
| Output schema (Pydantic), `SURVEY_SCHEMA_VERSION = 1` | `llm/survey/output_schema.py` |
| Conversion | `llm/survey/survey_conversion.py` |
| Survey types (dataclasses) | `domain/sheet_survey.py` |
| `Instrument` | `domain/score/instrument.py` |

`OutputModel`, `Confidence` and `PrintedText`, which the schemas of all stages
share, are in `llm/output_model.py`.

## Survey types

```mermaid
classDiagram
    class SheetSurvey {
        metadata
        staves
        features
    }
    class SurveyStaff {
        staff_number
        printed_label?
        performers
        brace_group?
        is_pedal
        clef?
        confidence
    }
    class SurveyPerformer {
        performer_kind
        voice_type?
        instrument?
    }
    class SurveyFeatures {
        has_lyrics
        has_dynamics
        has_two_voices_on_a_staff
        has_chords
    }
    SheetSurvey *-- SurveyStaff
    SheetSurvey *-- SurveyFeatures
    SurveyStaff *-- "1..2" SurveyPerformer
```

The fields per staff are explained in
[parts and instruments](../roadmap/sheet-survey.md#parts-and-instruments).

- **One page, its first system.** `staves` holds the staves of the page's
  first system, numbered 1, 2, ... from the top; it is empty for a page without
  staves. Metadata and features describe the whole page. Which page was
  surveyed is known to the caller, not to the survey.
- **Performers.** The AI answers with one of three shapes, so a voice can't
  have an instrument: `voice` with a `voice_type` (null for a voice that is none
  of the four, such as a baritone), `instrument` with an `Instrument` (`other`
  when it is not in the list), or `unknown`.
- **Instruments.** `Instrument` lists common choir accompaniment and orchestra
  instruments. Sizes and tunings (clarinet in A, alto recorder) are no
  instruments of their own; the printed label keeps the exact name.
- **Brace groups.** The staves of one group must be neighbours.
- **Organ pedal.** A pedal staff outside the brace, right below a brace group,
  joins that group. Our code does this, so the AI only reports what is drawn. A
  pedal staff with no brace group above it can't join anything and is invalid.
- **Invalid output.** Split brace groups, a pedal staff without an organ, and
  skipped or repeated staff numbers fail the schema's validation, so the stage
  (WP51) treats them like any invalid output: retried, never stored.
- **Metadata** uses `PageMetadata`, like a page that was read. Blank text counts
  as not printed.
