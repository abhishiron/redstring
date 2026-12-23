# Project site

The one-page site at https://redstring.quest/, deployed from this folder by
`.github/workflows/pages.yml` on pushes to `main` that touch `site/`.

- `index.html`, `style.css`, `app.js`: plain HTML, CSS and vanilla JS, no build step. Built from the approved design
  `docs/site_design/redstring_v4_design.html` (mockups: `redstring_v4_desktop.png`, 1280px, and
  `redstring_v4_phone.png`, 390px); copy word for word, plus a PowerShell note on the Terminal tab and "On Windows, use
  the folder’s full path." on the three MCP tabs.
- All content is in `index.html`: the four examples and four install tabs are there, inactive ones `hidden`. Without
  JavaScript the page shows the first example, the Terminal steps and the "All questions" chart.
- `app.js`: tabs for the examples, install clients and chart (tablist / tab / tabpanel, arrow, Home and End keys,
  roving tabindex), copy buttons ("Copied" on the button and in a polite live region; nothing happens if the
  clipboard is blocked), and the red strings. `draw()` is ported from the design file, with one addition: if the
  design's curve would run through the answer text (a lone citation well below its highlight, as at 1024px), the
  string climbs in the gutter right of the answer column. Strings animate on load and on example change, draw
  instantly under reduced motion, redraw on resize and font load, and are hidden at 900px and below.
- `fonts/`: self-hosted Schibsted Grotesk (400, 500, 600, 700), IBM Plex Mono (400, 500, 600) and Source Serif 4 (one
  variable file with weight and optical-size axes, which the design relies on for its line breaks). Latin subsets from
  Fontsource, SIL Open Font License 1.1, licences next to the files. The fonts have no U+2011 (non-breaking hyphen)
  glyph; the browser draws it from a system font.
- `og.png`: 1200×630 social image, rendered from `docs/site_design/og.html`:
  `chrome --headless=new --allow-file-access-from-files --hide-scrollbars --force-device-scale-factor=1 --window-size=1200,630 --virtual-time-budget=3000 --screenshot=site/og.png docs/site_design/og.html`
- No analytics, no external fonts, scripts or images. The Content-Security-Policy allows only the page's own files,
  so the page has no inline styles or scripts.

## Where the page's examples come from

The sample folder is `redstring_demo` (paper.md, notes_2026-12-02.md, CampusOS_synopsis.pdf, plus a scanned PDF
with no text layer that indexing skips). Every answer on the page is a live Redstring 0.3.0 run, recorded with its
question, full answer, citations, model and date in `docs/site_design/live_answers.json`. On the page, citations
move after the full stop and Markdown is removed. The first example ("What changed between two files") is the run
recorded as `hero`, with its citations [3] and [8] shown as 1 and 2.

| Example | Citations |
|---|---|
| What changed between two files | paper.md lines 40–44 [3, shown as 1]; notes_2026-12-02.md lines 8–17 [8, shown as 2] |
| Target or result | CampusOS_synopsis.pdf p. 4 [1]; pp. 4–5 [3] |
| A timeline across files | CampusOS_synopsis.pdf p. 5 [1]; pp. 4–5 [8]; notes_2026-12-02.md lines 15–17 [4] |
| A question with a false premise | paper.md lines 56–62 [1], 68–72 [4]; [3] cited, no sheet shown |

## Preview locally

```
python -m http.server 8765 --bind 127.0.0.1 --directory site
```
