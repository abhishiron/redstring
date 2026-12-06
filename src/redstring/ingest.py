"""Read a folder of .md / .txt files: body text, metadata (title, source, date) and chunks with file positions.

Each metadata field comes from the first of: metadata.jsonl sidecar, YAML front matter, the file name (date) or first
markdown heading (title). File modification time is never used as a date.
"""
import bisect
import hashlib
import json
import os
import re
from datetime import date, datetime
from pathlib import Path

import yaml

from redstring import vector

EXTS = {".md", ".markdown", ".txt"}
SIDECAR = "metadata.jsonl"
FIELDS = ("title", "source", "date")
DATE_KEYS = ("date", "published", "published_at", "created")
_FRONT = re.compile(r"\A---[ \t]*\r?\n(.*?\r?\n)?(?:---|\.\.\.)[ \t]*(?:\r?\n|\Z)", re.S)
_HEADING = re.compile(r"^#[ \t]+(.+?)[ \t#]*$", re.M)
_NAME_DATE = re.compile(r"(?<!\d)(\d{4})([-_]?)(\d{2})\2(\d{2})(?!\d)")


def scan(folder: Path) -> list[Path]:
    """Indexable files under `folder`, sorted by relative path; hidden files and folders (.redstring, .git) skipped."""
    out = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        out += [Path(root) / f for f in files if not f.startswith(".") and Path(f).suffix.lower() in EXTS]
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


def resolve_metadata(path: str, body: str, front: dict, side: dict | None) -> tuple[dict, dict, list[str]]:
    """({title, source, date}, {field: where it came from}, warnings)."""
    got, origin, warnings = {}, {}, []
    front = {"date": next((front[k] for k in DATE_KEYS if front.get(k) is not None), None),
             "title": front.get("title"), "source": front.get("source")}
    side = side or {}
    side = {**side, "date": next((side[k] for k in DATE_KEYS if side.get(k) is not None), None)}
    name_date = _NAME_DATE.search(Path(path).name)
    heading = _HEADING.search(body) if Path(path).suffix.lower() in (".md", ".markdown") else None
    fallback = {"date": name_date and iso_date(f"{name_date[1]}-{name_date[3]}-{name_date[4]}"),
                "title": heading[1].strip() if heading else Path(path).stem}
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
                got[f], origin[f] = fallback[f], "filename" if f == "date" or not heading else "heading"
            else:
                got[f], origin[f] = None, "none"
    return got, origin, warnings


def read_document(file: Path, folder: Path, sidecar: dict[str, dict]) -> dict:
    """One file as a document dict with its chunks (text, char and line ranges in the file); no embeddings.
    Raises UnicodeDecodeError for a file that is not UTF-8."""
    raw = file.read_bytes()
    text = raw.decode("utf-8-sig")  # no newline translation: offsets are positions in the file's text
    path = rel_path(file, folder)
    front, offset, warning = split_front_matter(text)
    body = text[offset:]
    side = sidecar.get(path)
    meta, origin, warnings = resolve_metadata(path, body, front, side)
    fingerprint = hashlib.sha256(raw + json.dumps(side, sort_keys=True, default=str).encode()).hexdigest()
    newlines = [i for i, ch in enumerate(text) if ch == "\n"]

    def line(pos: int) -> int:
        return bisect.bisect_left(newlines, pos) + 1

    chunks = []
    for ord_, (t, s, e) in enumerate(vector.windows(body)):
        if not t:
            continue  # empty body: no chunk
        chunks.append({"ord": ord_, "text": t, "char_start": offset + s, "char_end": offset + e,
                       "line_start": line(offset + s), "line_end": line(offset + max(e - 1, s))})
    return {"path": path, "sha256": fingerprint, "n_chars": len(text), "n_words": len(body.split()), **meta,
            "metadata_from": origin, "body_offset": offset, "body_line": line(offset),
            "warnings": ([warning] if warning else []) + warnings, "chunks": chunks}
