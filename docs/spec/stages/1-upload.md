# 1. Upload

[Back to overview](../README.md) · Next: [Page preparation](2-page-preparation.md) · Details: [jobs and storage module](../modules/jobs-and-storage.md)

The user uploads a PDF. The backend validates it, stores it and creates one
job. One worker task then runs stages 2 to 4 in order for that job.

```mermaid
flowchart TD
    pick([User picks a PDF])
    validate{Valid PDF?<br/>size and page limits}
    reject([Error shown to user])
    store[Store file]
    job[Create job]
    queue[Queue the job<br/>for the worker]

    pick --> validate
    validate -- no --> reject
    validate -- yes --> store --> job --> queue
```

## Job lifecycle

```mermaid
stateDiagram-v2
    [*] --> uploaded
    uploaded --> preparing
    preparing --> surveying
    surveying --> transcribing
    surveying --> awaiting_choice
    awaiting_choice --> transcribing
    transcribing --> ready_for_review
    ready_for_review --> retrying_page
    retrying_page --> ready_for_review
    ready_for_review --> reviewed
    preparing --> failed
    surveying --> failed
    transcribing --> failed
```

- **A failed page doesn't fail the job.** It becomes a page-level issue in
  review with a "retry this page" action. Only the failed page is sent again;
  every other page reuses its stored result.
- `surveying` is a first look at one page. If it fails, the sheet is read
  without it.
- `awaiting_choice` waits for the user to confirm the parts; only jobs that
  asked for it get there.
- `transcribing` covers reading the pages and assembling the score. Rule
  checks are not a job state: they run whenever the review is loaded.
- The job fails if the PDF can't be prepared, if every page fails, or on an
  unexpected error. A failed job keeps its reason so the user sees what went
  wrong.
- **Export is an action, not a state.** A job that is `ready_for_review` or
  `reviewed` can be exported as often as the user likes.
- The frontend polls the job and shows progress per page (pending, reading,
  ok, failed). For a `failed` job it shows the job's failure reason instead,
  because pages may be left `pending` or `reading`.

## Open

- Maximum file size and page count per upload.
