"""Text from PDF and DOCX files, for the optional extras redstring-kg[pdf] (pypdf) and redstring-kg[docx]
(python-docx). Neither library is imported until a file of that type is read.

Cleaning (deterministic, PDF/DOCX only): typographic ligatures become plain letters; in PDFs, page headers/footers
repeated on >= 30% of pages are dropped (documents of 4+ pages), table-of-contents dot-leader lines are dropped, and
words hyphenated at a line end are rejoined (without the hyphen only if the joined word occurs elsewhere in the
document). PDF pages are numbered by the PDF's page labels when it defines them, else by position.

Limits: no OCR (a PDF without a text layer is skipped), PDFs that need a password are skipped (owner-password-only
PDFs open), complex tables and multi-column layouts come out in the order the library gives (cell spans and column
alignment are lost), images, text boxes, headers, footers, comments and footnotes are not read, and .doc (binary
Word) is not supported.
"""
import re
from collections import Counter
from pathlib import Path

EXTRAS = {".pdf": "pdf", ".docx": "docx"}
MIN_CHARS_PER_PAGE = 20  # below this on average a PDF has no usable text layer (scanned)
LIGATURES = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"})
REPEAT_SHARE, REPEAT_MIN_PAGES, EDGE_LINES = 0.3, 4, 2
# a run of 8+ leader dots, then only a page number: a contents line (a prose ellipsis is 3 dots)
_LEADER = re.compile(r"(?:\.\s?){8,}\s*(?:[0-9]+|[ivxlcdm]+)\s*$", re.I)
_HYPHEN = re.compile(r"(\w+)-\n(\w+)")
_SURROGATE = re.compile("[\ud800-\udfff]")
DOCX_TITLE_MAX = 200
# part of a PDF/DOCX fingerprint: bump when extraction or cleaning changes, so existing indexes re-extract those files
EXTRACTOR_VERSION = "2"


class FirstParagraph(str):
    """A DOCX title taken from the first paragraph (no Title / Heading 1 style), not from a heading."""


class MissingExtra(Exception):
    """The library for this file type is not installed."""

    def __init__(self, suffix: str):
        self.extra = EXTRAS[suffix]
        super().__init__(f"install redstring-kg[{self.extra}]")


class Unreadable(Exception):
    """The file cannot be read as text (reason in the message); it is skipped, not indexed."""


def extract(path: Path) -> tuple[str, list[int] | None, str | None, list[str] | None]:
    """(text, char offset where each page starts or None, title or None, PDF page labels or None)."""
    suffix = path.suffix.lower()
    text, pages, title, labels = _pdf(path) if suffix == ".pdf" else _docx(path)
    return no_surrogates(text), pages, title and type(title)(no_surrogates(title)), labels


def no_surrogates(text: str) -> str:
    """Lone surrogate code points (pypdf returns them for some fonts) become U+FFFD: the tokenizer and UTF-8 reject
    them. One code point each, so character offsets and page starts are unchanged."""
    return _SURROGATE.sub("\ufffd", text)


# --- cleaning (pure functions) ------------------------------------------------------------------------------------

def _key(line: str) -> str:
    return re.sub(r"\d+", "#", line.strip())


def drop_repeated_edges(pages: list[str]) -> list[str]:
    """Drop lines that, with digits as a placeholder, are among the first or last 2 lines of >= 30% of the pages;
    only in their top/bottom positions, and only for documents of at least 4 pages."""
    if len(pages) < REPEAT_MIN_PAGES:
        return pages
    split = [[ln for ln in p.split("\n") if ln.strip()] for p in pages]
    seen = Counter(k for ls in split for k in {_key(ln) for ln in ls[:EDGE_LINES] + ls[-EDGE_LINES:]})
    rep = {k for k, c in seen.items() if c >= REPEAT_SHARE * len(pages)}
    out = []
    for ls in split:
        n = len(ls)
        out.append("\n".join(ln for i, ln in enumerate(ls)
                             if not ((i < EDGE_LINES or i >= n - EDGE_LINES) and _key(ln) in rep)))
    return out


def drop_dot_leaders(page: str) -> str:
    """Drop table-of-contents lines: a dot-leader run ending in a page number."""
    return "\n".join(ln for ln in page.split("\n") if not _LEADER.search(ln))


def join_hyphens(page: str, words: set[str]) -> str:
    """"x-⏎y": "xy" if that word occurs unhyphenated elsewhere in the document (`words`, lower case), else "x-y"."""
    return _HYPHEN.sub(lambda m: m[1] + ("" if (m[1] + m[2]).lower() in words else "-") + m[2], page)


def clean_pages(pages: list[str]) -> list[str]:
    pages = [drop_dot_leaders(p) for p in drop_repeated_edges([p.translate(LIGATURES) for p in pages])]
    words = set(re.findall(r"\w+", _HYPHEN.sub(" ", "\n".join(pages)).lower()))
    return [join_hyphens(p, words).strip() for p in pages]


def docx_cell(text: str) -> str:
    """One table cell on one line: its lines joined with "; "."""
    return "; ".join(ln.strip() for ln in text.splitlines() if ln.strip())


# --- readers ------------------------------------------------------------------------------------------------------

def _pdf(path: Path):
    try:
        import pypdf
    except ImportError:
        raise MissingExtra(".pdf") from None
    try:
        reader = pypdf.PdfReader(path)
        if reader.is_encrypted and not _open_with_empty_password(reader):
            raise Unreadable("encrypted PDF")
        pages = [(p.extract_text() or "").strip() for p in reader.pages]
        labels = list(reader.page_labels) if "/PageLabels" in reader.trailer["/Root"] else None
    except pypdf.errors.PdfReadError as e:
        raise Unreadable(f"not a readable PDF ({e})") from None
    if not pages or sum(len(p) for p in pages) / len(pages) < MIN_CHARS_PER_PAGE:
        raise Unreadable("no text layer (scanned?)")
    starts, text = [], ""
    for p in clean_pages(pages):
        if starts:
            text += "\n\n"
        starts.append(len(text))
        text += p
    return text + "\n", starts, None, labels


def _open_with_empty_password(reader) -> bool:
    """An owner-password-only PDF (empty user password) opens like any viewer opens it; True if it did."""
    try:
        return bool(reader.decrypt(""))
    except Exception:  # pypdf raises DependencyError for AES without its crypto extra, others for broken encryption
        return False


def _docx(path: Path):
    try:
        import docx
        from docx.table import Table
    except ImportError:
        raise MissingExtra(".docx") from None
    try:
        d = docx.Document(str(path))
    except Exception as e:  # python-docx raises PackageNotFoundError, KeyError or BadZipFile for a broken file
        raise Unreadable(f"not a readable DOCX ({type(e).__name__})") from None
    blocks, title, first = [], None, None
    for item in d.iter_inner_content():
        if isinstance(item, Table):
            rows = [" | ".join(docx_cell(c.text) for c in row.cells) for row in item.rows]
            if rows:
                blocks.append("\n".join(rows))
            continue
        t = item.text.strip()
        if not t:
            continue
        if title is None and item.style is not None and item.style.name in ("Title", "Heading 1"):
            title = t
        first = first or t
        blocks.append(t)
    if title is None and first and len(first) < DOCX_TITLE_MAX:
        title = FirstParagraph(first)  # no Title / Heading 1 style: the first paragraph, if it is short enough to be a title
    return "\n\n".join(blocks).translate(LIGATURES) + "\n", None, title, None
