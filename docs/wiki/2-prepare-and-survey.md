# 2. Preparing pages, the sheet survey and the confirm step

[Back to the overview](README.md) · Spec: [page preparation](../spec/stages/2-page-preparation.md), [layout](../spec/modules/layout.md), [survey](../spec/modules/survey.md)

```mermaid
flowchart TD
    pdf[PDF bytes] --> images[One grayscale PNG per page]
    images --> layout[Layout: systems, staves, braces, bar lines]
    layout --> survey[Survey of one page: AI call]
    survey --> next{Check parts first?}
    next -- yes --> confirm[User confirms parts]
    next -- no --> read[Read the pages]
    confirm --> read
```

## Page images

[`page_images_from_pdf`](../../backend/app/services/common/page_preparation.py) renders each page at
200 dpi (or, with full-size images switched on, the scan's own higher resolution) in grayscale and cuts off the white margins
([`crop_white_margins`](../../backend/app/services/common/page_preparation.py)). Out: one
[`PageImage`](../../backend/app/domain/sheet/page_images.py) per page. Where a page is rendered larger than usual, layout finding runs on a second, usual-size rendering of it.

## Layout (no AI)

[`find_page_layout`](../../backend/app/services/reading/pages/page_layout_finding.py) runs the image analysis:

| Step | Code |
|---|---|
| Ink versus paper | [`ink_mask_from_gray_pixels`](../../backend/app/imaging/pixels/page_pixels.py) |
| Five-line staves | [`find_staves`](../../backend/app/imaging/pixels/staff_lines.py) |
| Staves grouped into systems | [`page_layout_from_staves`](../../backend/app/imaging/layout/page_layout.py) |
| Curly braces | [`find_brace_groups`](../../backend/app/imaging/layout/braces.py) |
| Bar lines per staff | [`find_staff_bar_lines`](../../backend/app/imaging/layout/bar_lines.py) |

Out: a [`PageLayout`](../../backend/app/domain/sheet/layout.py). It is only a help: if the analysis
fails, the page is read without it.

The worker's `_prepare_pages` in [worker.py](../../backend/app/services/worker/worker.py) saves the
images, page rows and layouts, and moves the job to `surveying`.

## Sheet survey (one cheap AI call)

[`SheetSurveyStep`](../../backend/app/services/survey/sheet_survey_step.py) picks the first page with
staves ([`page_to_survey`](../../backend/app/services/survey/sheet_survey_step.py)) and calls
[`SheetSurveyService.survey_page`](../../backend/app/services/survey/sheet_survey.py):

1. Look for a stored answer for this image, model, settings and prompt.
2. Otherwise [`run_survey_stage`](../../backend/app/llm/survey/stage.py) sends
   [prompt survey/v4](../../backend/app/llm/prompts/survey/v4.md). The answer must match
   [`SheetSurveyOutput`](../../backend/app/llm/survey/output_schema.py).
3. Store the answer.

Out: a [`SheetSurvey`](../../backend/app/domain/sheet/sheet_survey.py): title, composer, date, the
staves of the first system with who sings or plays them, and which notation appears. The job
keeps only the key of the stored answer. A failed survey never fails the job.

## Confirm step (optional)

If the upload asked to check the parts and the survey found staves, the job waits in
`awaiting_choice`.

- `GET /api/v1/jobs/{id}/survey` returns what was found, and
  `POST /api/v1/jobs/{id}/reading-choice` sends the answers
  ([`create_reading_choice_router`](../../backend/app/api/uploads/reading_choice.py)).
- [`ReadingChoiceService.confirm`](../../backend/app/services/survey/reading_choice_service.py) stores
  a [`ReadingChoice`](../../backend/app/domain/sheet/reading_choice.py). The worker then picks the job up.

The survey and the choice together are
[`SheetKnowledge`](../../backend/app/services/reading/arrangement/sheet_arrangement.py). They are used *after*
reading, to split, skip and name parts and to set the metadata ([page 4](4-assembly.md)). The
reading call itself does not see them.
