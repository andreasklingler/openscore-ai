# Module index

[Back to the overview](README.md)

Every backend module with the first line of its own description. Tests in
`backend/tests/unit` follow the same folders.

Which folder may use which is listed in the import-linter contracts in
[pyproject.toml](../../backend/pyproject.toml); the structure rules
are in [the conventions](../conventions.md), section 2.

## [app](../../backend/app)

OpenScore AI backend.

| Module | What it does |
|---|---|
| [main.py](../../backend/app/main.py) | FastAPI application entry point. |
| [openapi_schema_export.py](../../backend/app/openapi_schema_export.py) | Write the API's OpenAPI schema to a file: `python -m app.openapi_schema_export <path>`. |
| [worker_main.py](../../backend/app/worker_main.py) | Entry point of the job worker process: `python -m app.worker_main` from `backend/`. |

## [app/api](../../backend/app/api)

HTTP layer: routers, request and response schemas, error responses.

## [app/api/review](../../backend/app/api/review)

Routes of the review: its state, the notes and the changes of them.

| Module | What it does |
|---|---|
| [reading_models.py](../../backend/app/api/review/reading_models.py) | What a note, a rest or the signs of a bar say, as the API takes and gives it. |
| [chord_notes.py](../../backend/app/api/review/chord_notes.py) | Add a note to a chord. |
| [history.py](../../backend/app/api/review/history.py) | The route of the score's history: who changed which bar. |
| [notes.py](../../backend/app/api/review/notes.py) | Routes for single notes: where each is on the pages, and the user's correction of one. |
| [bar_signs.py](../../backend/app/api/review/bar_signs.py) | Sets what holds for a whole bar: repeat signs, time and key signature. |
| [note_marks.py](../../backend/app/api/review/note_marks.py) | Takes back the user's last change, marks mistakes of the sheet and sets syllables, articulations, dynamics, words, slurs and hairpins. |
| [undone_notes.py](../../backend/app/api/review/undone_notes.py) | What an undo answers with: what was taken back, to redo it from. |
| [review.py](../../backend/app/api/review/review.py) | Review routes: review state, decisions, page retry, page images and MusicXML. |
| [checks.py](../../backend/app/api/review/checks.py) | The routes of the checks the user starts on selected bars, and of their proposals. |
| [writer.py](../../backend/app/api/review/writer.py) | The routes of whose handwriting a piece is in. |

## [app/api/uploads](../../backend/app/api/uploads)

Routes of uploads: jobs, their confirm step, part sheets and downloads.

| Module | What it does |
|---|---|
| [export.py](../../backend/app/api/uploads/export.py) | Export route: a job's score as a MusicXML, MIDI or PDF file to download. |
| [jobs.py](../../backend/app/api/uploads/jobs.py) | Job routes: upload a PDF, list jobs, read one job with its page statuses, delete a job. |
| [library.py](../../backend/app/api/uploads/library.py) | Library routes: list the pieces, and change what a piece is called and tagged. |
| [part_sheets.py](../../backend/app/api/uploads/part_sheets.py) | Part sheet routes: upload further scans for a job, list, match and remove them. |
| [playback.py](../../backend/app/api/uploads/playback.py) | Playback route: what a job's score sounds like, for listening in the browser. |
| [scan_placement.py](../../backend/app/api/uploads/scan_placement.py) | Routes that put an added scan into the score and take it out again. |
| [reading_choice.py](../../backend/app/api/uploads/reading_choice.py) | Confirm step routes: what the sheet survey found, and the user's answer to it. |
| [voice_sheets.py](../../backend/app/api/uploads/voice_sheets.py) | Voice sheet routes: a job's voices, and their sheets to look at or download. |

## [app/api/shared](../../backend/app/api/shared)

What every route answers with: errors and media types.

| Module | What it does |
|---|---|
| [error_responses.py](../../backend/app/api/shared/error_responses.py) | The JSON error shape of the API and the exception handlers that produce it. |
| [media_types.py](../../backend/app/api/shared/media_types.py) | Media types of the files the API sends. |
| [unexpected_error_middleware.py](../../backend/app/api/shared/unexpected_error_middleware.py) | Answers unexpected exceptions with 500 `internal_error` without leaking their text to logs. |

## [app/core](../../backend/app/core)

Cross-cutting building blocks: configuration and logging setup.

| Module | What it does |
|---|---|
| [config.py](../../backend/app/core/config.py) | Application configuration, read from environment variables and an optional `.env` file. |
| [logging_setup.py](../../backend/app/core/logging_setup.py) | Logging setup for the API and the worker. |

## [app/domain](../../backend/app/domain)

Pure domain models and business rules. Imports nothing from the other layers.

## [app/domain/assembly](../../backend/app/domain/assembly)

Building the score from the read pages.

| Module | What it does |
|---|---|
| [measure_columns.py](../../backend/app/domain/assembly/measure_columns.py) | Measure columns of a page with several staves, and the empty measures that fill their gaps. |
| [part_assembly.py](../../backend/app/domain/assembly/part_assembly.py) | Page assembly: join the measures one part has on each page into one `Part`. |
| [part_measures.py](../../backend/app/domain/assembly/part_measures.py) | One measure of a part, built from the staves of a system that show it, or as a rest. |
| [part_staff_voices.py](../../backend/app/domain/assembly/part_staff_voices.py) | What a part takes from one read staff: its voices, slur and hairpin ends and directions. |
| [score_metadata.py](../../backend/app/domain/assembly/score_metadata.py) | The title, composer and date of a sheet, taken from the pages that print them. Pure, no I/O. |
| [spanner_pairing.py](../../backend/app/domain/assembly/spanner_pairing.py) | Pair the written ends of slurs and hairpins into the spanners of one part. |
| [split_bars.py](../../backend/app/domain/assembly/split_bars.py) | Join a bar that is written over two lines of a part into one measure. |
| [voice_assembly.py](../../backend/app/domain/assembly/voice_assembly.py) | Assembly of voices into parts: build the v3 score from staves that hold several voices. |

## [app/domain/comparison](../../backend/app/domain/comparison)

Comparing a transcribed score with its answer key, for the evaluation.

| Module | What it does |
|---|---|
| [compared_score.py](../../backend/app/domain/comparison/compared_score.py) | A score reduced to what is compared with an answer key: parts, voice lines and events. |
| [event_counts.py](../../backend/app/domain/comparison/event_counts.py) | The numbers of a comparison: how many events were right, per part and in total. |
| [flagged_elements.py](../../backend/app/domain/comparison/flagged_elements.py) | Find the elements of a score that review issues point at, for the flag score. |
| [flags.py](../../backend/app/domain/comparison/flags.py) | Counts of how well the review flags the wrong notes of a reading (the flag score). |
| [mark_comparison.py](../../backend/app/domain/comparison/mark_comparison.py) | Compare the marks of a transcribed part with those of its answer key. |
| [part_mapping_comparison.py](../../backend/app/domain/comparison/part_mapping_comparison.py) | Check, system by system, that the AI gave each staff to the right part. |
| [score_comparison.py](../../backend/app/domain/comparison/score_comparison.py) | Compare a transcribed score with its answer key, for the evaluation of the AI reader. |
| [sequence_alignment.py](../../backend/app/domain/comparison/sequence_alignment.py) | Align two sequences with an edit distance, for comparing a transcription with its answer key. |
| [singer_lines.py](../../backend/app/domain/comparison/singer_lines.py) | Give each singer of a shared staff a line of their own, before two scores are compared. |
| [survey_comparison.py](../../backend/app/domain/comparison/survey_comparison.py) | Compare what the sheet survey found with what the answer key says is on the sheet. |

## [app/domain/history](../../backend/app/domain/history)

The history of a score: who changed which bar, and what it said before and after.

| Module | What it does |
|---|---|
| [bar_changes.py](../../backend/app/domain/history/bar_changes.py) | Which bars of which voices differ between two scores. |
| [entries.py](../../backend/app/domain/history/entries.py) | The changes of a job's score, newest first, made from its saved versions. |

## [app/domain/jobs](../../backend/app/domain/jobs)

Uploads, jobs and what is stored: score versions, paid AI answers, usage and exports.

| Module | What it does |
|---|---|
| [ai_usage.py](../../backend/app/domain/jobs/ai_usage.py) | What the AI calls of a job used, per model, and what that costs. |
| [content_hash.py](../../backend/app/domain/jobs/content_hash.py) | Content hashes: the SHA-256 of a file's bytes, used as its name and as a cache key. |
| [export_files.py](../../backend/app/domain/jobs/export_files.py) | The file formats a job can be downloaded in, and the names of those files. |
| [job.py](../../backend/app/domain/jobs/job.py) | Jobs and their pages: the states they go through and what is stored about them. |
| [part_sheet.py](../../backend/app/domain/jobs/part_sheet.py) | Part sheets: further PDFs of a job, each one singer's or instrument's music. |
| [playback.py](../../backend/app/domain/jobs/playback.py) | What a score sounds like: its notes in time, voice line by voice line, and the bars played. |
| [score_versions.py](../../backend/app/domain/jobs/score_versions.py) | Versions of a job's score: every change, such as a fix or an added scan, saves a new one. |
| [stored_surveys.py](../../backend/app/domain/jobs/stored_surveys.py) | Stored sheet surveys: every paid survey answer is kept, so it is never paid for twice. |
| [stored_transcriptions.py](../../backend/app/domain/jobs/stored_transcriptions.py) | Stored AI transcriptions: every paid page reading is kept, so it is never paid for twice. |
| [uploads.py](../../backend/app/domain/jobs/uploads.py) | Errors for uploaded files that cannot become a job. |
| [writer.py](../../backend/app/domain/jobs/writer.py) | Whose handwriting a piece is in. |

## [app/domain/learning](../../backend/app/domain/learning)

| Module | What it does |
|---|---|
| [habit_descriptions.py](../../backend/app/domain/learning/habit_descriptions.py) | A writer's habit in words. |
| [misreads.py](../../backend/app/domain/learning/misreads.py) | Which misreadings of one writer the user keeps correcting. |

## [app/domain/library](../../backend/app/domain/library)

What the library shows about a piece.

| Module | What it does |
|---|---|
| [piece.py](../../backend/app/domain/library/piece.py) | A piece as the library shows it: what its score says, and what the user changed or added. |
| [score_summary.py](../../backend/app/domain/library/score_summary.py) | Sum up a score for the library: title, composer, first words, voices and instruments. |

## [app/domain/library](../../backend/app/domain/library)

What the library shows about a piece.

| Module | What it does |
|---|---|
| [labelled_score.py](../../backend/app/domain/library/labelled_score.py) | The score under the title and composer the user gave the piece in the library. |
| [piece.py](../../backend/app/domain/library/piece.py) | A piece as the library shows it: what its score says, and what the user changed or added. |
| [score_summary.py](../../backend/app/domain/library/score_summary.py) | Sum up a score for the library: title, composer, first words, voices and instruments. |

## [app/domain/part_sheets](../../backend/app/domain/part_sheets)

Part sheets as a second source: which part a sheet is, and where it disagrees.

## [app/domain/part_sheets/comparing](../../backend/app/domain/part_sheets/comparing)

Finding where a part sheet and the score differ: matching the part and lining up bars.

| Module | What it does |
|---|---|
| [bar_alignment.py](../../backend/app/domain/part_sheets/comparing/bar_alignment.py) | Line up the bars of a part sheet with the bars of its part of the score. |
| [comparison.py](../../backend/app/domain/part_sheets/comparing/comparison.py) | Compare a part sheet with its part of the score, bar by bar and note by note. |
| [disagreements.py](../../backend/app/domain/part_sheets/comparing/disagreements.py) | One place where the score and a part sheet do not say the same. |
| [event_content.py](../../backend/app/domain/part_sheets/comparing/event_content.py) | What a note, rest or chord says, without id and place, so two sources can be compared. |
| [gap_alignment.py](../../backend/app/domain/part_sheets/comparing/gap_alignment.py) | Align two sequences and keep what has no counterpart, e.g. a missed note or bar. |
| [matching.py](../../backend/app/domain/part_sheets/comparing/matching.py) | Suggest which part of the score a part sheet is; the user confirms it. |

## [app/domain/part_sheets/reviewing](../../backend/app/domain/part_sheets/reviewing)

Turning the differences into review issues and fixes.

| Module | What it does |
|---|---|
| [bar_places.py](../../backend/app/domain/part_sheets/reviewing/bar_places.py) | Find the whole bar of a part sheet around the place an issue points at. |
| [fix_safety.py](../../backend/app/domain/part_sheets/reviewing/fix_safety.py) | Whether a fix from a part sheet leaves bars that can still be written out. |
| [issue_builder.py](../../backend/app/domain/part_sheets/reviewing/issue_builder.py) | Word one difference between the score and a part sheet as a review issue with its fixes. |
| [line_grouping.py](../../backend/app/domain/part_sheets/reviewing/line_grouping.py) | One issue for a whole line where a part sheet and the score differ all the way through. |
| [review_layer.py](../../backend/app/domain/part_sheets/reviewing/review_layer.py) | The review layer that turns differences between score and part sheets into issues. |
| [words.py](../../backend/app/domain/part_sheets/reviewing/words.py) | Check the words of the score against the part sheets, bar by bar. |

## [app/domain/parts](../../backend/app/domain/parts)

Which staff belongs to which part: staff readings, mapping and voice assignment.

## [app/domain/parts/assignment](../../backend/app/domain/parts/assignment)

Deciding which parts the lines become, from the reading, the survey and the user.

| Module | What it does |
|---|---|
| [first_system.py](../../backend/app/domain/parts/assignment/first_system.py) | Match what is known per staff of the sheet's first system to the parts read from them. |
| [part_assignment_extension.py](../../backend/app/domain/parts/assignment/part_assignment_extension.py) | Extend the part assignment of a sheet by the staves of a page that was read again. |
| [part_naming.py](../../backend/app/domain/parts/assignment/part_naming.py) | Tell parts of one name apart by a number. |
| [part_plans.py](../../backend/app/domain/parts/assignment/part_plans.py) | Plan the parts that the score lines become and which voice of each staff goes into them. |
| [reading_choice_application.py](../../backend/app/domain/parts/assignment/reading_choice_application.py) | Decide whether the user's confirmed reading choice is sent to the AI with a page. |
| [sheet_description.py](../../backend/app/domain/parts/assignment/sheet_description.py) | What is said to be on a sheet, and how that names and splits its parts. |
| [voice_assignment.py](../../backend/app/domain/parts/assignment/voice_assignment.py) | Decide which parts the score lines become, and which voice of each staff goes where. |

## [app/domain/parts/mapping](../../backend/app/domain/parts/mapping)

Which staves of which system continue which line of the score.

| Module | What it does |
|---|---|
| [staff_mapping.py](../../backend/app/domain/parts/mapping/staff_mapping.py) | Map the staves of every system to the lines of the score. |
| [system_placement.py](../../backend/app/domain/parts/mapping/system_placement.py) | Find which lines of the score the staves of one system continue, by their scores. |

## [app/domain/parts/model](../../backend/app/domain/parts/model)

What is known about parts: identity, assignment, printed labels and what a staff shows.

| Module | What it does |
|---|---|
| [part_assignment.py](../../backend/app/domain/parts/model/part_assignment.py) | Part assignment: which part or parts each staff of the sheet belongs to. |
| [part_identity.py](../../backend/app/domain/parts/model/part_identity.py) | A part's id, name and what plays or sings it, as part assignment decides it. |
| [part_labels.py](../../backend/app/domain/parts/model/part_labels.py) | Read the part name printed at a staff's start: which singers it names. |
| [staff_readings.py](../../backend/app/domain/parts/model/staff_readings.py) | What one read staff tells about the parts on it, the input of mapping staves to parts. |

## [app/domain/placement](../../backend/app/domain/placement)

Where a newly read scan belongs in the score of a piece, and adding it there.

| Module | What it does |
|---|---|
| [bar_tokens.py](../../backend/app/domain/placement/bar_tokens.py) | What the bars of a part sound like, as far as finding them again needs it. |
| [part_mapping.py](../../backend/app/domain/placement/part_mapping.py) | Which part of the score each part of a scan is. |
| [suggestion.py](../../backend/app/domain/placement/suggestion.py) | Suggest what each page of a newly read scan is, and which bars it covers. |
| [bar_columns.py](../../backend/app/domain/placement/bar_columns.py) | A score seen bar by bar, one column per bar across the parts. |
| [new_bars.py](../../backend/app/domain/placement/new_bars.py) | Turn a scan's bars into bars of the score, with new ids and page numbers. |
| [merging.py](../../backend/app/domain/placement/merging.py) | Add a scan's pages where the user confirmed them; corrected voices stay. |
| [removal.py](../../backend/app/domain/placement/removal.py) | Take a merged scan out again, keeping what changed since. |

## [app/domain/proposals](../../backend/app/domain/proposals)

Checks the user starts on selected bars, and what they propose.

| Module | What it does |
|---|---|
| [proposal.py](../../backend/app/domain/proposals/proposal.py) | A change the AI proposes to one bar of one voice, which the user accepts or rejects. |
| [selection.py](../../backend/app/domain/proposals/selection.py) | Which bars a check or comparison of the user's selection is about. |

## [app/domain/review](../../backend/app/domain/review)

Review: issues found in a score, the fixes they suggest and the user's decisions.

## [app/domain/review/ai_solving](../../backend/app/domain/review/ai_solving)

The AI settles the doubts of a review, and leaves what it is unsure of to the user.

| Module | What it does |
|---|---|
| [applying.py](../../backend/app/domain/review/ai_solving/applying.py) | Apply the stored AI resolutions to a score and to its review issues. |
| [bar_lengths.py](../../backend/app/domain/review/ai_solving/bar_lengths.py) | Tell whether a change makes a bar fit its time signature less well than before. |
| [choosing.py](../../backend/app/domain/review/ai_solving/choosing.py) | Decide which judged doubts the app settles and which few stay cases for the user. |
| [doubts.py](../../backend/app/domain/review/ai_solving/doubts.py) | Collect what to ask the AI: the open review issues and harmony findings, bar by bar. |
| [measured.py](../../backend/app/domain/review/ai_solving/measured.py) | Hold the AI's answers about a pitch against the note head measured on the page. |
| [proof.py](../../backend/app/domain/review/ai_solving/proof.py) | Whether a change the AI wants to make after a harmony finding is proven. |
| [resolutions.py](../../backend/app/domain/review/ai_solving/resolutions.py) | A doubt put to the AI, its verdict and what becomes of it. |
| [second_round.py](../../backend/app/domain/review/ai_solving/second_round.py) | Check changed bars again: a change can make a note clash that did not before. |

## [app/domain/review/comparisons](../../backend/app/domain/review/comparisons)

Compare passages that should be the same, to catch notes read one step off.

| Module | What it does |
|---|---|
| [passages.py](../../backend/app/domain/review/comparisons/passages.py) | Find the passages that two voices sing alike, and the passages that are repeated. |
| [twin_check.py](../../backend/app/domain/review/comparisons/twin_check.py) | Doubt the notes that differ from their twin passage by one step. |

## [app/domain/review/corrections](../../backend/app/domain/review/corrections)

What the app and the user change in a score, and the issues the app adds or drops.

## [app/domain/review/corrections/automatic](../../backend/app/domain/review/corrections/automatic)

What the app corrects by itself.

| Module | What it does |
|---|---|
| [automatic_corrections.py](../../backend/app/domain/review/corrections/automatic/automatic_corrections.py) | Every correction the app makes on a stored score, in one place. |
| [confirmed_doubts.py](../../backend/app/domain/review/corrections/automatic/confirmed_doubts.py) | Drop doubts about a pitch that other parts play or sing at the same moment. |
| [missing_pages.py](../../backend/app/domain/review/corrections/automatic/missing_pages.py) | Which pages a part's bars miss, telling them apart from pages of an added scan. |
| [page_issues.py](../../backend/app/domain/review/corrections/automatic/page_issues.py) | Issues about a whole page, added by the review service after every check run. |
| [page_key_slip.py](../../backend/app/domain/review/corrections/automatic/page_key_slip.py) | Correct a key signature that was read wrong at the start of a page. |
| [pre_correction.py](../../backend/app/domain/review/corrections/automatic/pre_correction.py) | Correct the bars that cannot be right before the user reviews the score. |

## [app/domain/review/corrections/user](../../backend/app/domain/review/corrections/user)

The user's own changes.

| Module | What it does |
|---|---|
| [annotation_changes.py](../../backend/app/domain/review/corrections/user/annotation_changes.py) | The user's changes of what stands under or over a note: its syllable and its articulations. |
| [correction_undo.py](../../backend/app/domain/review/corrections/user/correction_undo.py) | Takes back the user's own last correction of a note. |
| [redo_information.py](../../backend/app/domain/review/corrections/user/redo_information.py) | What an undo took back, so that it can be made again. |
| [key_change.py](../../backend/app/domain/review/corrections/user/key_change.py) | A new key signature and the notes that follow it. |
| [bar_change.py](../../backend/app/domain/review/corrections/user/bar_change.py) | Adding and removing a bar. |
| [ai_edits.py](../../backend/app/domain/review/corrections/user/ai_edits.py) | The AI's changes a correction of the user saves with it. |
| [put_back.py](../../backend/app/domain/review/corrections/user/put_back.py) | Puts one bar of one voice back to what it was before a change, as a correction of the user. |
| [sign_undo.py](../../backend/app/domain/review/corrections/user/sign_undo.py) | Set back the signs beside the notes that the undone correction changed. |
| [undo_basics.py](../../backend/app/domain/review/corrections/user/undo_basics.py) | What every part of an undo works with. |
| [user_correction.py](../../backend/app/domain/review/corrections/user/user_correction.py) | The user's own correction of one note or rest, stored like an accepted fix. |

## [app/domain/review/handling](../../backend/app/domain/review/handling)

Deciding on issues: checking a decision, applying its fix and replaying it.

| Module | What it does |
|---|---|
| [note_edits.py](../../backend/app/domain/review/handling/note_edits.py) | The edits one change of the user to a note or rest stands for. |
| [dropped_spanners.py](../../backend/app/domain/review/handling/dropped_spanners.py) | Brings back the slurs and hairpins that went with a restored note. |
| [apply_fix.py](../../backend/app/domain/review/handling/apply_fix.py) | Apply a suggested fix to a score, giving a new score. |
| [deciding.py](../../backend/app/domain/review/handling/deciding.py) | Rules for deciding on one open issue: which issue it is, and whether the decision fits it. |
| [element_changes.py](../../backend/app/domain/review/handling/element_changes.py) | Build the changed note or rest of an edit; the old one stays as it was. |
| [earlier_issues.py](../../backend/app/domain/review/handling/earlier_issues.py) | Which issues of an earlier check can still be shown after the score changed. |
| [issue_place.py](../../backend/app/domain/review/handling/issue_place.py) | Name the part and voice an issue is about, for the issue list: "Alto" or "S/A voice 2". |
| [replay.py](../../backend/app/domain/review/handling/replay.py) | Replaying accepted fixes on a score assembled again after a page retry. |
| [score_replacement.py](../../backend/app/domain/review/handling/score_replacement.py) | Build a new score with one event or measure replaced or removed. |
| [sign_changes.py](../../backend/app/domain/review/handling/sign_changes.py) | Apply an edit of a sign that stands beside the notes: a dynamic, slur or hairpin. |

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
| [note_lines.py](../../backend/app/domain/review/harmony/note_lines.py) | Every note of a score as it sounds: concert pitch, start, end and its neighbours in its line. |
| [pitches.py](../../backend/app/domain/review/harmony/pitches.py) | Small questions about pitches that the harmony checks share. |
| [repeated_figures.py](../../backend/app/domain/review/harmony/repeated_figures.py) | Find the one note by which a bar differs from a repetition of it in the same line. |
| [single_notes.py](../../backend/app/domain/review/harmony/single_notes.py) | Find notes that are doubtful for their own key or line: a lone accidental or a wild leap. |

## [app/domain/review/model](../../backend/app/domain/review/model)

What a review consists of: issues, their ids and order, edits and decisions.

## [app/domain/review/model/edits](../../backend/app/domain/review/model/edits)

The single changes a suggested fix is made of.

| Module | What it does |
|---|---|
| [bar_edit_types.py](../../backend/app/domain/review/model/edits/bar_edit_types.py) | Edits of what a bar prints, and of a whole voice of it. |
| [note_edit_types.py](../../backend/app/domain/review/model/edits/note_edit_types.py) | Edits of notes and rests. |
| [score_edit.py](../../backend/app/domain/review/model/edits/score_edit.py) | The `ScoreEdit` union of every edit, and which voice each changes. |
| [sign_edit_types.py](../../backend/app/domain/review/model/edits/sign_edit_types.py) | Edits of the signs under, over and beside notes. |

## [app/domain/review/model/issues](../../backend/app/domain/review/model/issues)

Review issues, their ids and order, and the layers that raise them.

| Module | What it does |
|---|---|
| [duration_issue_target.py](../../backend/app/domain/review/model/issues/duration_issue_target.py) | Which voice of which bar a measure duration issue is about, read from its issue id. |
| [issue_id.py](../../backend/app/domain/review/model/issues/issue_id.py) | Stable ids for review issues. |
| [issue_order.py](../../backend/app/domain/review/model/issues/issue_order.py) | The open issues of a review, in the order the review screen shows them. |
| [review_issue.py](../../backend/app/domain/review/model/issues/review_issue.py) | Review issues: doubtful places in a score, each with what the user can do about it. |
| [review_layer.py](../../backend/app/domain/review/model/issues/review_layer.py) | The protocol every review layer implements: rule checks now, AI review layers later. |

## [app/domain/review/model/records](../../backend/app/domain/review/model/records)

Decisions, and what comes of them.

| Module | What it does |
|---|---|
| [corrected_score.py](../../backend/app/domain/review/model/records/corrected_score.py) | A score with automatic corrections, and the list entries that let the user undo them. |
| [decisions.py](../../backend/app/domain/review/model/records/decisions.py) | The user's decision on one review issue. |
| [recorded_decisions.py](../../backend/app/domain/review/model/records/recorded_decisions.py) | Stored review decisions: what the user decided on which issue, on which score version. |
| [undone_changes.py](../../backend/app/domain/review/model/records/undone_changes.py) | What an undo took back, to redo it from. |

## [app/domain/review/rule_checks](../../backend/app/domain/review/rule_checks)

Rule checks: deterministic checks that find doubtful places in a score.

## [app/domain/review/rule_checks/basics](../../backend/app/domain/review/rule_checks/basics)

What every rule check builds on: its context, its settings and its wording.

| Module | What it does |
|---|---|
| [check_context.py](../../backend/app/domain/review/rule_checks/basics/check_context.py) | What every rule check reads: the score, the settings, the failed pages and the views per part. |
| [descriptions.py](../../backend/app/domain/review/rule_checks/basics/descriptions.py) | Short English descriptions of pitches, durations, readings and signs, for issue messages. |
| [settings.py](../../backend/app/domain/review/rule_checks/basics/settings.py) | Thresholds of the rule checks. The review service builds them from the app config. |

## [app/domain/review/rule_checks/layer](../../backend/app/domain/review/rule_checks/layer)

The review layer that runs every rule check.

| Module | What it does |
|---|---|
| [rule_check_layer.py](../../backend/app/domain/review/rule_checks/layer/rule_check_layer.py) | The review layer that runs every rule check on a score. |

## [app/domain/review/rule_checks/marks](../../backend/app/domain/review/rule_checks/marks)

Checks of the words and marks beside the notes.

| Module | What it does |
|---|---|
| [broken_words.py](../../backend/app/domain/review/rule_checks/marks/broken_words.py) | Check: the syllables of a word must follow each other. |
| [odd_dynamic.py](../../backend/app/domain/review/rule_checks/marks/odd_dynamic.py) | Check: where several parts print a dynamic at the same time, one alone should not differ. |
| [slurred_syllable.py](../../backend/app/domain/review/rule_checks/marks/slurred_syllable.py) | Check: a slur holds one syllable, so no new one should start inside it. |
| [sung_notes.py](../../backend/app/domain/review/rule_checks/marks/sung_notes.py) | The notes of a voice line in the order they are sung. |

## [app/domain/review/rule_checks/pitch](../../backend/app/domain/review/rule_checks/pitch)

Checks of single notes: range, clef, ties, voice crossings and low confidence.

| Module | What it does |
|---|---|
| [crossing_voices.py](../../backend/app/domain/review/rule_checks/pitch/crossing_voices.py) | Check: two voices of one staff that cross for longer than a beat are suspicious. |
| [extreme_pitch.py](../../backend/app/domain/review/rule_checks/pitch/extreme_pitch.py) | Check: notes far off the staff, or outside their voice's or instrument's range, are suspicious. |
| [low_confidence.py](../../backend/app/domain/review/rule_checks/pitch/low_confidence.py) | Check: notes, rests and measures the AI was unsure about. |
| [note_alignment.py](../../backend/app/domain/review/rule_checks/pitch/note_alignment.py) | Check: notes that sound together on the staves of a system are printed under each other. |
| [tie_target.py](../../backend/app/domain/review/rule_checks/pitch/tie_target.py) | Check: a tie must lead to a note of the same pitch. |
| [voice_clef.py](../../backend/app/domain/review/rule_checks/pitch/voice_clef.py) | Check: the clef must fit who sings the part; a bass clef in a soprano part is suspicious. |

## [app/domain/review/rule_checks/rhythm](../../backend/app/domain/review/rule_checks/rhythm)

Checks that bars add up: durations, their fixes and the bar count.

| Module | What it does |
|---|---|
| [duration_fixes.py](../../backend/app/domain/review/rule_checks/rhythm/duration_fixes.py) | Ways to make a voice fill its measure, ranked from the most to the least likely. |
| [fix_candidates.py](../../backend/app/domain/review/rule_checks/rhythm/fix_candidates.py) | What every way to fix a voice's length is built from: the voice, a candidate and its content. |
| [fix_exemptions.py](../../backend/app/domain/review/rule_checks/rhythm/fix_exemptions.py) | Which voices that do not fill their measure may well be right as they are. |
| [length_fixes.py](../../backend/app/domain/review/rule_checks/rhythm/length_fixes.py) | Fixes that change which events a voice holds: add a rest, remove a rest or cut its end. |
| [measure_count.py](../../backend/app/domain/review/rule_checks/rhythm/measure_count.py) | Check: a part must have as many bars in a system as the page image shows bar lines for. |
| [measure_duration.py](../../backend/app/domain/review/rule_checks/rhythm/measure_duration.py) | Check: the notes and rests of each voice must fill the measure exactly. |
| [voice_fit.py](../../backend/app/domain/review/rule_checks/rhythm/voice_fit.py) | What a voice adds up to in its measure, and why it does not fill it. |

## [app/domain/review/rule_checks/structure](../../backend/app/domain/review/rule_checks/structure)

Checks of the piece's layout: signatures, jumps, rehearsal marks and spanners.

| Module | What it does |
|---|---|
| [jump_targets.py](../../backend/app/domain/review/rule_checks/structure/jump_targets.py) | Check: every D.C., D.S. and "To Coda" has the sign it needs. |
| [missing_start_signatures.py](../../backend/app/domain/review/rule_checks/structure/missing_start_signatures.py) | Check: the first measure of each part must print a time signature and a clef. |
| [page_break_signatures.py](../../backend/app/domain/review/rule_checks/structure/page_break_signatures.py) | Check: a page must not start in a different key or clef than the previous page ended in. |
| [part_signatures.py](../../backend/app/domain/review/rule_checks/structure/part_signatures.py) | Check: all parts must be in the same time signature, and all sung parts in the same key. |
| [rehearsal_order.py](../../backend/app/domain/review/rule_checks/structure/rehearsal_order.py) | Check: rehearsal marks count upwards, such as A, B, C or 1, 2, 3. |
| [spanner_ends.py](../../backend/app/domain/review/rule_checks/structure/spanner_ends.py) | Check: a slur or hairpin must have both ends, and start before it ends. |

## [app/domain/score](../../backend/app/domain/score)

The score model: our own typed model of a piece of music, from `Score` down to `Note`.

## [app/domain/score/derived](../../backend/app/domain/score/derived)

Scores made from the stored score for printing and playing, such as a sheet per voice.

| Module | What it does |
|---|---|
| [calm_turns.py](../../backend/app/domain/score/derived/calm_turns.py) | Where a player has a free hand to turn the page. |
| [instrument_part.py](../../backend/app/domain/score/derived/instrument_part.py) | One part written for another instrument: it sounds the same, with that instrument's notes. |
| [long_rests.py](../../backend/app/domain/score/derived/long_rests.py) | Runs of rest bars that a voice sheet prints as one bar with their number. |
| [moved_part.py](../../backend/app/domain/score/derived/moved_part.py) | A part with every note and key signature moved by one interval. |
| [range_warnings.py](../../backend/app/domain/score/derived/range_warnings.py) | Whether a voice or instrument can still sing or play its notes. |
| [tempo_words.py](../../backend/app/domain/score/derived/tempo_words.py) | Which words over the music set the speed, and so concern every player. |
| [transposed_score.py](../../backend/app/domain/score/derived/transposed_score.py) | The whole piece, moved up or down. |
| [voice_sheet_score.py](../../backend/app/domain/score/derived/voice_sheet_score.py) | The score of one voice sheet: the chosen parts, with the signs that concern everyone. |

## [app/domain/score/basics](../../backend/app/domain/score/basics)

The smallest musical values: pitch, duration, signatures, ids and where they were read.

| Module | What it does |
|---|---|
| [duration.py](../../backend/app/domain/score/basics/duration.py) | Written note lengths, and their exact length as a fraction of a whole note. |
| [element_id.py](../../backend/app/domain/score/basics/element_id.py) | Stable ids for parts, measures and events. |
| [instrument.py](../../backend/app/domain/score/basics/instrument.py) | The instruments a staff or a part can be written for. |
| [pitch.py](../../backend/app/domain/score/basics/pitch.py) | Pitch as step, alteration and octave, like MusicXML, so the spelling survives. |
| [provenance.py](../../backend/app/domain/score/basics/provenance.py) | Where an element came from: its place on the page image and how sure the AI was. |
| [score_position.py](../../backend/app/domain/score/basics/score_position.py) | A point in musical time, the same across all parts of a score. |
| [signatures.py](../../backend/app/domain/score/basics/signatures.py) | Time signatures, key signatures and clefs, as printed on the page. |

## [app/domain/score/instruments](../../backend/app/domain/score/instruments)

Who sings or plays a part: instruments, voice types, ranges and transposition.

| Module | What it does |
|---|---|
| [instrument_names.py](../../backend/app/domain/score/instruments/instrument_names.py) | Recognise an instrument from the name printed at a staff, in English or German. |
| [instrument_ranges.py](../../backend/app/domain/score/instruments/instrument_ranges.py) | The sounding pitches each instrument can usually play. |
| [instrument_transposition.py](../../backend/app/domain/score/instruments/instrument_transposition.py) | Which transposition an instrument has in the key the sheet names, such as "Horn in F". |
| [staff_position.py](../../backend/app/domain/score/instruments/staff_position.py) | Where a pitch sits on a five-line staff, and how many ledger lines it needs. |
| [transposition.py](../../backend/app/domain/score/instruments/transposition.py) | Transposing instruments: how far what is played lies from what is written. |
| [voice_type.py](../../backend/app/domain/score/instruments/voice_type.py) | Choir voice types, recognised from a part's name, and the usual sounding range of each. |

## [app/domain/score/marks](../../backend/app/domain/score/marks)

Marks written on or around notes: articulations, directions, slurs, repeats, jumps.

| Module | What it does |
|---|---|
| [articulation.py](../../backend/app/domain/score/marks/articulation.py) | Marks written on a single note, such as a staccato dot. |
| [closing_bar_line.py](../../backend/app/domain/score/marks/closing_bar_line.py) | The kind of bar line that closes a measure, where it is not an ordinary single line. |
| [directions.py](../../backend/app/domain/score/marks/directions.py) | Marks that stand at a place in a measure instead of on a note: dynamics, words and more. |
| [jumps.py](../../backend/app/domain/score/marks/jumps.py) | Signs and instructions that make the music jump: D.C., D.S., Fine, segno and coda. |
| [lyrics.py](../../backend/app/domain/score/marks/lyrics.py) | The words sung to a note: one syllable per verse. |
| [repeats.py](../../backend/app/domain/score/marks/repeats.py) | Repeat bar lines and endings of a measure. |
| [spanners.py](../../backend/app/domain/score/marks/spanners.py) | Marks that reach from one element to another: slurs and hairpins. |

## [app/domain/score/model](../../backend/app/domain/score/model)

The score itself: a score of parts, measures and events, built from the basics and marks.

| Module | What it does |
|---|---|
| [element_provenance.py](../../backend/app/domain/score/model/element_provenance.py) | Find where an element of a score was read, by its element id. |
| [events.py](../../backend/app/domain/score/model/events.py) | The events of a voice: notes, rests and chords. |
| [measure.py](../../backend/app/domain/score/model/measure.py) | Measures and the voices inside them. |
| [key_repitch.py](../../backend/app/domain/score/model/key_repitch.py) | The notes of a bar read in one key, as they are in another. |
| [bar_structure.py](../../backend/app/domain/score/model/bar_structure.py) | A bar added to or taken out of every part. |
| [note_texts.py](../../backend/app/domain/score/model/note_texts.py) | What the notes and rests of a voice say, without how sure the reading was. |
| [part_voice_types.py](../../backend/app/domain/score/model/part_voice_types.py) | Who sings the voice lines of a part, as far as it is known. |
| [score.py](../../backend/app/domain/score/model/score.py) | The whole piece: a score made of parts, each made of measures. |
| [source_scores.py](../../backend/app/domain/score/model/source_scores.py) | Mark a score as read from a part sheet, so it never gets mixed up with the full score. |

## [app/domain/score/views](../../backend/app/domain/score/views)

Views derived from a score: computed on demand, never stored, so they cannot disagree.

| Module | What it does |
|---|---|
| [tie_chains.py](../../backend/app/domain/score/views/tie_chains.py) | Which notes a tie joins. |
| [clef_in_force.py](../../backend/app/domain/score/views/clef_in_force.py) | The clef at a time within a measure, after the clef changes inside it. |
| [direction_places.py](../../backend/app/domain/score/views/direction_places.py) | Where a direction of a note stands: at the note's time, on its staff. |
| [effective_signatures.py](../../backend/app/domain/score/views/effective_signatures.py) | The time signature, key signature and clefs in force at each measure of a part. |
| [note_places.py](../../backend/app/domain/score/views/note_places.py) | Where each note and rest of a score is on the pages of the uploaded sheet. |
| [playback_order.py](../../backend/app/domain/score/views/playback_order.py) | The order in which the measures are played, with repeats, endings and jumps taken. |
| [spanners_at.py](../../backend/app/domain/score/views/spanners_at.py) | The slurs and hairpins that start at a note or rest; a chord counts as one place. |
| [staff_numbers.py](../../backend/app/domain/score/views/staff_numbers.py) | Which staves a part is written on. |
| [timed_events.py](../../backend/app/domain/score/views/timed_events.py) | Every event of a part placed in time, grouped by voice line and measure. |
| [tuplet_groups.py](../../backend/app/domain/score/views/tuplet_groups.py) | Which notes of a voice belong to one tuplet. |

## [app/domain/shared](../../backend/app/domain/shared)

What every domain folder shares: error types and invariant checks.

| Module | What it does |
|---|---|
| [errors.py](../../backend/app/domain/shared/errors.py) | Error types that the domain and services raise and the API reports to the user. |
| [validation.py](../../backend/app/domain/shared/validation.py) | Invariant checks shared by the domain dataclasses. |

## [app/domain/sheet](../../backend/app/domain/sheet)

A sheet and its pages: images, layout, survey, reading choice and pages as read.

| Module | What it does |
|---|---|
| [layout.py](../../backend/app/domain/sheet/layout.py) | The layout of a page: its systems, their staves and braces, and the bar lines of each staff. |
| [page_images.py](../../backend/app/domain/sheet/page_images.py) | Page images: one prepared image per PDF page, the input of transcription and review. |
| [pages.py](../../backend/app/domain/sheet/pages.py) | One page after transcription: the level between the AI output and the assembled `Score`. |
| [reading_choice.py](../../backend/app/domain/sheet/reading_choice.py) | What the user confirmed about a sheet before it is read: its staves, metadata and lyrics. |
| [sheet_survey.py](../../backend/app/domain/sheet/sheet_survey.py) | The sheet survey: what is on a sheet, found with a first look before the music is read. |
| [staff_layout_choice.py](../../backend/app/domain/sheet/staff_layout_choice.py) | What the user chose for the staves of a sheet: split or joint, keyboard parts, skipped. |
| [system_selection.py](../../backend/app/domain/sheet/system_selection.py) | Which systems of a page are asked for in one call, when a page is read system by system. |

## [app/evaluation](../../backend/app/evaluation)

Evaluation: measure how well the AI reads sheets whose correct transcription is known.

## [app/evaluation/answers](../../backend/app/evaluation/answers)

The evaluation set on disk and reading its answer keys.

| Module | What it does |
|---|---|
| [answer_key.py](../../backend/app/evaluation/answers/answer_key.py) | Read an answer key, the correct transcription of a sheet made by hand in MuseScore. |
| [answer_key_marks.py](../../backend/app/evaluation/answers/answer_key_marks.py) | Read the marks of an answer-key part for `app.domain.comparison.mark_comparison`, with music21. |
| [evaluation_set.py](../../backend/app/evaluation/answers/evaluation_set.py) | The evaluation set on disk: one folder per sheet, plus the folder the reports go to. |
| [survey_answer_key.py](../../backend/app/evaluation/answers/survey_answer_key.py) | Read from a MusicXML answer key what the sheet survey should find on the sheet. |

## [app/evaluation/command](../../backend/app/evaluation/command)

The command line entry point of an evaluation run.

| Module | What it does |
|---|---|
| [run_evaluation.py](../../backend/app/evaluation/command/run_evaluation.py) | Command-line evaluation run: `python -m app.evaluation.command.run_evaluation` from `backend/`. |

## [app/evaluation/reports](../../backend/app/evaluation/reports)

Adding up the results of runs into a report.

| Module | What it does |
|---|---|
| [evaluation_report.py](../../backend/app/evaluation/reports/evaluation_report.py) | The evaluation report: numbers per sheet and in total, as a JSON file and a printed table. |
| [repeated_reads.py](../../backend/app/evaluation/reports/repeated_reads.py) | Several reads of the same setup: where each read is stored and how much the reads differ. |
| [report_models.py](../../backend/app/evaluation/reports/report_models.py) | The shape of the evaluation report, as it is written to its JSON file. |
| [report_table.py](../../backend/app/evaluation/reports/report_table.py) | The evaluation report as the table printed on the command line. |
| [survey_report.py](../../backend/app/evaluation/reports/survey_report.py) | The survey's part of the evaluation report: per sheet, in total and as a line of text. |

## [app/evaluation/runs](../../backend/app/evaluation/runs)

Running one evaluation step on one sheet and measuring it.

| Module | What it does |
|---|---|
| [part_sheet_evaluation.py](../../backend/app/evaluation/runs/part_sheet_evaluation.py) | Read the part sheets of an evaluation sheet and raise the review issues they would raise. |
| [reading_cost.py](../../backend/app/evaluation/runs/reading_cost.py) | Reading time and cost per page, from the AI answers a sheet was read with. |
| [sheet_evaluation.py](../../backend/app/evaluation/runs/sheet_evaluation.py) | Evaluate one sheet: read it with the app's own code and compare it with its answer key. |
| [survey_evaluation.py](../../backend/app/evaluation/runs/survey_evaluation.py) | Survey one evaluation sheet with the app's survey service and compare it with its key. |

## [app/exporters](../../backend/app/exporters)

Exporters: turn a `Score` into files.

## [app/exporters/musicxml](../../backend/app/exporters/musicxml)

Writing a score as a MusicXML or MIDI file.

| Module | What it does |
|---|---|
| [element_id_check.py](../../backend/app/exporters/musicxml/element_id_check.py) | Check that a written MusicXML file carries every element id exactly once. |
| [multiple_rests.py](../../backend/app/exporters/musicxml/multiple_rests.py) | Print runs of rest bars as one bar with their number. |
| [music21_export.py](../../backend/app/exporters/musicxml/music21_export.py) | Write a `Score` as MusicXML or MIDI with music21. |
| [music21_notes.py](../../backend/app/exporters/musicxml/music21_notes.py) | The music21 objects of one part: its measures, notes, rests and chords. |
| [part_rewrite.py](../../backend/app/exporters/musicxml/part_rewrite.py) | Write a changed score into the MusicXML file of an earlier version, part by part. |
| [part_staves.py](../../backend/app/exporters/musicxml/part_staves.py) | The staves of a part: how many a file needs, and which voices each one holds. |
| [title_credits.py](../../backend/app/exporters/musicxml/title_credits.py) | The texts printed above the music on the first page: title, composer and date. |

## [app/exporters/notation](../../backend/app/exporters/notation)

The music21 objects for marks, repeats, jumps, bar lines, tuplets and overfull bars.

| Module | What it does |
|---|---|
| [music21_bar_lines.py](../../backend/app/exporters/notation/music21_bar_lines.py) | Double and final bar lines in the MusicXML export. |
| [music21_jumps.py](../../backend/app/exporters/notation/music21_jumps.py) | D.C., D.S., Fine, segno and coda in the MusicXML export. |
| [music21_marks.py](../../backend/app/exporters/notation/music21_marks.py) | The music21 objects for marks: directions, articulations, slurs and hairpins. |
| [music21_overfull_bars.py](../../backend/app/exporters/notation/music21_overfull_bars.py) | Keep music21 from moving what overfills a bar into the next bar. |
| [music21_repeats.py](../../backend/app/exporters/notation/music21_repeats.py) | Repeat signs and ending brackets in the MusicXML export. |
| [music21_tuplets.py](../../backend/app/exporters/notation/music21_tuplets.py) | Tell music21 where each tuplet starts and stops, so it draws one bracket per group. |

## [app/exporters/pdf](../../backend/app/exporters/pdf)

Engraving a score as a PDF.

| Module | What it does |
|---|---|
| [page_turns.py](../../backend/app/exporters/pdf/page_turns.py) | Choose where the pages of an engraved score break, so that a page can be turned at a rest. |
| [pdf_export.py](../../backend/app/exporters/pdf/pdf_export.py) | PDF export: a MusicXML score engraved on A4 pages. |

## [app/exporters/sound](../../backend/app/exporters/sound)

How a score sounds: MIDI tracks, note timing and loudness.

| Module | What it does |
|---|---|
| [instrument_sounds.py](../../backend/app/exporters/sound/instrument_sounds.py) | What an export says about a part's instrument: its name and its General MIDI sound. |
| [loudness.py](../../backend/app/exporters/sound/loudness.py) | How loud a part plays at each moment, from its dynamics and hairpins, as MIDI velocities. |
| [midi_settings.py](../../backend/app/exporters/sound/midi_settings.py) | How exported MIDI files sound: their tempo and instrument. |
| [midi_tracks.py](../../backend/app/exporters/sound/midi_tracks.py) | The tracks of an exported MIDI file: one per voice line, named after its part. |
| [playback.py](../../backend/app/exporters/sound/playback.py) | The piece as the app plays it, by the same rules as the MIDI export. |
| [signatures_for_export.py](../../backend/app/exporters/sound/signatures_for_export.py) | The signatures an exported measure is written with, filling in defaults where none is printed. |
| [sounding_notes.py](../../backend/app/exporters/sound/sounding_notes.py) | The notes of a part as they sound: concert pitch, start and length in time, ties joined. |
| [tie_marks.py](../../backend/app/exporters/sound/tie_marks.py) | Where each tie starts and stops, as files write ties. |

## [app/imaging](../../backend/app/imaging)

Measuring things on page images with plain image analysis, without AI. Pure, numpy only.

## [app/imaging/layout](../../backend/app/imaging/layout)

Finding systems, braces and bar lines on a page.

| Module | What it does |
|---|---|
| [bar_lines.py](../../backend/app/imaging/layout/bar_lines.py) | Find the bar lines of a staff. |
| [braces.py](../../backend/app/imaging/layout/braces.py) | Find the curly braces at the start of a system. |
| [page_layout.py](../../backend/app/imaging/layout/page_layout.py) | Group the staves of a page into systems and find their braces and bar lines. |

## [app/imaging/notes](../../backend/app/imaging/notes)

Measuring single notes and bars: note heads, ledger lines and crops.

| Module | What it does |
|---|---|
| [bar_crop.py](../../backend/app/imaging/notes/bar_crop.py) | Cut one bar, across all its staves, out of a page image. |
| [ledger_heads.py](../../backend/app/imaging/notes/ledger_heads.py) | Find the note head near a box: by the stems around it and the blobs of ink. |
| [ledger_lines.py](../../backend/app/imaging/notes/ledger_lines.py) | Read the position of a note outside its staff by counting its short ledger lines. |
| [ledger_window.py](../../backend/app/imaging/notes/ledger_window.py) | The piece of a page looked at around one note, and the bands of ink in it. |
| [note_head_check.py](../../backend/app/imaging/notes/note_head_check.py) | Review layer: flag notes whose head sits on another line or space than their pitch says. |
| [note_heads.py](../../backend/app/imaging/notes/note_heads.py) | Measure where a note head sits on its staff, inside the box the AI gave for the note. |
| [writer_habit_check.py](../../backend/app/imaging/notes/writer_habit_check.py) | Review layer: show the notes a writer is often misread on, if their head cannot be measured. |

## [app/imaging/pixels](../../backend/app/imaging/pixels)

The page as pixels: ink, staff lines and pen strokes.

| Module | What it does |
|---|---|
| [page_analysis.py](../../backend/app/imaging/pixels/page_analysis.py) | A page image analyzed once for measuring: its ink and its staves. |
| [page_pixels.py](../../backend/app/imaging/pixels/page_pixels.py) | Page images as pixel arrays, and which pixels hold ink. |
| [staff_geometry.py](../../backend/app/imaging/pixels/staff_geometry.py) | Where a staff's lines run, column by column, for measuring around them. |
| [staff_ink.py](../../backend/app/imaging/pixels/staff_ink.py) | Ink between the lines of a staff: a note head on a stroke, or music in a stretch of staff. |
| [staff_lines.py](../../backend/app/imaging/pixels/staff_lines.py) | Find the five-line staves on a page image. |
| [stroke_tracing.py](../../backend/app/imaging/pixels/stroke_tracing.py) | Follow pen strokes down a window of the page, from its first to its last row. |

## [app/llm](../../backend/app/llm)

LLM access: the provider-agnostic client interface, providers, prompts and stages.

## [app/llm/calls](../../backend/app/llm/calls)

How an AI call is made: the client interface, retries, budget, prompts and provenance.

| Module | What it does |
|---|---|
| [call_provenance.py](../../backend/app/llm/calls/call_provenance.py) | Where an AI result came from: recorded with every stored result, for every stage. |
| [client.py](../../backend/app/llm/calls/client.py) | The provider-agnostic LLM client interface (see docs/spec/modules/transcription.md). |
| [errors.py](../../backend/app/llm/calls/errors.py) | Errors of LLM calls and stages (see the errors table in docs/spec/modules/transcription.md). |
| [output_model.py](../../backend/app/llm/calls/output_model.py) | What the output schemas of all AI stages share: the base model and how blank text is read. |
| [prompt_files.py](../../backend/app/llm/calls/prompt_files.py) | Versioned prompt files (docs/conventions.md, section 6). |
| [reasoning_effort.py](../../backend/app/llm/calls/reasoning_effort.py) | The reasoning effort of a call, as the stages read it from config and store it. |
| [short_answer_parts.py](../../backend/app/llm/calls/short_answer_parts.py) | The parts of a short answer: reading them one by one and judging how many were understood. |
| [sheet_budget.py](../../backend/app/llm/calls/sheet_budget.py) | The token budget of one sheet, which stops runaway costs. |
| [stage_call.py](../../backend/app/llm/calls/stage_call.py) | One AI call of a stage: attempts, retries, token budget and output validation. |

## [app/llm/providers](../../backend/app/llm/providers)

LLM providers: the only modules that import a vendor SDK.

| Module | What it does |
|---|---|
| [openai_answers.py](../../backend/app/llm/providers/openai_answers.py) | What OpenAI answers, in our own terms: errors, finished responses and delayed ones. |
| [openai_provider.py](../../backend/app/llm/providers/openai_provider.py) | The OpenAI provider: with openai_answers.py, the only modules that import the OpenAI SDK. |
| [unconfigured_client.py](../../backend/app/llm/providers/unconfigured_client.py) | The client the worker uses while no API key is configured. |

## [app/llm/review](../../backend/app/llm/review)

The AI call that judges the doubts of one bar.

| Module | What it does |
|---|---|
| [bar_text.py](../../backend/app/llm/review/bar_text.py) | Write one bar, its neighbours and its doubts as the text the AI reads. |
| [conversion.py](../../backend/app/llm/review/conversion.py) | Turn the AI's answer about a bar into verdicts with score edits. |
| [output_schema.py](../../backend/app/llm/review/output_schema.py) | What the AI answers about the doubts of one bar. |
| [stage.py](../../backend/app/llm/review/stage.py) | The review stage: ask the AI about the doubts of one bar. |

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

## [app/llm/transcription/conversion](../../backend/app/llm/transcription/conversion)

Turning a validated AI answer into measures, notes and staff readings.

| Module | What it does |
|---|---|
| [box_repair.py](../../backend/app/llm/transcription/conversion/box_repair.py) | Make a slightly wrong box from the AI usable, so it does not cost a whole page. |
| [marked_page_conversion.py](../../backend/app/llm/transcription/conversion/marked_page_conversion.py) | Turn the AI output with marks (schema 7) into a `MultiStaffPage`. |
| [measure_column_layout.py](../../backend/app/llm/transcription/conversion/measure_column_layout.py) | Lay out the staves of one page in measure columns: the part every output schema shares. |
| [page_conversion.py](../../backend/app/llm/transcription/conversion/page_conversion.py) | Turn the AI's measures, notes and rests into those of the score model. |
| [reading_format.py](../../backend/app/llm/transcription/conversion/reading_format.py) | The two kinds of page reading: the notes alone, or the notes with their marks. |
| [short_answer_conversion.py](../../backend/app/llm/transcription/conversion/short_answer_conversion.py) | Turn an answer in the short format into the page output the rest of the app reads. |
| [system_merge.py](../../backend/app/llm/transcription/conversion/system_merge.py) | Join the readings of a page's systems into the reading of the whole page. Pure. |
| [tuplet_conversion.py](../../backend/app/llm/transcription/conversion/tuplet_conversion.py) | Put the tuplets the AI read on the durations of a voice's events. Pure, without I/O. |
| [voiced_page_conversion.py](../../backend/app/llm/transcription/conversion/voiced_page_conversion.py) | Turn the validated AI output with voices and chords (schema 4) into a `MultiStaffPage`. |
| [voiced_staff_readings.py](../../backend/app/llm/transcription/conversion/voiced_staff_readings.py) | Summarise each staff of an AI output with voices (schema 4) as a `StaffReading`. |

## [app/llm/transcription/lyrics](../../backend/app/llm/transcription/lyrics)

The call that adds the sung words to notes that were already read.

| Module | What it does |
|---|---|
| [lyrics_conversion.py](../../backend/app/llm/transcription/lyrics/lyrics_conversion.py) | Put the words of a lyrics answer on the notes of a converted page. |
| [lyrics_output_schema.py](../../backend/app/llm/transcription/lyrics/lyrics_output_schema.py) | What the AI returns when it adds the sung words to notes that were already read. |
| [lyrics_request.py](../../backend/app/llm/transcription/lyrics/lyrics_request.py) | Build the AI call that adds the sung words to a page's notes. |
| [lyrics_stage.py](../../backend/app/llm/transcription/lyrics/lyrics_stage.py) | The lyrics stage: ask the AI for the sung words of a page whose notes were already read. |
| [lyrics_stored_results.py](../../backend/app/llm/transcription/lyrics/lyrics_stored_results.py) | Store lyrics answers and find them again. |
| [short_lyrics_conversion.py](../../backend/app/llm/transcription/lyrics/short_lyrics_conversion.py) | Turn a lyrics answer in the short format into the lyrics of schema 1. |
| [short_lyrics_schema.py](../../backend/app/llm/transcription/lyrics/short_lyrics_schema.py) | What the AI returns for the sung words in the short answer format: lyrics schema 2. |

## [app/llm/transcription/marks](../../backend/app/llm/transcription/marks)

The second call that adds marks to notes that were already read.

| Module | What it does |
|---|---|
| [marks_merge.py](../../backend/app/llm/transcription/marks/marks_merge.py) | Put the marks of the second call on the notes of the first, as one `MarkedPageOutput`. |
| [marks_output_schema.py](../../backend/app/llm/transcription/marks/marks_output_schema.py) | What the AI returns when it adds the marks to notes that were already read. |
| [marks_request.py](../../backend/app/llm/transcription/marks/marks_request.py) | Build the AI call that adds the marks to a page's notes. |
| [marks_stage.py](../../backend/app/llm/transcription/marks/marks_stage.py) | The marks stage: ask the AI for the marks on a page whose notes were already read. |
| [marks_stored_results.py](../../backend/app/llm/transcription/marks/marks_stored_results.py) | Store marks answers and find them again. |
| [short_marks_conversion.py](../../backend/app/llm/transcription/marks/short_marks_conversion.py) | Turn a marks answer in the short format into the marks of schema 3. |
| [short_marks_schema.py](../../backend/app/llm/transcription/marks/short_marks_schema.py) | What the AI returns for the marks of a page in the short answer format: marks schema 4. |

## [app/llm/transcription/notes](../../backend/app/llm/transcription/notes)

The notes call, which reads one page image, and the page request the later calls share.

| Module | What it does |
|---|---|
| [page_layout_hint.py](../../backend/app/llm/transcription/notes/page_layout_hint.py) | The layout hint: what the prompt tells the AI about the systems and staves on the page. |
| [page_request.py](../../backend/app/llm/transcription/notes/page_request.py) | What the transcription stage needs to read one page, shared with the request builder. |
| [reading_choice_hint.py](../../backend/app/llm/transcription/notes/reading_choice_hint.py) | The reading choice in the prompt: who is on which staff, and which staves not to read. |
| [settings.py](../../backend/app/llm/transcription/notes/settings.py) | The settings the transcription stage reads, taken from `AppSettings`. |
| [stage.py](../../backend/app/llm/transcription/notes/stage.py) | The transcription stage: read one page image with the AI, with retries and a token budget. |
| [stored_results.py](../../backend/app/llm/transcription/notes/stored_results.py) | Conversions between the stage's `StoredTranscription` and the stored `TranscriptionRecord`. |
| [voiced_request.py](../../backend/app/llm/transcription/notes/voiced_request.py) | Build the AI call that reads a page with two voices per staff. |

## [app/llm/transcription/schemas](../../backend/app/llm/transcription/schemas)

The JSON shapes the AI answers with when it reads a page.

| Module | What it does |
|---|---|
| [marked_output_schema.py](../../backend/app/llm/transcription/schemas/marked_output_schema.py) | A page of notes with its marks: schema version 7. |
| [output_schema.py](../../backend/app/llm/transcription/schemas/output_schema.py) | What the AI returns for one measure: its signatures, clef, notes and rests. |
| [short_answer_schema.py](../../backend/app/llm/transcription/schemas/short_answer_schema.py) | What the AI returns for one page in the short answer format: schema version 8. |
| [staff_output_schema.py](../../backend/app/llm/transcription/schemas/staff_output_schema.py) | The parts of the page schema about staves: where each stands and what is printed with it. |
| [voiced_output_schema.py](../../backend/app/llm/transcription/schemas/voiced_output_schema.py) | What the AI returns for one page with up to two voices per staff and chords: schema version 4. |

## [app/services](../../backend/app/services)

Use cases: orchestrate domain logic, storage and other adapters.

## [app/services/checking](../../backend/app/services/checking)

The checks of a score: what they read, their settings, running them and keeping results.

| Module | What it does |
|---|---|
| [background_checks.py](../../backend/app/services/checking/background_checks.py) | Answer within a second: a check that takes longer finishes behind, the earlier one is shown. |
| [check_settings.py](../../backend/app/services/checking/check_settings.py) | The thresholds and switches of the checks, taken from the app config. |
| [page_analysis_cache.py](../../backend/app/services/checking/page_analysis_cache.py) | Keeps analyzed page images in memory, so a review state does not scan every page again. |
| [review_check_cache.py](../../backend/app/services/checking/review_check_cache.py) | Keeps the last check of each job in memory, so a review request does not check again. |
| [score_checks.py](../../backend/app/services/checking/score_checks.py) | Run every check on one score version and put the issues in review order. |

## [app/services/common](../../backend/app/services/common)

Steps several use cases share: upload checks, page images, stored files and MusicXML.

| Module | What it does |
|---|---|
| [confirmed_part_sheets.py](../../backend/app/services/common/confirmed_part_sheets.py) | Load the part sheets the user matched to a part, with what was read from them. |
| [image_uploads.py](../../backend/app/services/common/image_uploads.py) | Turn an uploaded photo or picture of a page into a PDF. |
| [musicxml_cache.py](../../backend/app/services/common/musicxml_cache.py) | Keeps each job's last MusicXML in memory, because writing a long score takes seconds. |
| [page_preparation.py](../../backend/app/services/common/page_preparation.py) | Page preparation: turn an uploaded PDF into one grayscale page image per page. |
| [unused_files.py](../../backend/app/services/common/unused_files.py) | Remove the files of something just deleted that nothing else uses. |
| [upload_checks.py](../../backend/app/services/common/upload_checks.py) | The checks every uploaded PDF passes before it is stored: a job's sheet or a part sheet. |

## [app/services/export](../../backend/app/services/export)

Downloading a job's score as a file.

| Module | What it does |
|---|---|
| [export_service.py](../../backend/app/services/export/export_service.py) | Export use case of the API: a job's score as a MusicXML, MIDI or PDF file to download. |
| [voice_sheet_service.py](../../backend/app/services/export/voice_sheet_service.py) | The voice sheet use case of the API: list a job's voices and print their sheets. |
| [voice_sheets.py](../../backend/app/services/export/voice_sheets.py) | A sheet for every singer or player: which parts go on which sheet, and each sheet's PDF. |

## [app/services/jobs](../../backend/app/services/jobs)

Creating, listing and deleting jobs, and what their AI calls cost.

| Module | What it does |
|---|---|
| [job_ai_usage.py](../../backend/app/services/jobs/job_ai_usage.py) | Sum a job's token usage and price it with the prices from the settings. |
| [job_service.py](../../backend/app/services/jobs/job_service.py) | Job use cases of the API: create a job from an uploaded PDF, read jobs, delete a job. |

## [app/services/library](../../backend/app/services/library)

The library of pieces.

| Module | What it does |
|---|---|
| [library_service.py](../../backend/app/services/library/library_service.py) | The library: every piece with what it can be found by, and the user's changes to that. |

## [app/services/part_sheets](../../backend/app/services/part_sheets)

Part sheets: upload, read and check them against the score.

| Module | What it does |
|---|---|
| [part_sheet_checking.py](../../backend/app/services/part_sheets/part_sheet_checking.py) | Check a matched part sheet against the score in the worker: the AI judges what differs. |
| [part_sheet_reading.py](../../backend/app/services/part_sheets/part_sheet_reading.py) | Read a part sheet in the worker: the same pipeline as for the score, into a score of its own. |
| [part_sheet_service.py](../../backend/app/services/part_sheets/part_sheet_service.py) | Part sheet use cases of the API: upload further scans for a job, list, match and remove them. |
| [scan_placement.py](../../backend/app/services/part_sheets/scan_placement.py) | Suggest where an added scan goes, add it to the score and take it out again. |

## [app/services/reading](../../backend/app/services/reading)

Reading the pages of a sheet and arranging them into its score.

## [app/services/reading/arrangement](../../backend/app/services/reading/arrangement)

What comes of the read pages: the score they make and the progress of the job.

| Module | What it does |
|---|---|
| [job_transcription_progress.py](../../backend/app/services/reading/arrangement/job_transcription_progress.py) | Where the worker keeps a job's reading progress: the token count and the page statuses. |
| [sheet_arrangement.py](../../backend/app/services/reading/arrangement/sheet_arrangement.py) | Turn the AI outputs of a sheet's pages into its score. |

## [app/services/reading/pages](../../backend/app/services/reading/pages)

Single steps on one page: its layout, marks, lyrics, systems and reading several at once.

| Module | What it does |
|---|---|
| [page_layout_finding.py](../../backend/app/services/reading/pages/page_layout_finding.py) | Finds the layout of a prepared page image, so the page can be read with a layout hint. |
| [page_lyrics.py](../../backend/app/services/reading/pages/page_lyrics.py) | Read and keep the sung words of pages whose notes were already read. |
| [page_marks.py](../../backend/app/services/reading/pages/page_marks.py) | Read and keep the marks of pages whose notes were already read. |
| [parallel_page_reading.py](../../backend/app/services/reading/pages/parallel_page_reading.py) | Reading several pages of one sheet at once: who may read when, and what ends the reading. |
| [system_reading.py](../../backend/app/services/reading/pages/system_reading.py) | Join the results of a page read one system at a time. |

## [app/services/reading/transcription](../../backend/app/services/reading/transcription)

The transcription service: read every page of a sheet, reusing stored AI results.

| Module | What it does |
|---|---|
| [page_note_head_check.py](../../backend/app/services/reading/transcription/page_note_head_check.py) | Run the note head check on page images that are already in memory. |
| [page_notes.py](../../backend/app/services/reading/transcription/page_notes.py) | Read the notes of one page, from a stored answer or with the AI. |
| [page_to_read.py](../../backend/app/services/reading/transcription/page_to_read.py) | One page on its way through the transcription: what reading it needs and what came out. |
| [sheet_transcription.py](../../backend/app/services/reading/transcription/sheet_transcription.py) | The transcription service: read every page of one sheet, reusing stored AI results. |
| [stored_page_results.py](../../backend/app/services/reading/transcription/stored_page_results.py) | The stored AI results of pages: finding them, joining them and keeping new ones. |
| [transcription_types.py](../../backend/app/services/reading/transcription/transcription_types.py) | What the transcription service is asked for and what it answers. |

## [app/services/review](../../backend/app/services/review)

The review of a score: its state, decisions and the AI that settles doubts.

| Module | What it does |
|---|---|
| [ai_solving.py](../../backend/app/services/review/ai_solving.py) | Let the AI settle doubts bar by bar: of a new reading, or of a part sheet matched later. |
| [measured_answers.py](../../backend/app/services/review/measured_answers.py) | Measure the note heads of the pages and hold the AI's answers against them. |
| [note_corrections.py](../../backend/app/services/review/note_corrections.py) | Saves a correction of the user as the next score version. |
| [score_history.py](../../backend/app/services/review/score_history.py) | Reads the latest changes of a job's score. |
| [review_service.py](../../backend/app/services/review/review_service.py) | Review use cases of the API: review state, decisions, page retry, files. |
| [proposal_review.py](../../backend/app/services/review/proposal_review.py) | List, accept and reject what the checks of a job proposed. |
| [bars_to_judge.py](../../backend/app/services/review/bars_to_judge.py) | Which selected bars a check or a comparison with a part sheet puts to the AI. |
| [selection_checks.py](../../backend/app/services/review/selection_checks.py) | Check or compare the bars the user selected: the AI judges them and proposes changes. |
| [writer_habits.py](../../backend/app/services/review/writer_habits.py) | Work out a writer's habits from what the user corrected in the writer's other pieces. |

## [app/services/survey](../../backend/app/services/survey)

The first look at a sheet and the user's confirmation of what is on it.

| Module | What it does |
|---|---|
| [job_survey.py](../../backend/app/services/survey/job_survey.py) | Load what is known about a job's sheet before its pages: its survey and reading choice. |
| [reading_choice_service.py](../../backend/app/services/survey/reading_choice_service.py) | The confirm step's use cases: show what the sheet survey found and store the user's answer. |
| [sheet_survey.py](../../backend/app/services/survey/sheet_survey.py) | The sheet survey service: survey one page, reusing the stored answer when there is one. |
| [sheet_survey_step.py](../../backend/app/services/survey/sheet_survey_step.py) | The worker's survey step: a first look at a sheet before its pages are read. |

## [app/services/worker](../../backend/app/services/worker)

The background job worker and the page retry it runs.

| Module | What it does |
|---|---|
| [page_retry.py](../../backend/app/services/worker/page_retry.py) | Page retry in the worker: read one failed page again and save the score as a new version. |
| [worker.py](../../backend/app/services/worker/worker.py) | The job worker: claims work from the database and runs the pipeline on it. |

## [app/storage](../../backend/app/storage)

Repositories that load and save: the database and the file store.

## [app/storage/engine](../../backend/app/storage/engine)

The database, its tables, the file store and what deleting a job removes.

| Module | What it does |
|---|---|
| [database.py](../../backend/app/storage/engine/database.py) | Database engine, sessions and schema migrations. |
| [file_store.py](../../backend/app/storage/engine/file_store.py) | Content-addressed file store for uploaded PDFs and rendered page images. |
| [job_deletion.py](../../backend/app/storage/engine/job_deletion.py) | Delete a job's rows and find out which of its files no other job still uses. |
| [tables.py](../../backend/app/storage/engine/tables.py) | SQLAlchemy table models. Only `app.storage` uses them; repositories return domain types. |

## [app/storage/formats](../../backend/app/storage/formats)

The shapes in which scores, layouts and choices are stored, and their conversions.

| Module | What it does |
|---|---|
| [stored_elements.py](../../backend/app/storage/formats/stored_elements.py) | The stored JSON models of notes, rests and chords and of where they were read. |
| [stored_mark_edit.py](../../backend/app/storage/formats/stored_mark_edit.py) | The stored forms of the edits of signs under, over and beside notes. |
| [stored_bar_edit.py](../../backend/app/storage/formats/stored_bar_edit.py) | The stored form of edits of a bar as a whole. |
| [stored_page_layout.py](../../backend/app/storage/formats/stored_page_layout.py) | The layout of a page as it is stored in the database: Pydantic models and conversions. |
| [stored_part_assignment.py](../../backend/app/storage/formats/stored_part_assignment.py) | The part assignment of a sheet as it is stored with its job: Pydantic models and conversions. |
| [stored_reading_choice.py](../../backend/app/storage/formats/stored_reading_choice.py) | A reading choice as it is stored for its job: Pydantic models and conversions. |
| [stored_score.py](../../backend/app/storage/formats/stored_score.py) | The score as it is stored in the database: the Pydantic models of its JSON. |
| [stored_score_conversion.py](../../backend/app/storage/formats/stored_score_conversion.py) | Conversions between the domain `Score` and the `StoredScore` that is saved as JSON. |
| [stored_score_edit.py](../../backend/app/storage/formats/stored_score_edit.py) | Accepted score edits as they are stored with a review decision, and the conversions. |
| [stored_score_loading.py](../../backend/app/storage/formats/stored_score_loading.py) | Read the stored JSON models of a score back into the domain `Score`. |

## [app/storage/labels](../../backend/app/storage/labels)

What the user writes about pieces.

| Module | What it does |
|---|---|
| [piece_label_repository.py](../../backend/app/storage/labels/piece_label_repository.py) | Load and save what the user wrote about pieces, in `piece_labels` and `piece_tags`. |

## [app/storage/repositories](../../backend/app/storage/repositories)

One repository per table group: they load and save domain objects.

| Module | What it does |
|---|---|
| [ai_resolution_repository.py](../../backend/app/storage/repositories/ai_resolution_repository.py) | Save and load what the AI settled of a job's review, as JSON read back through Pydantic. |
| [ai_usage_repository.py](../../backend/app/storage/repositories/ai_usage_repository.py) | Stores the tokens each job's AI calls used, one row per job and model. |
| [job_repository.py](../../backend/app/storage/repositories/job_repository.py) | Load and save jobs in the `jobs` table. |
| [job_writer_repository.py](../../backend/app/storage/repositories/job_writer_repository.py) | Save and read whose handwriting each job's piece is in. |
| [page_repository.py](../../backend/app/storage/repositories/page_repository.py) | Load and save the pages of jobs in the `pages` table. |
| [part_sheet_repository.py](../../backend/app/storage/repositories/part_sheet_repository.py) | Load and save the part sheets of jobs, their page images and what was read from them. |
| [reading_choice_repository.py](../../backend/app/storage/repositories/reading_choice_repository.py) | Save and load the confirmed reading choice of a job in the `reading_choices` table. |
| [review_decision_repository.py](../../backend/app/storage/repositories/review_decision_repository.py) | Save and list the review decisions of a job in the `review_decisions` table. |
| [score_version_repository.py](../../backend/app/storage/repositories/score_version_repository.py) | Load and save the versions of a job's score in the `score_versions` table. |
| [stored_survey_repository.py](../../backend/app/storage/repositories/stored_survey_repository.py) | Find and save stored sheet surveys in the `stored_surveys` table. |
| [stored_transcription_repository.py](../../backend/app/storage/repositories/stored_transcription_repository.py) | Find and save stored AI transcriptions in the `stored_transcriptions` table. |
| [proposal_repository.py](../../backend/app/storage/repositories/proposal_repository.py) | Stores the proposals of a job's checks. |
