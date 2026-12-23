# 6. Export

[Back to the overview](README.md) · Spec: [export](../spec/modules/export.md)

```mermaid
flowchart LR
    score[Latest score version] --> xml[MusicXML]
    score --> midi[MIDI]
    score --> engraving[MusicXML for print] --> pdf[PDF]
```

`GET /api/v1/jobs/{id}/export/{format}` ([`create_export_router`](../../backend/app/api/export.py))
calls [`ExportService.export_job`](../../backend/app/services/export_service.py). A job can be exported
once it is `ready_for_review` or `reviewed`; downloading does not finish the review. Nothing is stored. MIDI and PDF are made again for each download; MusicXML may come from the in-memory cache.

| Format | Code |
|---|---|
| MusicXML | [`musicxml_from_score`](../../backend/app/exporters/music21_export.py), the only exporter that uses music21, with [music21_marks.py](../../backend/app/exporters/music21_marks.py) for the marks (the evaluation also uses it to read answer keys). It keeps our element ids ([`require_element_ids_written_once`](../../backend/app/exporters/element_id_check.py)). The file the review screen shows is kept in memory and downloaded as it is ([musicxml_cache.py](../../backend/app/services/musicxml_cache.py)). A bar with too many beats is written as read: music21 is kept from moving the surplus into the next bar ([music21_overfull_bars.py](../../backend/app/exporters/music21_overfull_bars.py)). |
| MIDI | [`midi_from_score`](../../backend/app/exporters/music21_export.py): one track per voice line ([midi_tracks.py](../../backend/app/exporters/midi_tracks.py)), ties joined, repeats and endings played out ([sounding_notes.py](../../backend/app/exporters/sounding_notes.py), [playback_order.py](../../backend/app/domain/score/views/playback_order.py)) |
| PDF | [`musicxml_for_engraving_from_score`](../../backend/app/exporters/music21_export.py), then [`pdf_from_musicxml`](../../backend/app/exporters/pdf_export.py): Verovio draws SVG pages, Typst makes the PDF. Automatically corrected notes nobody decided on are orange ([`unconfirmed_corrected_element_ids`](../../backend/app/domain/review/pre_correction.py)) |

A transposing part plays at concert pitch in MIDI ([`concert_pitch`](../../backend/app/domain/score/transposition.py)). MusicXML and PDF keep the written notes, and the MusicXML names the transposition.

Smaller decisions live next to them: [tie_marks.py](../../backend/app/exporters/tie_marks.py),
[signatures_for_export.py](../../backend/app/exporters/signatures_for_export.py),
[part_staves.py](../../backend/app/exporters/part_staves.py),
[title_credits.py](../../backend/app/exporters/title_credits.py). File names:
[`export_file_name`](../../backend/app/domain/jobs/export_files.py).

The review screen uses the same MusicXML writer through
`GET /api/v1/jobs/{id}/score.musicxml`, for any score version.
