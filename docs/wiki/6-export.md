# 6. Export

[Back to the overview](README.md) · Spec: [export](../spec/modules/export.md)

```mermaid
flowchart LR
    score[Latest score version] --> xml[MusicXML]
    score --> midi[MIDI]
    score --> engraving[MusicXML for print] --> pdf[PDF]
```

`GET /api/v1/jobs/{id}/export/{format}` ([`create_export_router`](../../backend/app/api/uploads/export.py))
calls [`ExportService.export_job`](../../backend/app/services/export/export_service.py). A job can be exported
once it is `ready_for_review`. Nothing is stored. MIDI and PDF are made again for each download; MusicXML may come from the in-memory cache.
A title or composer changed in the library replaces the sheet's in every download, transposed files and
voice sheets included ([`score_with_texts`](../../backend/app/domain/library/labelled_score.py)); such a
MusicXML file is written anew instead of taken from the cache. File names still come from the upload's name.

| Format | Code |
|---|---|
| MusicXML | [`musicxml_from_score`](../../backend/app/exporters/musicxml/music21_export.py), the only exporter that uses music21, with [music21_marks.py](../../backend/app/exporters/notation/music21_marks.py) for the marks (the evaluation also uses it to read answer keys). It keeps our element ids ([`require_element_ids_written_once`](../../backend/app/exporters/musicxml/element_id_check.py)). The file the review screen shows is kept in memory and downloaded as it is ([musicxml_cache.py](../../backend/app/services/common/musicxml_cache.py)). After a change, only the parts whose music changed are written again and put into that file ([part_rewrite.py](../../backend/app/exporters/musicxml/part_rewrite.py)). A bar with too many beats is written as read: music21 is kept from moving the surplus into the next bar ([music21_overfull_bars.py](../../backend/app/exporters/notation/music21_overfull_bars.py)). |
| MIDI | [`midi_from_score`](../../backend/app/exporters/musicxml/music21_export.py): one track per voice line ([midi_tracks.py](../../backend/app/exporters/sound/midi_tracks.py)), ties joined, repeats and endings played out ([sounding_notes.py](../../backend/app/exporters/sound/sounding_notes.py), [playback_order.py](../../backend/app/domain/score/views/playback_order.py)) |
| PDF | [`musicxml_for_engraving_from_score`](../../backend/app/exporters/musicxml/music21_export.py), then [`pdf_from_musicxml`](../../backend/app/exporters/pdf/pdf_export.py): Verovio draws SVG pages, Typst makes the PDF. Automatically corrected notes nobody decided on are orange ([`unconfirmed_corrected_element_ids`](../../backend/app/domain/review/corrections/automatic/pre_correction.py)) |

**Transposing.** With `semitones` the export first makes a
[transposed score](../../backend/app/domain/score/derived/transposed_score.py) from the stored one;
everything after that is unchanged. The preview's
[range warnings](../../backend/app/domain/score/derived/range_warnings.py) come from the same score.
A sheet [for another instrument](../../backend/app/domain/score/derived/instrument_part.py) rewrites
one part's notes, key and clef.

**Voice sheets.** `GET /api/v1/jobs/{id}/voice-sheets` answers with a ZIP of one PDF per chosen part
([`VoiceSheetService`](../../backend/app/services/export/voice_sheet_service.py),
[voice_sheets.py](../../backend/app/services/export/voice_sheets.py)). Each sheet is made like this:

1. [`voice_sheet_score`](../../backend/app/domain/score/derived/voice_sheet_score.py) takes the chosen
   part and adds what concerns everyone: repeats, jumps, rehearsal letters, and the
   [tempo words](../../backend/app/domain/score/derived/tempo_words.py) above the top part.
2. The MusicXML is written with the voice name on top.
3. Rest bars in a row are marked as one [long rest](../../backend/app/domain/score/derived/long_rests.py).
4. The pages are engraved. If a page can end before a system that
   [starts at a rest](../../backend/app/domain/score/derived/calm_turns.py) without overfilling a later
   page, it does ([page_turns.py](../../backend/app/exporters/pdf/page_turns.py)).

A transposing part plays at concert pitch in MIDI ([`concert_pitch`](../../backend/app/domain/score/instruments/transposition.py)). MusicXML and PDF keep the written notes, and the MusicXML names the transposition.

Smaller decisions live next to them: [tie_marks.py](../../backend/app/exporters/sound/tie_marks.py),
[signatures_for_export.py](../../backend/app/exporters/sound/signatures_for_export.py),
[part_staves.py](../../backend/app/exporters/musicxml/part_staves.py),
[title_credits.py](../../backend/app/exporters/musicxml/title_credits.py). File names:
[`export_file_name`](../../backend/app/domain/jobs/export_files.py).

Listening uses the MIDI export's rules: `GET /api/v1/jobs/{id}/playback`
([`create_playback_router`](../../backend/app/api/uploads/playback.py)) answers the sounding notes and the
bars as played ([`playback_of_score`](../../backend/app/exporters/sound/playback.py),
types in [playback.py](../../backend/app/domain/jobs/playback.py)). The browser makes the sound:
the player under the score ([PlayerBar.tsx](../../frontend/src/features/listen/PlayerBar.tsx))
turns the notes into tones ([playbackTones.ts](../../frontend/src/features/listen/playbackTones.ts))
and sounds them with Web Audio ([tonePlayer.ts](../../frontend/src/features/listen/tonePlayer.ts)).
The drawn score and the note box know the player only through
[listeningContext.ts](../../frontend/src/listening/listeningContext.ts), provided by
[ListeningProvider.tsx](../../frontend/src/features/listen/ListeningProvider.tsx): it marks the
sounding notes, plays from the selected note or only its bar (the server lists what is written in each bar), and sounds a changed pitch.

The review screen uses the same MusicXML writer through
`GET /api/v1/jobs/{id}/score.musicxml`, for any score version.

Practice tracks are made in the browser, in a worker so that the app stays usable
([features/practice](../../frontend/src/features/practice/practiceTracks.ts)): for each voice the
listening tones, optionally after a bar of clicks, are computed into samples
([synthesis.ts](../../frontend/src/features/practice/synthesis.ts)), encoded as MP3 and packed into one ZIP.
They are the third tab of the Download screen and are transposed like everything else there:
`GET /api/v1/jobs/{id}/playback?semitones=N` sends the moved notes.
