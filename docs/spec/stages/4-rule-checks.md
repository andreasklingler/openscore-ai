# 4. Rule checks

[Back to overview](../README.md) · Previous: [Transcription](3-transcription.md) · Next: [Human review](5-human-review.md)

Deterministic checks find doubtful places. They cost nothing and give the same
answer every time, so they run before any AI review layer.

```mermaid
flowchart LR
    score[/Score/]
    element[Element checks]
    measure[Measure checks]
    part[Part checks]
    issues[/ReviewIssue list<br/>with suggested fixes/]
    later[AI review layers<br/>later]

    score --> element --> measure --> part --> issues
    issues -.-> later
```

| Level | Example check | Example suggested fix |
|---|---|---|
| Element | confidence below a threshold, or marked unreadable by the AI | the AI's best guess |
| Measure | note durations don't add up to the time signature | the smallest change that makes it add up |
| Part | key or clef changes between pages without a sign | keep the earlier key |
| Score (later) | voices disagree in measure count or harmony | |

- Every issue has a level, a location (page and position), a message and, when
  possible, a suggested fix.
- Checks never change the score. Only the user's decision in review does.

## Open

- The full list of v1 checks and their thresholds.
