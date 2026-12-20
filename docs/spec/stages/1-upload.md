# 1. Upload

[Back to overview](../README.md) · Next: [Page preparation](2-page-preparation.md)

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
    preparing --> transcribing
    transcribing --> checking
    checking --> ready_for_review
    ready_for_review --> retrying_page
    retrying_page --> ready_for_review
    ready_for_review --> reviewed
    preparing --> failed
    checking --> failed
```

- **A failed page doesn't fail the job.** It becomes a page-level issue in
  review with a "retry this page" action. Only the failed page is sent again;
  every other page reuses its stored result.
- The job fails only if no page can be prepared or checked at all. A failed
  job keeps its error reason so the user sees what went wrong.
- **Export is an action, not a state.** A reviewed job can be exported as often
  as the user likes.
- The frontend polls the job status and shows progress per page.

## Open

- Maximum file size and page count per upload.
