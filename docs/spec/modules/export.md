# Module: export

[Back to export stage](../stages/6-export.md) · [Back to overview](../README.md)

How a `Score` becomes a MusicXML or MIDI file. The same MusicXML feeds the
[review screen](review.md).

## Parts and where they live

```mermaid
flowchart TD
    route[Export route<br/>api/]
    service[Export service<br/>services/]
    export[music21 export<br/>exporters/music21_export.py]

    route --> service --> export
```

- `music21_export.py` is the only module that imports music21. Its public
  functions take our types and return bytes, so no music21 object leaves it:
  - `musicxml_from_score(score) -> bytes`
  - `midi_from_score(score, settings) -> bytes`
- Its one suppression is a file-level pyright comment that names the rules
  (`reportMissingTypeStubs`, `reportUnknownMemberType`, ...) and says why.
- Files are made on demand and not stored; making them is fast.

## Mapping rules

| Our model | In the file |
|---|---|
| `element_id` | MusicXML `id` attribute on notes, rests and measures ([confirmed by a spike](review.md#element-ids-in-the-drawing)). The exporter checks that ids are unique, because music21 and Verovio don't |
| printed signatures | written where printed; the first measure always gets the signatures in force, or defaults if none: treble clef, 4/4, C major |
| sounding `Pitch` | pitch with accidentals shown as music21 decides from the key |
| `tied_to_next` | tie start on this note, tie stop on the next |
| full-measure rest | a whole-bar rest (`measure="yes"`) |
| `Part.name` | part name |
| `Score.title`, `composer` | work title and creator; always set (empty if unknown), otherwise music21 adds "Music21 Fragment" |

MIDI settings (`MidiSettings`, from config): tempo 100 quarter notes per
minute (v1 has no tempo marks) and a piano sound. Ties become one long note.

## API

`GET /api/v1/jobs/{job_id}/export/{export_format}`

- `export_format`: StrEnum `musicxml` or `midi`.
- Needs job state `reviewed`, else 409 `job_state_conflict`.
- Uses the job's last score version. File name from the upload's name, made
  safe (letters, digits, `-`, `_` only), e.g. `choir-piece.musicxml`.
- File response with an explicit `response_class`.

## Tests

- Synthetic scores only (no real sheets in the repo).
- Round trip: `musicxml_from_score`, read back with music21, compare pitches,
  durations, ties and signatures.
- Every element id appears in the written MusicXML; duplicate ids raise an
  error.
- MIDI: read back the note list and compare pitches and lengths.

## Open

- Tempo and sound as user settings, once tempo marks are read.
