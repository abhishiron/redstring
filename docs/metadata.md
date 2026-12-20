# Dates, sources and titles

This page covers how Redstring finds each file's title, source and date, which let questions be narrowed by source
or date. Back to the [README](../README.md).

Questions like "what did the team wiki say in March?" work better when files carry a **source** and a **date**.
Each field is taken from the first of:

1. `metadata.jsonl` in the folder root, one line per file:
   `{"path": "exports/call-17.txt", "title": "Call with Acme", "source": "Sales calls", "date": "2024-03-01"}`
2. YAML front matter at the top of a file:
   ```markdown
   ---
   title: Vendor call
   source: Meetings
   date: 2024-03-01
   ---
   ```
3. A date in the file name (`2024-03-01 notes.md`, `report_20240301.txt`); the title from the first `# Heading`,
   else the file name. **The file-name date is a guess:** numbers in a name that only look like a date (a report or
   case number such as `RS-20240301-7.pdf`) are read as one. A `metadata.jsonl` entry or front matter overrides it.

PDF and DOCX files (with the [extras](pdf_docx.md)) follow the same order; they have no front matter, a DOCX title
falls back to its first Title / Heading 1 paragraph (else its first paragraph if under 200 characters), and their
embedded properties (creation date, title, author) are not used.

A file's modification time is **never** used as its date: it changes on copy, sync and checkout. Without metadata
everything still works; questions just cannot be narrowed by source or date. `redstring inspect` shows how many
files have each field.
