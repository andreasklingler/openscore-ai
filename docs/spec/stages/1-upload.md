# 1. Upload

[Back to overview](../README.md) · Next: [Page preparation](2-page-preparation.md)

The user uploads a PDF. The backend validates it, stores it and creates a job.
Every later stage moves the job forward.

```mermaid
flowchart LR
    pick([User picks a PDF])
    validate{Valid PDF?<br/>size and page limits}
    reject([Error shown to user])
    store[Store file]
    job[Create job]
    queue[Queue page preparation]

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
    ready_for_review --> reviewed
    reviewed --> exported
    preparing --> failed
    transcribing --> failed
    checking --> failed
    exported --> [*]
```

- The frontend polls the job status and shows progress per page.
- A failed job keeps its error reason so the user sees what went wrong.

## Open

- Maximum file size and page count per upload.
