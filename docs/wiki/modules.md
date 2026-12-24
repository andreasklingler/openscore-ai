# Module index

[Back to the overview](README.md)

Every backend module with the first line of its own description. Tests in
`backend/tests/unit` follow the same folders.

Which folder may import which is listed in
[test_folder_imports.py](../../backend/tests/unit/test_folder_imports.py), which fails on a new
dependency. `domain` and `core` import no other folder.

## [app](../../backend/app)

OpenScore AI backend.

| Module | What it does |
|---|---|
| [main.py](../../backend/app/main.py) | FastAPI application entry point. |
| [openapi_schema_export.py](../../backend/app/openapi_schema_export.py) | Write the API's OpenAPI schema to a file: `python -m app.openapi_schema_export <path>`. |
| [worker_main.py](../../backend/app/worker_main.py) | Entry point of the job worker process: `python -m app.worker_main` from `backend/`. |

## [app/api](../../backend/app/api)

HTTP layer: routers, request and response schemas, error responses.

| Module | What it does |
|---|---|
| [error_responses.py](../../backend/app/api/error_responses.py) | The JSON error shape of the API and the exception handlers that produce it. |
| [export.py](../../backend/app/api/export.py) | Export route: a job's score as a MusicXML, MIDI or PDF file to download. |
| [jobs.py](../../backend/app/api/jobs.py) | Job routes: upload a PDF, list jobs, read one job with its page statuses, delete a job. |
| [media_types.py](../../backend/app/api/media_types.py) | Media types of the files the API sends. |
| [reading_choice.py](../../backend/app/api/reading_choice.py) | Confirm step routes: what the sheet survey found, and the user's answer to it. |
| [review.py](../../backend/app/api/review.py) | Review routes: review state, decisions, page retry, finishing, page images and MusicXML. |
| [unexpected_error_middleware.py](../../backend/app/api/unexpected_error_middleware.py) | Answers unexpected exceptions with 500 `internal_error` without leaking their text to logs. |
| [part_sheets.py](../../backend/app/api/part_sheets.py) | Part sheet routes: upload further PDFs for a job, list them, say which part each is, serve their page images and remove them. |

## [app/core](../../backend/app/core)

Cross-cutting building blocks: configuration and logging setup.

| Module | What it does |
|---|---|
| [config.py](../../backend/app/core/config.py) | Application configuration, read from environment variables and an optional `.env` file. |
| [logging_setup.py](../../backend/app/core/logging_setup.py) | Logging setup for the API and the worker. |

## [app/domain](../../backend/app/domain)

Pure domain models and business rules. Imports nothing from the other layers.

| Module | What it does |
|---|---|
| [errors.py](../../backend/app/domain/errors.py) | Error types that the domain and services raise and the API reports to the user. |
| [validation.py](../../backend/app/domain/validation.py) | Invariant checks shared by the domain dataclasses. |

## [app/domain/sheet](../../backend/app/domain/sheet)

A sheet and its pages: images, layout, survey, reading choice and pages as read.

| Module | What it does |
|---|---|
| [system_selection.py](../../backend/app/domain/sheet/system_selection.py) | Which systems of a page are asked for one by one, or that the page is read whole. |
| [layout.py](../../backend/app/domain/sheet/layout.py) | The layout of a page: its systems, their staves and braces, and the bar lines of each staff. |
| [page_images.py](../../backend/app/domain/sheet/page_images.py) | Page images: one prepared image per PDF page, the input of transcription and review. |
| [pages.py](../../backend/app/domain/sheet/pages.py) | One page after transcription: the level between the AI output and the assembled `Score`. |
| [reading_choice.py](../../backend/app/domain/sheet/reading_choice.py) | What the user confirmed about a sheet before it is read: its staves, metadata and lyrics. |
| [reading_choice_application.py](../../backend/app/domain/sheet/reading_choice_application.py) | Decide whether the user's confirmed reading choice is sent to the AI with a page. |
| [sheet_survey.py](../../backend/app/domain/sheet/sheet_survey.py) | The sheet survey: what is on a sheet, found with a first look before the music is read. |

## [app/domain/parts](../../backend/app/domain/parts)

Which staff belongs to which part: staff readings, mapping and voice assignment.

| Module | What it does |
|---|---|
| [first_system.py](../../backend/app/domain/parts/first_system.py) | Match what is known per staff of the sheet's first system to the parts read from them. |
| [part_assignment.py](../../backend/app/domain/parts/part_assignment.py) | Part assignment: which part or parts each staff of the sheet belongs to. |
| [part_assignment_extension.py](../../backend/app/domain/parts/part_assignment_extension.py) | Extend the part assignment of a sheet by the staves of a page that was read again. |
| [part_labels.py](../../backend/app/domain/parts/part_labels.py) | Read the part name printed at a staff's start: which singers it names. |
| [sheet_description.py](../../backend/app/domain/parts/sheet_description.py) | What the survey guessed or the user confirmed is on a sheet, and how that names and splits its parts. |
| [staff_layout_choice.py](../../backend/app/domain/parts/staff_layout_choice.py) | What the user chose for the staves of a sheet: split or joint, keyboard parts, skipped. |
| [staff_mapping.py](../../backend/app/domain/parts/staff_mapping.py) | Map the staves of every system to the lines of the score. |
| [staff_readings.py](../../backend/app/domain/parts/staff_readings.py) | What one read staff tells about the parts on it, the input of mapping staves to parts. |
| [voice_assignment.py](../../backend/app/domain/parts/voice_assignment.py) | Decide which parts the score lines become, and which voice of each staff goes where. |

## [app/domain/assembly](../../backend/app/domain/assembly)

Building the score from the read pages.

| Module | What it does |
|---|---|
| [measure_columns.py](../../backend/app/domain/assembly/measure_columns.py) | Measure columns of a page with several staves, and the empty measures that fill their gaps. |
| [part_assembly.py](../../backend/app/domain/assembly/part_assembly.py) | Page assembly: join the measures one part has on each page into one `Part`. |
| [part_staff_voices.py](../../backend/app/domain/assembly/part_staff_voices.py) | What a part takes from one read staff: voices, slur and hairpin ends, directions. |
| [score_metadata.py](../../backend/app/domain/assembly/score_metadata.py) | The title, composer and date of a sheet, taken from the pages that print them. |
| [spanner_pairing.py](../../backend/app/domain/assembly/spanner_pairing.py) | Pair the written ends of slurs and hairpins into the spanners of a part. |
| [voice_assembly.py](../../backend/app/domain/assembly/voice_assembly.py) | Assembly of voices into parts: build the v3 score from staves that hold several voices. |
| [split_bars.py](../../backend/app/domain/assembly/split_bars.py) | Join a bar that a one-part sheet writes over two lines. |

## [app/domain/comparison](../../backend/app/domain/comparison)

Comparing a transcribed score with its answer key, for the evaluation.

| Module | What it does |
|---|---|
| [mark_comparison.py](../../backend/app/domain/comparison/mark_comparison.py) | Count the dynamics, slurs and other marks the AI found, against an answer key. |
| [flags.py](../../backend/app/domain/comparison/flags.py) | Count how many wrong notes the review flags and how many flags are false. |
| [flagged_elements.py](../../backend/app/domain/comparison/flagged_elements.py) | Find the notes and rests that review issues point at. |
| [part_mapping_comparison.py](../../backend/app/domain/comparison/part_mapping_comparison.py) | Check, system by system, that the AI gave each staff to the right part. |
| [survey_comparison.py](../../backend/app/domain/comparison/survey_comparison.py) | Compare the sheet survey with the title, composer and performers of an answer key. |
| [score_comparison.py](../../backend/app/domain/comparison/score_comparison.py) | Compare a transcribed score with its answer key, for the evaluation of the AI reader. |
| [sequence_alignment.py](../../backend/app/domain/comparison/sequence_alignment.py) | Align two sequences with an edit distance, for comparing a transcription with its answer key. |
| [singer_lines.py](../../backend/app/domain/comparison/singer_lines.py) | Give each singer of a shared staff a line of their own before scores are compared. |

## [app/domain/part_sheets](../../backend/app/domain/part_sheets)

Checking the score against part sheets.

| Module | What it does |
|---|---|
| [matching.py](../../backend/app/domain/part_sheets/matching.py) | Suggest which part of the score a part sheet is, by its notes and names. |
| [comparison.py](../../backend/app/domain/part_sheets/comparison.py) | Find where a part sheet and its part of the score differ, bar by bar and note by note. |
| [event_content.py](../../backend/app/domain/part_sheets/event_content.py) | What a note or rest says, to compare two sources, and how unlike two bars are. |
| [review_layer.py](../../backend/app/domain/part_sheets/review_layer.py) | Turn the differences between score and part sheets into review issues with fixes. |
| [words.py](../../backend/app/domain/part_sheets/words.py) | Fill and compare the words of the score with the part sheets. |
| [fix_safety.py](../../backend/app/domain/part_sheets/fix_safety.py) | Offer a sheet's reading as a fix only if the bar can still be written out afterwards. |
| [disagreements.py](../../backend/app/domain/part_sheets/disagreements.py) | What one difference between score and part sheet holds. |
| [gap_alignment.py](../../backend/app/domain/part_sheets/gap_alignment.py) | Align two sequences keeping the items without a counterpart. |
| [line_grouping.py](../../backend/app/domain/part_sheets/line_grouping.py) | One issue for a line where part sheet and score differ all through. |
| [bar_places.py](../../backend/app/domain/part_sheets/bar_places.py) | Find the whole bar of a part sheet around the place an issue points at. |

## [app/domain/jobs](../../backend/app/domain/jobs)

Uploads, jobs and what is stored: score versions, paid AI answers, usage and exports.

| Module | What it does |
|---|---|
| [ai_usage.py](../../backend/app/domain/jobs/ai_usage.py) | What the AI calls of a job used, per model, and what that costs. |
| [content_hash.py](../../backend/app/domain/jobs/content_hash.py) | Content hashes: the SHA-256 of a file's bytes, used as its name and as a cache key. |
| [export_files.py](../../backend/app/domain/jobs/export_files.py) | The file formats a job can be downloaded in, and the names of those files. |
| [job.py](../../backend/app/domain/jobs/job.py) | Jobs and their pages: the states they go through and what is stored about them. |
| [part_sheet.py](../../backend/app/domain/jobs/part_sheet.py) | Part sheets: further PDFs of a job, each one singer's or instrument's music. |
| [score_versions.py](../../backend/app/domain/jobs/score_versions.py) | Versions of a job's score: every accepted fix and every page retry saves a new one. |
| [stored_surveys.py](../../backend/app/domain/jobs/stored_surveys.py) | Stored sheet surveys: every paid survey answer is kept, so it is never paid for twice. |
| [stored_transcriptions.py](../../backend/app/domain/jobs/stored_transcriptions.py) | Stored AI transcriptions: every paid page reading is kept, so it is never paid for twice. |
| [uploads.py](../../backend/app/domain/jobs/uploads.py) | Errors for uploaded files that cannot become a job. |

## [app/domain/review](../../backend/app/domain/review)

Review: issues found in a score, the fixes they suggest and the user's decisions.

| Module | What it does |
|---|---|
| [apply_fix.py](../../backend/app/domain/review/apply_fix.py) | Apply a suggested fix to a score, giving a new score. |
| [automatic_corrections.py](../../backend/app/domain/review/automatic_corrections.py) | Every correction made on a stored score, for review, rendering and export. |
| [corrected_score.py](../../backend/app/domain/review/corrected_score.py) | A corrected score with the list entries that undo its corrections. |
| [page_key_slip.py](../../backend/app/domain/review/page_key_slip.py) | Correct a key read wrong at the start of a page. |
| [case_limit.py](../../backend/app/domain/review/case_limit.py) | Keep the review short: only the most important issues stay cases. |
| [confirmed_doubts.py](../../backend/app/domain/review/confirmed_doubts.py) | Drop doubts about pitches that other parts confirm. |
| [deciding.py](../../backend/app/domain/review/deciding.py) | Rules for deciding on one open issue: which issue it is, and whether the decision fits it. |
| [decisions.py](../../backend/app/domain/review/decisions.py) | The user's decision on one review issue. |
| [edits.py](../../backend/app/domain/review/edits.py) | Score edits: the single changes a suggested fix is made of. |
| [issue_id.py](../../backend/app/domain/review/issue_id.py) | Stable ids for review issues. |
| [issue_order.py](../../backend/app/domain/review/issue_order.py) | The open issues of a review, in the order the review screen shows them. |
| [issue_place.py](../../backend/app/domain/review/issue_place.py) | Name the part and voice an issue is about, for the issue list. |
| [issues.py](../../backend/app/domain/review/issues.py) | Review issues: doubtful places in a score, each with what the user can do about it. |
| [page_issues.py](../../backend/app/domain/review/page_issues.py) | Issues about a whole page, added by the review service after every check run. |
| [pre_correction.py](../../backend/app/domain/review/pre_correction.py) | Correct the bars that cannot be right before the user reviews the score. |
| [recorded_decisions.py](../../backend/app/domain/review/recorded_decisions.py) | Stored review decisions: what the user decided on which issue, on which score version. |
| [replay.py](../../backend/app/domain/review/replay.py) | Replaying accepted fixes on a score assembled again after a page retry. |
| [review_layer.py](../../backend/app/domain/review/review_layer.py) | The protocol every review layer implements: rule checks now, AI review layers later. |

## [app/domain/review/ai_solving](../../backend/app/domain/review/ai_solving)

The AI settles the doubts of a review, and leaves only the most important ones to the user.

| Module | What it does |
|---|---|
| [applying.py](../../backend/app/domain/review/ai_solving/applying.py) | Apply the stored AI resolutions to a score and to its review issues. |
| [bar_lengths.py](../../backend/app/domain/review/ai_solving/bar_lengths.py) | Tell whether a change makes a bar fit its time signature less well. |
| [choosing.py](../../backend/app/domain/review/ai_solving/choosing.py) | Decide which judged doubts the app settles and which few stay cases. |
| [second_round.py](../../backend/app/domain/review/ai_solving/second_round.py) | Find what clashes in the changed bars, to ask about them once more. |
| [doubts.py](../../backend/app/domain/review/ai_solving/doubts.py) | Collect what to ask the AI, bar by bar. |
| [resolutions.py](../../backend/app/domain/review/ai_solving/resolutions.py) | A doubt put to the AI, its verdict and what becomes of it. |

## [app/domain/review/harmony](../../backend/app/domain/review/harmony)

Finds notes that clash with what sounds at the same moment, without any AI call.

| Module | What it does |
|---|---|
| [chords.py](../../backend/app/domain/review/harmony/chords.py) | Which sets of sounding notes make a chord built in thirds. |
| [clashes.py](../../backend/app/domain/review/harmony/clashes.py) | Find the notes that clash with what sounds at the same moment. |
| [doubled_lines.py](../../backend/app/domain/review/harmony/doubled_lines.py) | Find the one note where two parts that double each other go apart. |
| [findings.py](../../backend/app/domain/review/harmony/findings.py) | What the harmony checks report: a note worth a closer look, and why. |
| [harmony_check.py](../../backend/app/domain/review/harmony/harmony_check.py) | Run every harmony check on a score. They need no AI call. |
| [melody.py](../../backend/app/domain/review/harmony/melody.py) | Find notes that make their own line awkward to sing. |
| [note_lines.py](../../backend/app/domain/review/harmony/note_lines.py) | Every note of a score as it sounds, at its place in time. |
| [pitches.py](../../backend/app/domain/review/harmony/pitches.py) | Small questions about pitches that the harmony checks share. |
| [repeated_figures.py](../../backend/app/domain/review/harmony/repeated_figures.py) | Find the one note by which a bar differs from a repetition of it in the same line. |
| [single_notes.py](../../backend/app/domain/review/harmony/single_notes.py) | Find notes doubtful for their own key or line: a lone accidental or a wild leap. |

## [app/domain/review/rule_checks](../../backend/app/domain/review/rule_checks)

Rule checks: deterministic checks that find doubtful places in a score.

| Module | What it does |
|---|---|
| [check_context.py](../../backend/app/domain/review/rule_checks/check_context.py) | What every rule check reads: the score, the settings, the failed pages and the views per part. |
| [crossing_voices.py](../../backend/app/domain/review/rule_checks/crossing_voices.py) | Check: two voices of one staff that cross for longer than a beat are suspicious. |
| [descriptions.py](../../backend/app/domain/review/rule_checks/descriptions.py) | Short English descriptions of pitches, durations, readings and signs, for issue messages. |
| [duration_fixes.py](../../backend/app/domain/review/rule_checks/duration_fixes.py) | Ways to make a voice fill its measure, ranked from the most to the least likely. |
| [extreme_pitch.py](../../backend/app/domain/review/rule_checks/extreme_pitch.py) | Check: notes far above or below the staff, or outside their voice's range, are probably misread. |
| [fix_exemptions.py](../../backend/app/domain/review/rule_checks/fix_exemptions.py) | Which voices that do not fill their measure may well be right as they are. |
| [low_confidence.py](../../backend/app/domain/review/rule_checks/low_confidence.py) | Check: notes, rests and measures the AI was unsure about. |
| [measure_count.py](../../backend/app/domain/review/rule_checks/measure_count.py) | Check: a part must have as many bars in a system as the page image shows bar lines for. |
| [measure_duration.py](../../backend/app/domain/review/rule_checks/measure_duration.py) | Check: the notes and rests of each voice must fill the measure exactly. |
| [missing_start_signatures.py](../../backend/app/domain/review/rule_checks/missing_start_signatures.py) | Check: the first measure of each part must print a time signature and a clef. |
| [part_signatures.py](../../backend/app/domain/review/rule_checks/part_signatures.py) | Check: all parts must be in the same time signature, and all sung parts in the same key. |
| [note_alignment.py](../../backend/app/domain/review/rule_checks/note_alignment.py) | Flag notes that sound together but are not printed under each other (off unless set). |
| [jump_targets.py](../../backend/app/domain/review/rule_checks/jump_targets.py) | Check: every D.C., D.S. and "To Coda" has the sign it needs. |
| [rehearsal_order.py](../../backend/app/domain/review/rule_checks/rehearsal_order.py) | Check: rehearsal marks count upwards, such as A, B, C or 1, 2, 3. |
| [page_break_signatures.py](../../backend/app/domain/review/rule_checks/page_break_signatures.py) | Check: a page must not start in a different key or clef than the previous page ended in. |
| [rule_check_layer.py](../../backend/app/domain/review/rule_checks/rule_check_layer.py) | The review layer that runs every rule check on a score. |
| [settings.py](../../backend/app/domain/review/rule_checks/settings.py) | Thresholds of the rule checks. |
| [spanner_ends.py](../../backend/app/domain/review/rule_checks/spanner_ends.py) | Check: a slur or hairpin must have both ends, and start before it ends. |
| [tie_target.py](../../backend/app/domain/review/rule_checks/tie_target.py) | Check: a tie must lead to a note of the same pitch. |
| [voice_clef.py](../../backend/app/domain/review/rule_checks/voice_clef.py) | Check: the clef must fit who sings the part; a bass clef in a soprano part is suspicious. |
| [voice_fit.py](../../backend/app/domain/review/rule_checks/voice_fit.py) | What a voice adds up to in its measure, and why it does not fill it. |

## [app/domain/score](../../backend/app/domain/score)

The score model: our own typed model of a piece of music, from `Score` down to `Note`.

| Module | What it does |
|---|---|
| [articulation.py](../../backend/app/domain/score/articulation.py) | Marks written on a single note, such as a staccato dot. |
| [directions.py](../../backend/app/domain/score/directions.py) | Marks placed in a measure: dynamics, words, rehearsal marks and clef changes. |
| [duration.py](../../backend/app/domain/score/duration.py) | Written note lengths, and their exact length as a fraction of a whole note. |
| [element_id.py](../../backend/app/domain/score/element_id.py) | Stable ids for parts, measures and events. |
| [element_provenance.py](../../backend/app/domain/score/element_provenance.py) | Find where an element of a score was read, by its element id. |
| [events.py](../../backend/app/domain/score/events.py) | The events of a voice: notes, rests and chords. |
| [instrument.py](../../backend/app/domain/score/instrument.py) | The instruments a staff or a part can be written for. |
| [instrument_ranges.py](../../backend/app/domain/score/instrument_ranges.py) | The sounding pitches each instrument can usually play. |
| [instrument_names.py](../../backend/app/domain/score/instrument_names.py) | Recognise an instrument from the name printed at a staff, in English or German. |
| [instrument_transposition.py](../../backend/app/domain/score/instrument_transposition.py) | Which transposition an instrument has in the key the sheet names, such as "Horn in F". |
| [lyrics.py](../../backend/app/domain/score/lyrics.py) | The words sung to a note: one syllable per verse. |
| [measure.py](../../backend/app/domain/score/measure.py) | Measures and the voices inside them. |
| [part_voice_types.py](../../backend/app/domain/score/part_voice_types.py) | Who sings the voice lines of a part, as far as it is known. |
| [pitch.py](../../backend/app/domain/score/pitch.py) | Pitch as step, alteration and octave, like MusicXML, so the spelling survives. |
| [provenance.py](../../backend/app/domain/score/provenance.py) | Where an element came from: its place on the page image and how sure the AI was. |
| [score.py](../../backend/app/domain/score/score.py) | The whole piece: a score made of parts, each made of measures. |
| [score_position.py](../../backend/app/domain/score/score_position.py) | A point in musical time, the same across all parts of a score. |
| [closing_bar_line.py](../../backend/app/domain/score/closing_bar_line.py) | Double and final bar lines. |
| [jumps.py](../../backend/app/domain/score/jumps.py) | D.C., D.S., Fine, segno and coda signs of a measure. |
| [repeats.py](../../backend/app/domain/score/repeats.py) | Repeat bar lines and endings of a measure. |
| [signatures.py](../../backend/app/domain/score/signatures.py) | Time signatures, key signatures and clefs, as printed on the page. |
| [source_scores.py](../../backend/app/domain/score/source_scores.py) | Mark a score as read from a part sheet, so it never gets mixed up with the full score. |
| [spanners.py](../../backend/app/domain/score/spanners.py) | Marks that reach from one element to another: slurs and hairpins. |
| [staff_position.py](../../backend/app/domain/score/staff_position.py) | Where a pitch sits on a five-line staff, and how many ledger lines it needs. |
| [transposition.py](../../backend/app/domain/score/transposition.py) | Transposing instruments: how far what is played lies from what is written. |
| [voice_type.py](../../backend/app/domain/score/voice_type.py) | Choir voice types, recognised from a part's name, and the usual sounding range of each. |

## [app/domain/score/views](../../backend/app/domain/score/views)

Views derived from a score: computed on demand, never stored, so they cannot disagree.

| Module | What it does |
|---|---|
| [clef_in_force.py](../../backend/app/domain/score/views/clef_in_force.py) | The clef in force at any offset of a measure, following clef changes. |
| [effective_signatures.py](../../backend/app/domain/score/views/effective_signatures.py) | The time signature, key signature and clefs in force at each measure of a part. |
| [playback_order.py](../../backend/app/domain/score/views/playback_order.py) | The order the measures are played in, with repeats, endings and jumps. |
| [timed_events.py](../../backend/app/domain/score/views/timed_events.py) | Every event of a part placed in time, grouped by voice line and measure. |
| [tuplet_groups.py](../../backend/app/domain/score/views/tuplet_groups.py) | Which notes of a voice belong to one tuplet. |

## [app/evaluation](../../backend/app/evaluation)

Evaluation: measure how well the AI reads sheets whose correct transcription is known.

| Module | What it does |
|---|---|
| [answer_key.py](../../backend/app/evaluation/answer_key.py) | Read an answer key, the correct transcription of a sheet made by hand in MuseScore. |
| [answer_key_marks.py](../../backend/app/evaluation/answer_key_marks.py) | Read the marks of an answer-key part. |
| [part_sheet_evaluation.py](../../backend/app/evaluation/part_sheet_evaluation.py) | Read the part sheets of an evaluation sheet and raise the issues they would raise. |
| [evaluation_report.py](../../backend/app/evaluation/evaluation_report.py) | The evaluation report: numbers per sheet and in total, as a JSON file and a printed table. |
| [evaluation_set.py](../../backend/app/evaluation/evaluation_set.py) | The evaluation set on disk: one folder per sheet, plus the folder the reports go to. |
| [reading_cost.py](../../backend/app/evaluation/reading_cost.py) | Reading time and cost per page, from the AI answers a sheet was read with. |
| [run_evaluation.py](../../backend/app/evaluation/run_evaluation.py) | Command-line evaluation run: `python -m app.evaluation.run_evaluation` from `backend/`. |
| [repeated_reads.py](../../backend/app/evaluation/repeated_reads.py) | Store several reads of one setup apart and say how much they differ. |
| [survey_evaluation.py](../../backend/app/evaluation/survey_evaluation.py) | Survey an evaluation sheet as the app does and compare it with its answer key. |
| [survey_answer_key.py](../../backend/app/evaluation/survey_answer_key.py) | Read from an answer key the title, composer and performers the survey should find. |
| [survey_report.py](../../backend/app/evaluation/survey_report.py) | The survey numbers in the evaluation report, per sheet and in total. |
| [sheet_evaluation.py](../../backend/app/evaluation/sheet_evaluation.py) | Evaluate one sheet: read it with the app's own code and compare it with its answer key. |

## [app/exporters](../../backend/app/exporters)

Exporters: turn a `Score` into files.

| Module | What it does |
|---|---|
| [element_id_check.py](../../backend/app/exporters/element_id_check.py) | Check that a written MusicXML file carries every element id exactly once. |
| [instrument_sounds.py](../../backend/app/exporters/instrument_sounds.py) | What an export says about a part's instrument: its name and its General MIDI sound. |
| [loudness.py](../../backend/app/exporters/loudness.py) | How loud a part plays at each moment, from its dynamics and hairpins. |
| [midi_settings.py](../../backend/app/exporters/midi_settings.py) | How exported MIDI files sound: their tempo and instrument. |
| [midi_tracks.py](../../backend/app/exporters/midi_tracks.py) | The tracks of an exported MIDI file: one per voice line, named after its part. |
| [music21_export.py](../../backend/app/exporters/music21_export.py) | Write a `Score` as MusicXML or MIDI with music21. |
| [music21_bar_lines.py](../../backend/app/exporters/music21_bar_lines.py) | Double and final bar lines in the export. |
| [music21_jumps.py](../../backend/app/exporters/music21_jumps.py) | D.C., D.S., Fine, segno and coda in the export. |
| [music21_overfull_bars.py](../../backend/app/exporters/music21_overfull_bars.py) | Keep music21 from moving what overfills a bar into the next bar. |
| [music21_repeats.py](../../backend/app/exporters/music21_repeats.py) | Repeat signs and ending brackets in the export. |
| [music21_tuplets.py](../../backend/app/exporters/music21_tuplets.py) | Where each tuplet bracket starts and stops in the export. |
| [music21_marks.py](../../backend/app/exporters/music21_marks.py) | The music21 objects for directions, articulations, slurs and hairpins. |
| [part_staves.py](../../backend/app/exporters/part_staves.py) | The staves of a part: how many a file needs, and which voices each one holds. |
| [pdf_export.py](../../backend/app/exporters/pdf_export.py) | PDF export: a MusicXML score engraved on A4 pages. |
| [signatures_for_export.py](../../backend/app/exporters/signatures_for_export.py) | The signatures an exported measure is written with, filling in defaults where none is printed. |
| [sounding_notes.py](../../backend/app/exporters/sounding_notes.py) | The notes of a part as they sound: concert pitch, start and length in time, ties joined. |
| [tie_marks.py](../../backend/app/exporters/tie_marks.py) | Where each tie starts and stops, as files write ties. |
| [title_credits.py](../../backend/app/exporters/title_credits.py) | The texts printed above the music on the first page: title, composer and date. |

## [app/imaging](../../backend/app/imaging)

Measuring things on page images with plain image analysis, without AI. Pure, numpy only.

| Module | What it does |
|---|---|
| [bar_crop.py](../../backend/app/imaging/bar_crop.py) | Cut one bar, across all its staves, out of a page image. |
| [bar_lines.py](../../backend/app/imaging/bar_lines.py) | Find the bar lines of a staff. |
| [braces.py](../../backend/app/imaging/braces.py) | Find the curly braces at the start of a system. |
| [ledger_lines.py](../../backend/app/imaging/ledger_lines.py) | Read the position of a note outside its staff by counting its short ledger lines. |
| [note_head_check.py](../../backend/app/imaging/note_head_check.py) | Review layer: flag notes whose head sits on another line or space than their pitch says. |
| [note_heads.py](../../backend/app/imaging/note_heads.py) | Measure where a note head sits on its staff, inside the box the AI gave for the note. |
| [page_analysis.py](../../backend/app/imaging/page_analysis.py) | A page image analyzed once for measuring: its ink and its staves. |
| [page_layout.py](../../backend/app/imaging/page_layout.py) | Group the staves of a page into systems and find their braces and bar lines. |
| [page_pixels.py](../../backend/app/imaging/page_pixels.py) | Page images as pixel arrays, and which pixels hold ink. |
| [staff_geometry.py](../../backend/app/imaging/staff_geometry.py) | Where a staff's lines run, column by column, for measuring around them. |
| [staff_ink.py](../../backend/app/imaging/staff_ink.py) | Ink between the lines of a staff: a note head on a stroke, or music in a stretch of staff. |
| [staff_lines.py](../../backend/app/imaging/staff_lines.py) | Find the five-line staves on a page image. |
| [stroke_tracing.py](../../backend/app/imaging/stroke_tracing.py) | Follow pen strokes down a window of the page, from its first to its last row. |

## [app/llm](../../backend/app/llm)

LLM access: the provider-agnostic client interface, providers, prompts and stages.

| Module | What it does |
|---|---|
| [call_provenance.py](../../backend/app/llm/call_provenance.py) | Where an AI result came from: recorded with every stored result, for every stage. |
| [client.py](../../backend/app/llm/client.py) | The provider-agnostic LLM client interface (see docs/spec/modules/transcription.md). |
| [errors.py](../../backend/app/llm/errors.py) | Errors of LLM calls and stages (see the errors table in docs/spec/modules/transcription.md). |
| [output_model.py](../../backend/app/llm/output_model.py) | What the output schemas of all AI stages share: the base model and how blank text is read. |
| [prompt_files.py](../../backend/app/llm/prompt_files.py) | Versioned prompt files (docs/conventions.md, section 6). |
| [reasoning_effort.py](../../backend/app/llm/reasoning_effort.py) | The reasoning effort of a call, as the stages read it from config and store it. |
| [sheet_budget.py](../../backend/app/llm/sheet_budget.py) | The token budget of one sheet, which stops runaway costs. |
| [stage_call.py](../../backend/app/llm/stage_call.py) | One AI call of a stage: attempts, retries, token budget and output validation. |

## [app/llm/providers](../../backend/app/llm/providers)

LLM providers: the only modules that import a vendor SDK.

| Module | What it does |
|---|---|
| [openai_provider.py](../../backend/app/llm/providers/openai_provider.py) | The OpenAI provider: the only module that imports the OpenAI SDK. |
| [unconfigured_client.py](../../backend/app/llm/providers/unconfigured_client.py) | The client the worker uses while no API key is configured. |

## [app/llm/review](../../backend/app/llm/review)

The AI call that judges the doubts of one bar.

| Module | What it does |
|---|---|
| [bar_text.py](../../backend/app/llm/review/bar_text.py) | Write one bar, its neighbours and its doubts as the text the AI reads. |
| [conversion.py](../../backend/app/llm/review/conversion.py) | Turn the AI's answer about a bar into verdicts with score edits. |
| [output_schema.py](../../backend/app/llm/review/output_schema.py) | What the AI answers about the doubts of one bar. |
| [stage.py](../../backend/app/llm/review/stage.py) | Ask the AI about the doubts of one bar. |

## [app/llm/survey](../../backend/app/llm/survey)

The sheet survey: a cheap first look at what is on the sheet, before it is read.

| Module | What it does |
|---|---|
| [output_schema.py](../../backend/app/llm/survey/output_schema.py) | What the AI returns for the sheet survey: who is on which staff, validated by Pydantic. |
| [settings.py](../../backend/app/llm/survey/settings.py) | The settings the survey stage reads, taken from `AppSettings`. |
| [stage.py](../../backend/app/llm/survey/stage.py) | The survey stage: ask a small model what is on one page, before any music is read. |
| [stored_results.py](../../backend/app/llm/survey/stored_results.py) | Conversions between the survey stage's answer and the stored `SurveyRecord`. |
| [survey_conversion.py](../../backend/app/llm/survey/survey_conversion.py) | Turn the validated AI output of the sheet survey into a `SheetSurvey`. |

## [app/llm/transcription](../../backend/app/llm/transcription)

The transcription stage: one page image in, validated AI output for that page out.

| Module | What it does |
|---|---|
| [marked_page_conversion.py](../../backend/app/llm/transcription/marked_page_conversion.py) | Turn the AI output with marks into a page. |
| [box_repair.py](../../backend/app/llm/transcription/box_repair.py) | Repairs a box with impossible corners in the AI's answer, so it does not fail the page. |
| [marked_output_schema.py](../../backend/app/llm/transcription/marked_output_schema.py) | A page of notes with its marks: schema version 7, put together from two AI answers. |
| [measure_column_layout.py](../../backend/app/llm/transcription/measure_column_layout.py) | Lay out the staves of one page in measure columns: the part every output schema shares. |
| [lyrics_conversion.py](../../backend/app/llm/transcription/lyrics_conversion.py) | Put the words of a lyrics answer on the notes of a page. |
| [lyrics_output_schema.py](../../backend/app/llm/transcription/lyrics_output_schema.py) | What the AI returns when it adds the sung words to read notes. |
| [lyrics_request.py](../../backend/app/llm/transcription/lyrics_request.py) | Build the lyrics call: prompt lyrics/v1, the language and the list of notes. |
| [lyrics_stage.py](../../backend/app/llm/transcription/lyrics_stage.py) | The lyrics call of one page, with retries and the token budget. |
| [lyrics_stored_results.py](../../backend/app/llm/transcription/lyrics_stored_results.py) | Store lyrics answers and find them again. |
| [marks_merge.py](../../backend/app/llm/transcription/marks_merge.py) | Put the marks of the second call on the notes of the first. |
| [marks_output_schema.py](../../backend/app/llm/transcription/marks_output_schema.py) | What the AI returns when it adds the marks to read notes. |
| [marks_request.py](../../backend/app/llm/transcription/marks_request.py) | Build the marks call: prompt marks/v3 and the list of notes. |
| [marks_stage.py](../../backend/app/llm/transcription/marks_stage.py) | The marks call of one page, with retries and the token budget. |
| [marks_stored_results.py](../../backend/app/llm/transcription/marks_stored_results.py) | Store marks answers and find them again. |
| [output_schema.py](../../backend/app/llm/transcription/output_schema.py) | What the AI returns for one measure: its signatures, clef, notes and rests. |
| [page_conversion.py](../../backend/app/llm/transcription/page_conversion.py) | Turn the AI's measures, notes and rests into those of the score model. |
| [page_layout_hint.py](../../backend/app/llm/transcription/page_layout_hint.py) | The layout hint: what the prompt tells the AI about the systems and staves on the page. |
| [page_request.py](../../backend/app/llm/transcription/page_request.py) | What the transcription stage needs to read one page, shared with the request builder. |
| [reading_choice_hint.py](../../backend/app/llm/transcription/reading_choice_hint.py) | The reading choice in the prompt: who is on which staff, and which staves not to read. |
| [reading_format.py](../../backend/app/llm/transcription/reading_format.py) | The two kinds of reading, notes only or with marks, as later steps take them. |
| [settings.py](../../backend/app/llm/transcription/settings.py) | The settings the transcription stage reads, taken from `AppSettings`. |
| [staff_output_schema.py](../../backend/app/llm/transcription/staff_output_schema.py) | The parts of the page schema about staves: where each stands and what is printed with it. |
| [stage.py](../../backend/app/llm/transcription/stage.py) | The transcription stage: read one page image with the AI, with retries and a token budget. |
| [stored_results.py](../../backend/app/llm/transcription/stored_results.py) | Conversions between the stage's `StoredTranscription` and the stored `TranscriptionRecord`. |
| [tuplet_conversion.py](../../backend/app/llm/transcription/tuplet_conversion.py) | Put the tuplets the AI read on the durations of a voice. |
| [short_answer_conversion.py](../../backend/app/llm/transcription/short_answer_conversion.py) | Turn an answer in the short format (one string per voice) into the page output of schema 4; unreadable events mark their measure as doubtful. |
| [short_answer_schema.py](../../backend/app/llm/transcription/short_answer_schema.py) | What the AI returns for one page in the short answer format: schema version 8. |
| [system_merge.py](../../backend/app/llm/transcription/system_merge.py) | Join the readings of a page's systems into the reading of the whole page. |
| [voiced_output_schema.py](../../backend/app/llm/transcription/voiced_output_schema.py) | What the AI returns for one page with up to two voices per staff and chords: schema version 4. |
| [voiced_page_conversion.py](../../backend/app/llm/transcription/voiced_page_conversion.py) | Turn the validated AI output with voices and chords (schema 4) into a `MultiStaffPage`. |
| [voiced_request.py](../../backend/app/llm/transcription/voiced_request.py) | Build the AI call that reads a page with two voices per staff, in the long format (prompt v4, schema 4) or the short one (prompt v6, schema 8). |
| [voiced_staff_readings.py](../../backend/app/llm/transcription/voiced_staff_readings.py) | Summarise each staff of an AI output with voices (schema 4) as a `StaffReading`. |

## [app/services](../../backend/app/services)

Use cases: orchestrate domain logic, storage and other adapters.

| Module | What it does |
|---|---|
| [export_service.py](../../backend/app/services/export_service.py) | Export use case of the API: a job's score as a MusicXML, MIDI or PDF file to download. |
| [job_ai_usage.py](../../backend/app/services/job_ai_usage.py) | Sum a job's token usage and price it with the prices from the settings. |
| [job_service.py](../../backend/app/services/job_service.py) | Job use cases of the API: create a job from an uploaded PDF, read jobs, delete a job. |
| [job_survey.py](../../backend/app/services/job_survey.py) | Load what is known about a job's sheet before its pages: its survey and reading choice. |
| [job_transcription_progress.py](../../backend/app/services/job_transcription_progress.py) | Where the worker keeps a job's reading progress: the token count and the page statuses. |
| [page_analysis_cache.py](../../backend/app/services/page_analysis_cache.py) | Keeps analyzed page images in memory, so a review state does not scan every page again. |
| [musicxml_cache.py](../../backend/app/services/musicxml_cache.py) | Keeps each job's last MusicXML in memory, shared by the review screen and the download. |
| [page_layout_finding.py](../../backend/app/services/page_layout_finding.py) | Finds the layout of a prepared page image, so the page can be read with a layout hint. |
| [page_preparation.py](../../backend/app/services/page_preparation.py) | Page preparation: turn an uploaded PDF into one grayscale page image per page. |
| [ai_solving.py](../../backend/app/services/ai_solving.py) | Let the AI settle the doubts of a new reading before the user reviews it. |
| [page_retry.py](../../backend/app/services/page_retry.py) | Page retry in the worker: read one failed page again and save the score as a new version. |
| [confirmed_part_sheets.py](../../backend/app/services/confirmed_part_sheets.py) | Load the part sheets matched to a part, with their reading. |
| [page_lyrics.py](../../backend/app/services/page_lyrics.py) | Read and keep the sung words of pages whose notes were read. |
| [page_marks.py](../../backend/app/services/page_marks.py) | Read and keep the marks of pages whose notes were read. |
| [parallel_page_reading.py](../../backend/app/services/parallel_page_reading.py) | Reading several pages of one sheet at once: who may read when, and what ends the reading. |
| [reading_choice_service.py](../../backend/app/services/reading_choice_service.py) | The confirm step's use cases: show what the sheet survey found and store the user's answer. |
| [review_check_cache.py](../../backend/app/services/review_check_cache.py) | Keeps the last check of each job in memory, so a review request does not check again. |
| [review_service.py](../../backend/app/services/review_service.py) | Review use cases of the API: review state, decisions, page retry, finishing, files. |
| [sheet_arrangement.py](../../backend/app/services/sheet_arrangement.py) | Turn the AI outputs of a sheet's pages into its score. |
| [sheet_survey.py](../../backend/app/services/sheet_survey.py) | The sheet survey service: survey one page, reusing the stored answer when there is one. |
| [sheet_survey_step.py](../../backend/app/services/sheet_survey_step.py) | The worker's survey step: a first look at a sheet before its pages are read. |
| [system_reading.py](../../backend/app/services/system_reading.py) | Join the results of a page read one system at a time. |
| [sheet_transcription.py](../../backend/app/services/sheet_transcription.py) | The transcription service: read every page of one sheet, reusing stored AI results. |
| [page_note_head_check.py](../../backend/app/services/page_note_head_check.py) | Run the note head check on page images held in memory, for the evaluation. |
| [worker.py](../../backend/app/services/worker.py) | The job worker: claims work from the database and runs the pipeline on it. |
| [part_sheet_service.py](../../backend/app/services/part_sheet_service.py) | Part sheet use cases: upload a further PDF for a job, list, match to a part and remove them. |
| [unused_files.py](../../backend/app/services/unused_files.py) | Remove the files of something just deleted that nothing else uses. |
| [upload_checks.py](../../backend/app/services/upload_checks.py) | The checks every uploaded PDF passes before it is stored. |
| [part_sheet_reading.py](../../backend/app/services/part_sheet_reading.py) | Read a part sheet in the worker: the same pipeline as for the score, into a score of its own. |
| [part_sheet_checking.py](../../backend/app/services/part_sheet_checking.py) | Check a matched part sheet against the score in the worker: the AI judges what differs. |

## [app/storage](../../backend/app/storage)

Repositories that load and save: the database and the file store.

| Module | What it does |
|---|---|
| [ai_usage_repository.py](../../backend/app/storage/ai_usage_repository.py) | Stores the tokens each job's AI calls used, one row per job and model. |
| [database.py](../../backend/app/storage/database.py) | Database engine, sessions and schema migrations. |
| [ai_resolution_repository.py](../../backend/app/storage/ai_resolution_repository.py) | Save and load what the AI settled of a review. |
| [file_store.py](../../backend/app/storage/file_store.py) | Content-addressed file store for uploaded PDFs and rendered page images. |
| [job_deletion.py](../../backend/app/storage/job_deletion.py) | Delete a job's rows and find out which of its files no other job still uses. |
| [job_repository.py](../../backend/app/storage/job_repository.py) | Load and save jobs in the `jobs` table. |
| [page_repository.py](../../backend/app/storage/page_repository.py) | Load and save the pages of jobs in the `pages` table. |
| [part_sheet_repository.py](../../backend/app/storage/part_sheet_repository.py) | Load and save the part sheets of jobs, their page images and what was read from them. |
| [reading_choice_repository.py](../../backend/app/storage/reading_choice_repository.py) | Save and load the confirmed reading choice of a job in the `reading_choices` table. |
| [review_decision_repository.py](../../backend/app/storage/review_decision_repository.py) | Save and list the review decisions of a job in the `review_decisions` table. |
| [score_version_repository.py](../../backend/app/storage/score_version_repository.py) | Load and save the versions of a job's score in the `score_versions` table. |
| [stored_page_layout.py](../../backend/app/storage/stored_page_layout.py) | The layout of a page as it is stored in the database: Pydantic models and conversions. |
| [stored_part_assignment.py](../../backend/app/storage/stored_part_assignment.py) | The part assignment of a sheet as it is stored with its job: Pydantic models and conversions. |
| [stored_reading_choice.py](../../backend/app/storage/stored_reading_choice.py) | A reading choice as it is stored for its job: Pydantic models and conversions. |
| [stored_score.py](../../backend/app/storage/stored_score.py) | The score as it is stored in the database: the Pydantic models of its JSON. |
| [stored_score_conversion.py](../../backend/app/storage/stored_score_conversion.py) | Conversions between the domain `Score` and the `StoredScore` that is saved as JSON. |
| [stored_score_edit.py](../../backend/app/storage/stored_score_edit.py) | Accepted score edits as they are stored with a review decision, and the conversions. |
| [stored_survey_repository.py](../../backend/app/storage/stored_survey_repository.py) | Find and save stored sheet surveys in the `stored_surveys` table. |
| [stored_transcription_repository.py](../../backend/app/storage/stored_transcription_repository.py) | Find and save stored AI transcriptions in the `stored_transcriptions` table. |
| [tables.py](../../backend/app/storage/tables.py) | SQLAlchemy table models. |

## Frontend

See [Frontend](frontend.md).

| Folder | What it holds |
|---|---|
| [src/api](../../frontend/src/api) | typed calls to the backend |
| [src/components](../../frontend/src/components) | shared buttons, notices, header and progress bar |
| [src/features/jobs](../../frontend/src/features/jobs) | upload form and job list |
| [src/features/confirm](../../frontend/src/features/confirm) | the confirm step before reading |
| [src/features/review](../../frontend/src/features/review) | the review screen |
| [src/features/export](../../frontend/src/features/export) | download links |
| [src/styles](../../frontend/src/styles) | design tokens and base styles |
