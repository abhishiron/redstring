"""Read a folder of .md / .txt files (and .pdf / .docx with the extras): body text, metadata (title, source, date)
and chunks with file positions.

Each metadata field comes from the first of: metadata.jsonl sidecar, YAML front matter, the file name (date) or first
markdown heading (title). File modification time is never used as a date. PDF and DOCX follow the same order (they
have no front matter; a DOCX title falls back to its first Title / Heading 1 paragraph); their embedded properties
(creation date, title, author) are not used. Positions in a PDF or DOCX are in its extracted text; PDF chunks also
record their pages.
"""
import bisect
import fnmatch
import hashlib
import json
import os
import re
from datetime import date, datetime
from pathlib import Path

import yaml

from redstring import loaders, segment

EXTS = {".md", ".markdown", ".txt", *loaders.EXTRAS}
SIDECAR = "metadata.jsonl"
FIELDS = ("title", "source", "date")
DATE_KEYS = ("date", "published", "published_at", "created")
_FRONT = re.compile(r"\A---[ \t]*\r?\n(.*?\r?\n)?(?:---|\.\.\.)[ \t]*(?:\r?\n|\Z)", re.S)
_HEADING = re.compile(r"^#[ \t]+(.+?)[ \t#]*$", re.M)
_NAME_DATE = re.compile(r"(?<!\d)(\d{4})([-_]?)(\d{2})\2(\d{2})(?!\d)")


IGNORE_FILE = ".redstringignore"


def load_ignore(folder: Path) -> list[tuple[bool, str, bool]]:
    """(negated, pattern, folders only) per line of folder/.redstringignore; blank lines and # comments skipped."""
    path = folder / IGNORE_FILE
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        neg = line.startswith("!")
        line = line[1:] if neg else line
        out.append((neg, line.strip("/") if "/" in line.rstrip("/") else line.rstrip("/"), line.endswith("/")))
    return out


def is_ignored(rel: str, patterns: list[tuple[bool, str, bool]]) -> bool:
    """gitignore-style: a pattern with a "/" matches the path from the folder root (or one of its parent folders),
    one without matches any path component; "dir/" matches folders only; "!" re-includes; the last match wins.
    shortcut: fnmatch's * also crosses "/" (so "a/*.md" matches a/b/c.md); write exact paths if that matters."""
    parts = rel.split("/")
    out = False
    for neg, pat, dirs_only in patterns:
        names = parts[:-1] if dirs_only else parts
        if "/" in pat:
            prefixes = ["/".join(parts[:i]) for i in range(1, len(parts) + (0 if dirs_only else 1))]
            hit = any(fnmatch.fnmatchcase(x, pat) for x in prefixes)
        else:
            hit = any(fnmatch.fnmatchcase(x, pat) for x in names)
        if hit:
            out = not neg
    return out


OUTSIDE = "link points outside the folder"


def scan(folder: Path, ignored: list | None = None, outside: list | None = None) -> list[Path]:
    """Indexable files under `folder`, sorted by relative path; hidden files and folders (.redstring, .git) skipped,
    and files matching .redstringignore (their relative paths are appended to `ignored`). A file whose real path is
    outside the folder (a link out) is skipped; its relative path is appended to `outside`."""
    patterns, out, root_real = load_ignore(folder), [], Path(folder).resolve()
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            if f.startswith(".") or Path(f).suffix.lower() not in EXTS:
                continue
            p = Path(root) / f
            if patterns and is_ignored(rel_path(p, folder), patterns):
                if ignored is not None:
                    ignored.append(rel_path(p, folder))
                continue
            if not p.resolve().is_relative_to(root_real):
                if outside is not None:
                    outside.append(rel_path(p, folder))
                continue
            out.append(p)
    if ignored is not None:
        ignored.sort()
    return sorted(out, key=lambda p: rel_path(p, folder))


def rel_path(p: Path, folder: Path) -> str:
    return p.relative_to(folder).as_posix()


def load_sidecar(folder: Path) -> dict[str, dict]:
    """path -> fields from folder/metadata.jsonl. A malformed line is an error, not skipped silently."""
    path = folder / SIDECAR
    if not path.exists():
        return {}
    out = {}
    for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            out[str(row["path"]).replace("\\", "/").removeprefix("./")] = row
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            raise ValueError(f"{path} line {n}: expected a JSON object with a \"path\" ({e})") from None
    return out


def iso_date(v) -> str | None:
    """ISO date string, or None when the value is not a date. YAML turns `date: 2024-03-01` into a date object."""
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    s = str(v).strip() if v is not None else ""
    try:
        date.fromisoformat(s[:10])
    except ValueError:
        return None
    return s


def split_front_matter(text: str) -> tuple[dict, int, str | None]:
    """(front matter fields, offset of the body in `text`, warning). Unparseable front matter stays in the body."""
    m = _FRONT.match(text)
    if not m:
        return {}, 0, None
    try:
        fm = yaml.safe_load(m.group(1) or "") or {}
    except yaml.YAMLError as e:
        return {}, 0, f"front matter not parsed, kept as text ({type(e).__name__})"
    if not isinstance(fm, dict):
        return {}, 0, "front matter is not a mapping, kept as text"
    return fm, m.end(), None


def resolve_metadata(path: str, body: str, front: dict, side: dict | None,
                     heading_title: str | None = None) -> tuple[dict, dict, list[str]]:
    """({title, source, date}, {field: where it came from}, warnings). heading_title: a DOCX's first heading."""
    got, origin, warnings = {}, {}, []
    front = {"date": next((front[k] for k in DATE_KEYS if front.get(k) is not None), None),
             "title": front.get("title"), "source": front.get("source")}
    side = side or {}
    side = {**side, "date": next((side[k] for k in DATE_KEYS if side.get(k) is not None), None)}
    name_date = _NAME_DATE.search(Path(path).name)
    heading = _HEADING.search(body) if Path(path).suffix.lower() in (".md", ".markdown") else None
    heading = heading[1].strip() if heading else heading_title
    fallback = {"date": name_date and iso_date(f"{name_date[1]}-{name_date[3]}-{name_date[4]}"),
                "title": heading or Path(path).stem}
    for f in FIELDS:
        for where, d in (("sidecar", side), ("front_matter", front)):
            v = d.get(f)
            if v is None or str(v).strip() == "":
                continue
            v = iso_date(v) if f == "date" else str(v).strip()
            if v is None:
                warnings.append(f"{where} date {d[f]!r} is not an ISO date, ignored")
                continue
            got[f], origin[f] = v, where
            break
        else:
            if fallback.get(f):
                got[f], origin[f] = fallback[f], ("filename" if f == "date" or not heading else
                                                  "first_paragraph" if isinstance(heading, loaders.FirstParagraph)
                                                  else "heading")
            else:
                got[f], origin[f] = None, "none"
    return got, origin, warnings


def file_text(file: Path, raw: bytes) -> tuple[str, list[int] | None, str | None, list[str] | None]:
    """(text, page starts, title, page labels): extracted text for a PDF / DOCX, else the decoded file. Shared by index
    and extract so both read a file the same way. Raises like read_document."""
    if file.suffix.lower() in loaders.EXTRAS:
        return loaders.extract(file)
    return raw.decode("utf-8-sig"), None, None, None  # no newline translation: offsets are positions in the file's text


def fingerprint(file: Path, raw: bytes, side: dict | None) -> str:
    """The stored document fingerprint: file bytes + its sidecar entry (+ the extractor version for PDF / DOCX)."""
    extractor = f"loaders-{loaders.EXTRACTOR_VERSION}".encode() if file.suffix.lower() in loaders.EXTRAS else b""
    return hashlib.sha256(raw + json.dumps(side, sort_keys=True, default=str).encode() + extractor).hexdigest()


def read_document(file: Path, folder: Path, sidecar: dict[str, dict], chunker: str = segment.DEFAULT) -> dict:
    """One file as a document dict with its chunks (text, char and line ranges in the file); no embeddings.
    Raises UnicodeDecodeError for a text file that is not UTF-8, loaders.MissingExtra / loaders.Unreadable for a
    PDF or DOCX that cannot be read."""
    raw = file.read_bytes()
    path = rel_path(file, folder)
    text, pages, heading_title, labels = file_text(file, raw)
    if file.suffix.lower() in loaders.EXTRAS:
        front, offset, warning = {}, 0, None
    else:
        front, offset, warning = split_front_matter(text)
    body = text[offset:]
    side = sidecar.get(path)
    meta, origin, warnings = resolve_metadata(path, body, front, side, heading_title)
    newlines = [i for i, ch in enumerate(text) if ch == "\n"]

    def line(pos: int) -> int:
        return bisect.bisect_left(newlines, pos) + 1

    def page(pos: int) -> int:
        return bisect.bisect_right(pages, pos)

    chunks = []
    for ord_, (t, s, e, heading) in enumerate(segment.chunk(body, chunker)):
        if not t:
            continue  # empty body: no chunk
        chunks.append({"ord": ord_, "text": t, "char_start": offset + s, "char_end": offset + e,
                       "line_start": line(offset + s), "line_end": line(offset + max(e - 1, s)),
                       **({"page_start": page(offset + s), "page_end": page(offset + max(e - 1, s))} if pages else {}),
                       **({"heading": heading} if heading else {})})
    return {"path": path, "sha256": fingerprint(file, raw, side), "n_chars": len(text), "n_words": len(body.split()), **meta,
            "metadata_from": origin, "body_offset": offset, "body_line": line(offset),
            **({"page_labels": labels} if labels else {}),
            "warnings": ([warning] if warning else []) + warnings, "chunks": chunks}
