# Visual design

[Back to overview](README.md)

How the frontend looks: one calm look, called **Engraver**, built from shared
design tokens and a few shared components. This page is the source of truth.
The [design canvas](https://claude.ai/artifact/EZ7GEnQjKGRp4kRX8kcspE) has
drawings of the review screen and the upload page for orientation; where it
differs from this page (for example in button texts), this page wins.

> **Status:** Andreas chose look A (Engraver) and hand-written CSS on
> 2026-12-21. Layout and "light mode first" were proposed with the drawings and
> not objected to; open for change in review of this PR.

## Principles

- **The music is the hero.** The scanned page and the drawn score get the most
  room. Everything around them is quiet: a warm paper ground, thin lines, one
  accent colour.
- **One accent.** Ink blue marks what to look at or press next: the selected
  issue and the primary button. The highlight on the page and in the score is
  the one exception: it is magenta (`--color-highlight`), because ink blue is
  hard to tell from black notes.
- **Colour is never the only signal.** Every status has words, and page
  chips also differ in border style (solid when settled, dashed while
  waiting or reading).
- **Keyboard first on the review screen.** Shortcut keys are shown on the
  buttons they trigger.
- **Restyle, not rewrite.** Every visible text, heading level, role and
  accessible name that exists today stays the same, unless this page says
  otherwise. So the existing tests keep passing and behaviour stays as
  specified in [upload](stages/1-upload.md) and
  [the review screen](modules/review.md#the-screen).

## Design tokens

All colours, fonts, sizes, spacing and radii are CSS custom properties in
`frontend/src/styles/tokens.css`. Element defaults (body font and colour,
headings, links, focus ring) are in `frontend/src/styles/base.css`. Both are
imported once in `main.tsx` and replace today's `index.css`.

Component styles (`*.module.css`) use only `var(--…)` for colours. A Vitest
test reads every `*.module.css` under `src/` and fails on a colour literal:
a hex colour (`#…`), `rgb(`, `rgba(`, `hsl(`, `hsla(`, or a CSS named colour.
`transparent`, `currentColor`, `inherit` and `color-mix()` of tokens are
allowed. `tokens.css` and `base.css` are not module files, so the test does
not scan them. The package that adds the test (WP27) also replaces every
colour literal in today's module files with the nearest token, so the test is
green from the start; the screens get their full look in WP29 and WP30.

### Colours

| Token | Value | Use | Contrast |
|---|---|---|---|
| `--color-ground` | `#F7F4EC` | page background (paper) | |
| `--color-bar` | `#FBF9F3` | top bar | |
| `--color-side` | `#F1EDE2` | review side panel | |
| `--color-surface` | `#FFFFFF` | cards, panes, inputs | |
| `--color-well` | `#FBF9F3` | inside a pane, around the page image and score | |
| `--color-text` | `#1F1D1A` | body text | 15.3 : 1 on ground |
| `--color-muted` | `#5F5A50` | secondary text | 6.2 : 1 on ground, 5.9 : 1 on side |
| `--color-line` | `#DDD6C6` | decorative borders and dividers only | |
| `--color-control-line` | `#857D6D` | borders of buttons and inputs | 3.7 : 1 on ground, 3.5 : 1 on side |
| `--color-track` | `#E6E0D2` | empty part of progress bars | |
| `--color-accent` | `#2F4B8A` | accent, primary button, links | 7.7 : 1 on ground |
| `--color-accent-hover` | `#223867` | hover and pressed accent | |
| `--color-on-accent` | `#FFFFFF` | text on the accent | 8.4 : 1 on accent |
| `--color-accent-soft` | `#E8ECF5` | selected issue, `progress` badge | accent 7.1 : 1 on it |
| `--color-ok` / `--color-ok-soft` | `#2E6B3F` / `#E4F0E6` | read | 5.4 : 1 on its soft |
| `--color-warn` / `--color-warn-soft` | `#8A5A12` / `#F6ECD9` | waits for the user | 5.0 : 1 on its soft |
| `--color-bad` / `--color-bad-soft` | `#A3302A` / `#F6E3E1` | failed, errors | 5.6 : 1 on its soft |
| `--color-score-paper` | `#FFFFFF` | background of the drawn score | |
| `--color-score-ink` | `#000000` | notes and lines of the drawn score | 21 : 1 on score paper |
| `--color-highlight` | `#D6336C` | highlighted element in the drawn score | 4.6 : 1 on score paper |
| `--opacity-doubt-tint` | 14 % | magenta background of a doubtful bar in the drawn score | |
| `--color-highlight-border` | `--color-highlight` at 80 % | border of the highlight box on the page image | |
| `--color-highlight-fill` | `--color-highlight` at 22 % | fill of the highlight box on the page image | |
| `--color-highlight-glow` | `--color-highlight` at 50 % | halo around the highlighted element in the drawn score | |
| `--color-corrected` | `#C2410C` | automatically corrected bars in the drawn score and the PDF | 5.2 : 1 on score paper |

The drawn score keeps a white background and black notes (score tokens); the
highlighted element (and every other doubtful note, without a halo) is drawn in magenta `--color-highlight` with a soft halo, and
the page image gets a see-through magenta box that reaches 0.6rem beyond the
issue's box on every side, because the AI's box is often tight. Magenta, not the
ink-blue accent, because blue is hard to tell from black notes. The page image
itself is shown as scanned.

### Typography

| Token | Value | Use |
|---|---|---|
| `--font-display` | Source Serif 4, weight 600 | wordmark, `h1`, `h2` |
| `--font-body` | Inter, weights 400 and 600 | everything else |
| `--font-mono` | JetBrains Mono, weight 400 | issue locations, page chips, key hints |

Fonts are self-hosted, never loaded from Google: no request to a third party
(privacy) and the Docker image works offline. New runtime dependencies:
`@fontsource/source-serif-4`, `@fontsource/inter` and
`@fontsource/jetbrains-mono`. Only the weights above and the Latin subset are
imported (for example `@fontsource/inter/latin-400.css`).

Sizes (`--text-…`): `xs` 12px, `sm` 13px, `md` 15px (body), `lg` 17px,
`xl` 20px, `2xl` 24px, `3xl` 28px, `display` 40px (start page heading only).
Line height 1.5 for text, 1.15 for display headings.

### Space, shape, states

- Spacing steps of 4px: `--space-1` 4px, `--space-2` 8px, `--space-3` 12px,
  `--space-4` 16px, `--space-5` 20px, `--space-6` 24px, `--space-8` 32px,
  `--space-10` 40px, `--space-12` 48px.
- Radius: `--radius` 6px for buttons, cards and panes; `--radius-pill` 999px
  for status badges.
- Focus: every focusable element shows `outline: 2px solid var(--color-accent)`
  with `outline-offset: 2px` on `:focus-visible`.
- Hover: primary buttons go to `--color-accent-hover`; secondary buttons,
  issue list items and page buttons get `--color-accent-soft` behind them.
- Disabled: 50 % opacity and `cursor: not-allowed`; no hover change.
- Click targets are at least 40px high; the main actions 44px.
- No animation besides the progress bar width, which does not animate under
  `prefers-reduced-motion: reduce`.

## Shared components

Used by both screens, so they live in `frontend/src/components/`, each with
its own CSS module and tests.

| Component | What it is |
|---|---|
| `AppHeader` | top bar: wordmark "OpenScore AI" (plain text on the start page, a link to `/` elsewhere), then a slot for the screen's own content |
| `Button` | a `<button>`; `variant`: `primary` (accent fill) or `secondary` (outlined with `--color-control-line`); optional `shortcutKey` |
| `ButtonLink` | an `<a>` that looks like `Button` and keeps the link role; same `variant` (Review, Download MusicXML, Download MIDI, Download PDF) |
| `Kbd` | a key hint in the mono font |
| `ProgressBar` | thin bar; decorative (`aria-hidden`), a text next to it carries the meaning |
| `Notice` | full-width message; `tone`: `error` (bad colours), `warning` (warn colours) or `info` (accent-soft); `role`: `alert`, `status` or none, chosen by the caller |

With `shortcutKey`, `Button` sets `aria-keyshortcuts` and shows a `Kbd` with
`aria-hidden="true"`, so the accessible name stays the button text
("Accept", not "Accept A"), as today.

Only the start page uses these, so they live in `features/jobs/`:

| Component | What it is |
|---|---|
| `StatusBadge` | pill with a dot and the job state words; tone from the table below |
| `PageChip` | one page's entry: today's text ("Page 2: Failed: the AI answer was not valid"), solid or dashed border by status |

### Status tones

| Job state | Words (unchanged) | Badge tone |
|---|---|---|
| `uploaded`, `preparing`, `surveying`, `transcribing`, `retrying_page` | Waiting to start, Preparing pages, Looking at the sheet, Reading pages, Retrying a page | accent on accent-soft |
| `ready_for_review` | Ready for review | warn on warn-soft |
| `failed` | Failed | bad on bad-soft |

| Page status | Chip |
|---|---|
| `pending` | dashed border, muted |
| `reading`, `retry_queued` | dashed border, accent |
| `ok` | solid border, ok |
| `failed` | solid border, bad |

## Screens

### Start page

```mermaid
flowchart TD
    header[Top bar<br/>wordmark, backend status]
    intro[Heading and one-line explanation]
    upload[New piece<br/>drop zone with file picker and Upload]
    list[Uploads<br/>one card per job]
    header --> intro --> upload --> list
```

- Centred column, at most 880px wide.
- **Top bar**: `AppHeader` with the backend status on the right as a dot and
  the existing words: "Backend status: checking" (muted dot), "… ok" (ok
  dot), "… unreachable" (bad dot). The value stays in its own element, as
  today.
- **Intro**: `h1` "OpenScore AI" in display size, then one line in `lg`
  muted: "Upload a scanned PDF. The AI reads each page, rule checks flag
  doubtful notes, and you can review every fix before you export."
- **New piece** (`h2`): a dashed drop zone on surface. Inside:
  a document icon, the label "PDF of a music sheet" (as today), a
  secondary "Choose a PDF" control for the file input, and the picked files'
  names. Under the label, muted: "Several at once make several pieces."
  Dropping PDFs on the zone picks them as the input does. The primary
  **Upload** button is disabled until a file is picked and says "Uploading…",
  or "Uploading 2 of 5…", while it runs; the files are sent one after another.
  Each rejected file shows as an `error` `Notice` with `role="alert"` under the
  zone, with its name if several were sent, and stays picked.
- **Pieces** (`h2`): one card per piece, with its scans, coloured notes left and last change (list name "Pieces"
  unchanged). A card shows:
  1. the file name (semibold) and below it, muted, "N pages · uploaded
     <time>", with `created_at` in the browser's locale (`toLocaleString`,
     date and time, no seconds); "N pages ·" is left out while `page_count` is
     null. Below it, muted, "N scans · N coloured notes left · changed <time>"; the notes are
     left out until the score was checked;
  2. the `StatusBadge` on the right;
  3. while the job is in progress (`isJobInProgress`): the existing progress
     text ("1 of 3 pages done" or "Counting pages…") with a `ProgressBar`
     beside it once the page count is known;
  4. the page chips;
  5. the action: **Review** (`ButtonLink`, primary) when reviewable, **Download
     MusicXML**, **Download MIDI** and **Download PDF** (`ButtonLink`,
     secondary) beside
     **Review** while ready for review. A failed job shows its failure reason in bad colour instead of
     items 3 to 5, as in [upload](stages/1-upload.md). Showing the progress
     text only while in progress and hiding a failed job's chips are small
     behaviour changes; the WP29 PR names them.
  6. unless the worker is busy with the job, a secondary **Delete** button on
     the right. It opens a warning box in the card that asks to confirm with
     **Delete for good** or **Cancel** (see
     [deleting a job](modules/jobs-and-storage.md#deleting-a-job)).

### Review screen

```mermaid
flowchart TD
    header[Top bar<br/>back link, decided count and progress]
    title[Heading and notices]
    bar[Coloured notes, legend, saved or not,<br/>Undo, Redo, Download]
    subgraph body[ ]
        score[Transcribed score]
        subgraph side[Panel, can be closed]
            tabs[Tabs Doubts, Scans, History]
            foot[AI cost]
        end
    end
    header --> title --> bar --> body
```

For a doubt that comes from a part sheet, that sheet's page is shown below the uploaded sheet's
page.

- **Top bar**: `AppHeader` with the "Back to pieces" link, then
  on the right "N of M issues decided" with a `ProgressBar`. N is
  `decided_count`, M is `decided_count` plus the open issues, page issues
  included; so the bar reaches 100 % only when nothing is open, and it can go
  down after a page retry adds issues. The count shows only while the review
  state is loaded (not while loading or on a load error).
- **Title row**, full width above score and panel, first in document
  order: `h1` "Review <file name>" (today's text, `3xl`); below it, in muted
  text, the score's title, composer and date as read from the sheet, joined
  with " · " and left out when none is known (plain text: AI output); then
  notices: "Page 3
  is being read again" as an `info` `Notice` with `role="status"`, action
  errors as an `error` `Notice` with `role="alert"`.
- **Score header**: one line that wraps: the number of coloured notes, the legend of the
  colours, "Saved", "Saving…" or "Not saved", **Undo**, **Redo**, "1 scan to place" (while a read scan
  is neither in the score nor matched to a part), **Add scan**, and **Download** (there is
  no finishing, see [workspace](workspace.md)) with a warn line naming failed pages. Both scan
  buttons open the panel on **Scans**. **Download** opens the [download screen](#download-screen).
- **Whole doubts**: a doubt about a whole page, part or score is a line above the score; clicking
  it opens the doubt in the panel.
- **Score**: takes all the width the panel leaves, under the header "Transcribed score" (`h2`).
  A click on empty space in a bar selects it and tints its staves blue; Shift-click stretches the
  selection.
- **Selection bar**: while bars are selected, stuck to the bottom: "Bar 3" or "Bars 3–5", a button
  per part that limits the selection to that voice (Ctrl-click adds voices), "Clear" (also
  Escape) and "Check 2 bars (about $0.02)", which starts the AI on the doubtful ones. Each part
  sheet matched to a selected part adds "Compare 2 bars with bass.pdf (about $0.01)", which has
  the AI judge where the bars differ from that sheet. Notes missing on one side and differences
  already decided are not judged, so such a button says "Nothing to compare with bass.pdf here".
  "Tell the AI" opens a row below: "What you know" (in unison, same as other bars, the key,
  something else), the words that go with it, and "Ask about 2 bars (about $0.02)".
- **Check line**: above the score, "Checking: 1 of 3 bars done." with "Cancel", then how it ended.
- **Panel** (400 to 460px, `--color-side`), on the right. Three tabs, and "Close panel"; a
  closed panel leaves a "Show panel" button.
  - **Doubts** (shown first): first the proposals of checks, each with before and after, "Accept",
    "Reject" and "Accept all"; then the selected doubt with the location in mono caps (`h2`), its
    message, "Suggested fix: …" and the buttons **Accept** `A`, **Keep** `K` or **Retry page**;
    then the uploaded sheet's page with the spot marked; then the list of open doubts. N and P
    go to the next and previous one. With nothing open it says "No open issues left."
  - **Scans**: the added scans with "Add a scan", then the uploaded sheet's pages with the previous and
    next buttons.
  - **History**: every change, newest first, with "Put back"; above them how many proposals were
    dropped because their bar changed.
  - Below whichever tab is shown: what reading with the AI cost so far.
- Narrow screens (under 64rem): the panel moves below the score.

## Work packages

Listed in [work packages](work-packages.md): 27 tokens and base styles,
28 shared components, 29 start page look, 30 review screen look.

## Later

- **Dark mode**: a second set of token values under
  `@media (prefers-color-scheme: dark)`; components need no change. Until then
  `base.css` sets `color-scheme: light`.

## Download screen

`/jobs/<job id>/download`, with "Back to the score" in the top bar and the `h1` "Download". One
card per tab.
Above the tabs a "Transpose" card has the list "Whole piece" (six semitones down to six up), the
line "Key: ... becomes ..." and a `warning` `Notice` per part out of range.

- **Score:** the download links of the whole score.
- **Voice sheets:** a ticked box per voice with a link "Look at it", boxes for "Combine long
  rests", "Turn pages at a rest" and, if voices share a staff, "Voices that share a staff on one
  sheet", a `warning` `Notice` per ticked voice with places still to decide, and the primary
  button "Download voice sheets". The list "Also write one voice for another instrument" adds one more
  sheet; once a voice is chosen there, a second list "Instrument" appears.
- **Practice tracks:** a ticked box per voice, the choice "That voice loud, the others quiet" or
  "That voice alone", a list "Speed", a box "One bar of count-in" and the primary button "Make
  practice tracks", which saves a ZIP with one MP3 per ticked voice, made in the browser.
