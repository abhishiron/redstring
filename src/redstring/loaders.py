"""Text from PDF and DOCX files, for the optional extras redstring-kg[pdf] (pypdf) and redstring-kg[docx]
(python-docx). Neither library is imported until a file of that type is read.

Limits: no OCR (a PDF without a text layer is skipped), PDFs that need a password are skipped (owner-password-only
PDFs open), complex tables and multi-column layouts come out in the order the library gives (cell spans and column
alignment are lost), images, text boxes, headers, footers, comments and footnotes are not read, and .doc (binary
Word) is not supported.
"""
from pathlib import Path

EXTRAS = {".pdf": "pdf", ".docx": "docx"}
MIN_CHARS_PER_PAGE = 20  # below this on average a PDF has no usable text layer (scanned)


class MissingExtra(Exception):
    """The library for this file type is not installed."""

    def __init__(self, suffix: str):
        self.extra = EXTRAS[suffix]
        super().__init__(f"install redstring-kg[{self.extra}]")


class Unreadable(Exception):
    """The file cannot be read as text (reason in the message); it is skipped, not indexed."""


def extract(path: Path) -> tuple[str, list[int] | None, str | None]:
    """(text, char offset where each page starts or None, title from the document's first heading or None)."""
    suffix = path.suffix.lower()
    return _pdf(path) if suffix == ".pdf" else _docx(path)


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
    except pypdf.errors.PdfReadError as e:
        raise Unreadable(f"not a readable PDF ({e})") from None
    if not pages or sum(len(p) for p in pages) / len(pages) < MIN_CHARS_PER_PAGE:
        raise Unreadable("no text layer (scanned?)")
    starts, text = [], ""
    for p in pages:
        if starts:
            text += "\n\n"
        starts.append(len(text))
        text += p
    return text + "\n", starts, None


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
    blocks, title = [], None
    for item in d.iter_inner_content():
        if isinstance(item, Table):
            rows = [" | ".join(c.text.strip() for c in row.cells) for row in item.rows]
            if rows:
                blocks.append("\n".join(rows))
            continue
        t = item.text.strip()
        if not t:
            continue
        if title is None and item.style is not None and item.style.name in ("Title", "Heading 1"):
            title = t
        blocks.append(t)
    return "\n\n".join(blocks) + "\n", None, title
