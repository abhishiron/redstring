# Project site

The one-page site at https://abhishiron.github.io/redstring/, deployed from this folder by
`.github/workflows/pages.yml` on pushes to `main` that touch `site/`.

- `index.html`, `style.css`, `app.js`: plain HTML, CSS and vanilla JS, no build step. Built from the approved design
  `docs/site_design/redstring_landing_design.html` (all loops and conditions expanded; copy word for word).
- `app.js`: hero walkthrough (4 steps, auto-plays once at 1.7 s per step and stops on any click or key; starts on
  Answer with no auto-play under reduced motion), install tabs (tablist with arrow/Home/End keys), copy buttons.
- `fonts/`: self-hosted Instrument Serif, Inter and JetBrains Mono (Latin subsets from Fontsource, SIL Open Font
  License 1.1, licences next to the files).
- `og.png`: 1200×630 social image, rendered from `docs/site_design/og.html`:
  `msedge --headless --allow-file-access-from-files --hide-scrollbars --window-size=1200,630 --screenshot=site/og.png docs/site_design/og.html`
- No analytics, no external fonts, scripts or images. The Content-Security-Policy allows only the page's own files,
  so the page has no inline styles or scripts.

## Where the page's examples come from

The sample folder is `redstring_demo` (paper.md, notes_2026-12-02.md, CampusOS_synopsis.pdf, plus a scanned PDF
with no text layer that indexing skips). Every answer on the page is a live Redstring 0.3.0 run, recorded with its
question, full answer, citations, model and date in `docs/site_design/live_answers.json`; answers are trimmed with
"…" only. Each "show source" block quotes the cited chunk verbatim, trimmed only with "…":

| Example | Citations |
|---|---|
| Restore test vs. RPO/RTO | CampusOS_synopsis.pdf p. 4 [1]; pp. 4–5 [3] |
| Pilot milestones | CampusOS_synopsis.pdf p. 5 [1]; pp. 4–5 [8]; notes_2026-12-02.md lines 15–17 [4] |
| p95 latency (false premise) | paper.md lines 56–62 [1], 68–72 [4]; CampusOS_synopsis.pdf p. 5 [3] |
| Cloud provider and region (not decided) | paper.md lines 62–68 [2], 68–72 [1] |
| Hero | paper.md lines 40–44; notes_2026-12-02.md lines 8–17 (shown as 1 and 2) |

## Preview locally

```
python -m http.server 8765 --bind 127.0.0.1 --directory site
```
