# 5. Human review

[Back to overview](../README.md) · Previous: [Rule checks](4-rule-checks.md) · Next: [Export](6-export.md)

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
```

- Decisions are stored, so a re-check doesn't ask the same question again.
- Rendering in the browser uses a MusicXML viewer, fed by the same exporter as
  [Export](6-export.md).
- Bigger corrections happen outside the app, for example in MuseScore, using
  the exported MusicXML.

## Open

- Rendering library (Verovio or OpenSheetMusicDisplay).
- Whether a user can re-upload a corrected MusicXML file.
