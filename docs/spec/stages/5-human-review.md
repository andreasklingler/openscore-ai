# 5. Human review

[Back to overview](../README.md) · Previous: [Rule checks](4-rule-checks.md) · Next: [Export](6-export.md) · Details: [review module](../modules/review.md)

The user sees the page image next to the rendered score, with a list of
issues. Most issues come with a suggested fix.

```mermaid
flowchart TD
    show[Page image beside<br/>rendered score]
    pick[Next issue<br/>spot is highlighted]
    has_fix{Suggested fix?}
    decide{Accept fix?}
    apply[New Score<br/>with fix applied]
    keep[Keep as transcribed]
    recheck[Run rule checks again]
    done{Issues left?}
    finish([Mark reviewed])

    show --> pick --> has_fix
    has_fix -- yes --> decide
    has_fix -- no --> keep
    decide -- yes --> apply --> recheck
    decide -- no --> keep --> recheck
    recheck --> done
    done -- yes --> pick
    done -- no --> finish
    pick -. "finish anyway,<br/>rest stays as is" .-> finish
```

- Decisions are stored, so a re-check doesn't ask the same question again.
- Rendering in the browser uses **Verovio**, fed by the same MusicXML exporter
  as [Export](6-export.md). Our element ids survive into the drawing, so an
  issue can highlight the exact note.
- Bigger corrections happen outside the app, for example in MuseScore, using
  the exported MusicXML.

Open points are listed in the [review module](../modules/review.md#open).
