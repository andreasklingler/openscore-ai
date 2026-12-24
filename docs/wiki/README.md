# Code wiki: how OpenScore AI works today

This wiki follows the data through the code as it is now. Each page says what goes
into a step, what comes out, and which function does the work. The
[spec](../spec/README.md) says what the app *should* do and why; this wiki does not repeat it.

## The whole flow

```mermaid
flowchart TD
    upload[1. Upload a PDF] --> prepare[2. Prepare pages and survey]
    prepare --> read[3. Read pages with the AI]
    read --> assemble[4. Assemble the score]
    assemble --> review[5. Review]
    review --> export[6. Export]

    click upload "https://github.com/andreasklingler/openscore-ai/blob/main/docs/wiki/1-upload-and-jobs.md"
    click prepare "https://github.com/andreasklingler/openscore-ai/blob/main/docs/wiki/2-prepare-and-survey.md"
    click read "https://github.com/andreasklingler/openscore-ai/blob/main/docs/wiki/3-reading.md"
    click assemble "https://github.com/andreasklingler/openscore-ai/blob/main/docs/wiki/4-assembly.md"
    click review "https://github.com/andreasklingler/openscore-ai/blob/main/docs/wiki/5-review.md"
    click export "https://github.com/andreasklingler/openscore-ai/blob/main/docs/wiki/6-export.md"
```

The boxes are not clickable in every viewer, so use this list:

1. [Upload, processes and job states](1-upload-and-jobs.md)
2. [Preparing pages, the sheet survey and the confirm step](2-prepare-and-survey.md)
3. [Reading pages with the AI](3-reading.md)
4. [Assembling the score](4-assembly.md)
5. [Review, decisions and page retry](5-review.md)
6. [Export](6-export.md)

Across all steps:

- [Frontend](frontend.md): screens, hooks and API calls
- [Data models and storage](data-and-storage.md): what the data is at each level, and what is saved
- [Module index](modules.md): every folder and module in one line

## Who calls the AI

Only two steps cost money: the sheet survey (one request per sheet) and reading (one request per
page). A request can take several attempts, and each attempt is paid. A successful answer is
stored and not paid for again. Everything else is plain code, including the image analysis and
all review checks.

## Keeping this wiki right

A pull request that changes a flow described here updates the page in the same pull request.
[test_wiki_links.py](../../backend/tests/architecture/test_wiki_links.py) fails when a linked file
is gone, or when a linked name is no longer defined in that file. It cannot tell whether the
text is still true.
