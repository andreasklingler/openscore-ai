# 5. Human review

[Back to overview](../README.md) · Previous: [Rule checks](4-rule-checks.md) · Next: [Export](6-export.md)

The user sees the page image next to the rendered score, with a list of
issues. Each issue comes with a suggested fix.

```mermaid
flowchart LR
    open[Open job]
    show[Page image beside<br/>rendered score]
    pick[Pick next issue<br/>spot is highlighted]
    decide{Decision}
    apply[Apply suggested fix]
    keep[Keep as transcribed]
    done{Issues left?}
    finish([Mark reviewed])

    open --> show --> pick --> decide
    decide -- accept --> apply --> done
    decide -- reject --> keep --> done
    done -- yes --> pick
    done -- no --> finish
```

- Rendering in the browser uses a MusicXML viewer, fed by the same exporter as
  [Export](6-export.md).
- Bigger corrections happen outside the app, for example in MuseScore, using
  the exported MusicXML.

## Open

- Rendering library (Verovio or OpenSheetMusicDisplay).
- Whether a user can re-upload a corrected MusicXML file.
