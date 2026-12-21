# 4. Rule checks

[Back to overview](../README.md) · Previous: [Transcription](3-transcription.md) · Next: [Human review](5-human-review.md) · Details: [rule checks module](../modules/rule-checks.md)

Deterministic checks find doubtful places. They cost nothing and give the same
answer every time, so they run before any AI review layer. The check groups are
independent of each other.

```mermaid
flowchart TD
    score[/Score/]
    element[Element checks]
    measure[Measure checks]
    part[Part checks]
    issues[/ReviewIssue list/]
    later[AI review layers<br/>later]

    score --> element --> issues
    score --> measure --> issues
    score --> part --> issues
    issues -.-> later
```

| Level | Example check | Suggested fix |
|---|---|---|
| Page | the page could not be transcribed | retry the page |
| Element | confidence below a threshold | the AI's alternative reading, if it gave one |
| Measure | note durations don't add up to the time signature | the one alternative reading that makes it add up, if exactly one does |
| Part | a page starts in a different key or clef than the previous page ended | keep the earlier one |
| Score (later) | voices disagree in measure count or harmony | |

- Every issue has a level, the affected element ids, a message, and a
  suggested fix **when one exists**. Issues without a fix are shown for
  confirmation only.
- Checks never change the score. Only the user's decisions in review do.
- The checks run again after every review decision, because a fix can solve or
  cause other issues.

The full v1 check list and thresholds are in the
[rule checks module](../modules/rule-checks.md#v1-checks).

Next to the rule checks, the [note head check](../modules/note-head-check.md)
measures each note head on the page image and flags notes whose head sits on
another line or space than their pitch says.
