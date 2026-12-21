# Visual design

[Back to overview](README.md)

How the frontend looks: one calm look, called **Engraver**, built from shared
design tokens and a few shared components. The drawings live on the
[design canvas](https://claude.ai/artifact/EZ7GEnQjKGRp4kRX8kcspE)
(review screen and upload page, plus the two looks we did not pick).

> **Status:** agreed with Andreas on 2026-12-21: look A (Engraver), the
> layout drawn on the canvas, light mode first, hand-written CSS modules.

## Principles

- **The music is the hero.** The scanned page and the drawn score get the most
  room. Everything around them is quiet: a warm paper ground, thin lines, one
  accent colour.
- **One accent.** Ink blue marks what to look at or press next: the selected
  issue, the highlight on the page and in the score, the primary button.
- **Colour is never the only signal.** Every status has words, and page
  chips also differ in border style (solid when settled, dashed while
  waiting or reading).
- **Keyboard first on the review screen.** Shortcut keys are shown on the
  buttons they trigger.

## Design tokens

All colours, fonts, sizes, spacing and radii are CSS custom properties in
`frontend/src/styles/tokens.css`. Component styles use only `var(--…)`; a
test fails on any colour literal in a `*.module.css` file.

### Colours

| Token | Value | Use |
|---|---|---|
| `--color-ground` | `#F7F4EC` | page background (paper) |
| `--color-bar` | `#FBF9F3` | top bar |
| `--color-side` | `#F1EDE2` | review sidebar |
| `--color-surface` | `#FFFFFF` | cards, panes, inputs |
| `--color-well` | `#FBF9F3` | inside a pane, around the page image and score |
| `--color-text` | `#1F1D1A` | body text (15.3 : 1 on ground) |
| `--color-muted` | `#5F5A50` | secondary text (6.2 : 1 on ground, 5.9 : 1 on side) |
| `--color-line` | `#DDD6C6` | decorative borders and dividers only |
| `--color-control-line` | `#857D6D` | borders of buttons and inputs (3.7 : 1 on ground) |
| `--color-track` | `#E6E0D2` | empty part of progress bars |
| `--color-accent` | `#2F4B8A` | accent, primary button, links, highlights (7.7 : 1 on ground) |
| `--color-accent-hover` | `#223867` | hover and pressed accent |
| `--color-on-accent` | `#FFFFFF` | text on the accent (8.4 : 1) |
| `--color-accent-soft` | `#E8ECF5` | selected issue, "in progress" badge |
| `--color-ok` / `--color-ok-soft` | `#2E6B3F` / `#E4F0E6` | done, read, reviewed (5.4 : 1) |
| `--color-warn` / `--color-warn-soft` | `#8A5A12` / `#F6ECD9` | waits for the user (5.0 : 1) |
| `--color-bad` / `--color-bad-soft` | `#A3302A` / `#F6E3E1` | failed, errors (5.6 : 1) |

The pencil and paper colours inside the page image are the scan's own; the
drawn score keeps a white background and black notes, with the highlighted
element in `--color-accent`.

### Typography

| Token | Value | Use |
|---|---|---|
| `--font-display` | Source Serif 4, weight 600 | wordmark, `h1`, `h2` |
| `--font-body` | Inter, weights 400 and 600 | everything else |
| `--font-mono` | JetBrains Mono, weight 400 | issue locations, page chips, key hints |

Fonts are self-hosted from the `@fontsource` npm packages, never loaded from
Google: no request to a third party (privacy) and the Docker image works
offline.

Sizes (`--text-…`): `xs` 12px, `sm` 13px, `md` 15px (body), `lg` 17px,
`xl` 20px, `2xl` 24px, `3xl` 28px, `display` 40px (start page heading only).
Line height 1.5 for text, 1.15 for display headings.

### Space, shape, focus

- Spacing steps of 4px (`--space-1` 4px up to `--space-12` 48px).
- Radius: `--radius` 6px for buttons, cards and panes; `--radius-pill` for
  status badges.
- Focus: every focusable element shows `outline: 2px solid var(--color-accent)`
  with `outline-offset: 2px` on `:focus-visible`.
- Click targets are at least 40px high; the main actions 44px.
- No animation besides the progress bar width, which stops under
  `prefers-reduced-motion: reduce`.

## Shared components

In `frontend/src/components/`, each with its own CSS module and tests.

| Component | What it is |
|---|---|
| `AppHeader` | top bar: wordmark (links to `/`), optional breadcrumb, a slot on the right |
| `Button` | `variant`: `primary` (accent fill) or `secondary` (outlined); optional `shortcutKey` shown as a `Kbd` and set as `aria-keyshortcuts` |
| `Kbd` | a key hint in the mono font |
| `StatusBadge` | pill with dot and words; `tone`: `progress`, `attention`, `done`, `failed` |
| `PageChip` | one page's number and status, solid or dashed border by status |
| `ProgressBar` | thin bar with a numeric label next to it; decorative, the label carries the meaning |
| `Notice` | full-width message; `tone`: `error` (`role="alert"`), `warning` or `info` (`role="status"`) |

### Status tones

| Job state | Words (unchanged) | Tone |
|---|---|---|
| `uploaded`, `preparing`, `transcribing`, `retrying_page` | Waiting to start, Preparing pages, Reading pages, Retrying a page | progress |
| `ready_for_review` | Ready for review | attention |
| `reviewed` | Reviewed | done |
| `failed` | Failed | failed |

| Page status | Chip |
|---|---|
| `pending`, `reading`, `retry_queued` | dashed border; muted, accent, accent |
| `ok` | solid border, ok colour |
| `failed` | solid border, bad colour |

## Screens

### Start page

```mermaid
flowchart TD
    header[Top bar<br/>wordmark, backend status]
    intro[Heading and one-line explanation]
    drop[Drop zone<br/>drag a PDF or choose one]
    error[Upload error notice]
    list[Uploads<br/>one card per job]
    header --> intro --> drop --> error --> list
```

- Centred column, at most 880px wide.
- Backend status moves into the top bar as a dot plus words ("Backend
  connected", "Backend unreachable").
- The drop zone accepts a dragged PDF as well as the file picker; the picked
  file uploads at once, so there is no separate Upload button. Under it:
  "PDF files only".
- Each job card: file name, page count and upload time (`created_at`), status badge, a
  progress bar while pages are read, page chips, then the action: **Review**
  (primary) when reviewable, **Download MusicXML** and **Download MIDI**
  (secondary) when reviewed, the failure reason when failed.

### Review screen

```mermaid
flowchart TD
    header[Top bar<br/>breadcrumb, decided count and progress, Finish review]
    subgraph body[ ]
        side[Sidebar<br/>open issues, key hints]
        subgraph main[Main area]
            panes[Uploaded sheet beside transcribed score]
            current[Current issue<br/>location, message, suggestion, buttons]
        end
    end
    header --> body
```

- **Top bar**: breadcrumb "Uploads / file name", "N of M issues decided"
  (`decided_count` of `decided_count` plus open issues) with a progress bar, and **Finish review** (secondary; its confirmation for failed
  pages stays as today).
- **Sidebar** (300 to 340px): "Open issues" with the count; each issue shows
  its location and kind in the mono font and the message below. The selected
  one has the accent border and soft accent fill. Key hints for `N` and `P` at
  the bottom.
- **Panes**: two equal panes with a small header each: "Uploaded sheet" with
  previous and next page buttons, "Transcribed score" with the score version.
- **Current issue**: under the panes, with an accent top edge. Location, the
  message in larger type, "Suggested fix: …", and the buttons **Accept fix**
  `A` (primary), **Keep as read** `K` (secondary) or **Retry page**.
- Narrow screens (under 64rem): the sidebar moves above the main area and the
  two panes stack, as today.

Behaviour, texts and keys are as in [the review screen spec](modules/review.md#the-screen);
this page only changes where things are and how they look.

## Later

- **Dark mode**: a second set of token values under
  `@media (prefers-color-scheme: dark)`; components need no change. Until then
  the app sets `color-scheme: light`.

## Work packages

| # | Package | Needs |
|---|---|---|
| 27 | **Design tokens and components**: `@fontsource` fonts, `styles/tokens.css` and base element styles, the no-colour-literal test, the shared components above | 15 |
| 28 | **Start page look**: top bar, intro, drop zone with drag and drop, job cards | 27 |
| 29 | **Review screen look**: top bar with progress and Finish, sidebar, panes, current issue bar | 23, 27 |

28 and 29 can run in parallel. Existing tests that find elements by text or
role must keep passing; a test changed because a text or role moved needs a
reason in the PR.
