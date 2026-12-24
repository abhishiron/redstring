"""Phase 5 Part 2 Step 7: PDF / DOCX loaders (optional extras), schema 2 with PDF pages, migration of a v0.1.0 index
(design docs/phase5_part2_steps67_design.md section 2). Fake embeddings; no network."""
import builtins
import importlib
import os
import shutil
import sqlite3
from pathlib import Path

import pytest

from redstring import loaders
from redstring.api import Redstring
from redstring.ask import document_passages
from redstring.store import Store

from test_index import fake_embeddings  # noqa: F401  (autouse fixture)

FIX = Path(__file__).parent / "fixtures" / "loaders"
DOCX = "2026-03-04 pilot review.docx"


def need(module: str):
    """Skip without the extra, except in CI (REDSTRING_REQUIRE_EXTRAS=1), where a missing extra fails the test."""
    if os.environ.get("REDSTRING_REQUIRE_EXTRAS") == "1":
        return importlib.import_module(module)
    return pytest.importorskip(module)


def _folder(tmp_path, *names):
    d = tmp_path / "docs"
    d.mkdir()
    for n in names:
        shutil.copy(FIX / n, d / n)
    return d


def _block(monkeypatch, *mods):
    real = builtins.__import__

    def imp(name, *a, **kw):
        if name.split(".")[0] in mods:
            raise ImportError(name)
        return real(name, *a, **kw)
    monkeypatch.setattr(builtins, "__import__", imp)


def test_pdf_text_pages_and_sidecar_metadata(tmp_path):
    need("pypdf")
    text, pages, title, labels = loaders.extract(FIX / "pilot_report.pdf")
    assert pages == [0, text.index("Page two")] and title is None and labels is None
    assert "Polling runs every 30 seconds" in text and "Customer SMS remains disabled." in text
    rs = Redstring(_folder(tmp_path, "pilot_report.pdf", "metadata.jsonl"))
    r = rs.index()
    assert r.added == ["pilot_report.pdf"] and r.skipped == []
    (d,) = rs.documents()
    assert (d["title"], d["source"], d["date"]) == ("pilot_report", "pilot team", "2026-06-24")  # sidecar, then stem
    (c,) = rs.store().chunks("pilot_report.pdf")
    assert (c["page_start"], c["page_end"]) == (1, 2) and c["line_start"] == 1
    assert rs.index().unchanged == 1  # incremental like text files


def test_docx_text_table_title_and_filename_date(tmp_path):
    need("docx")
    text, pages, title, labels = loaders.extract(FIX / DOCX)
    assert pages is None and title == "Pilot review"
    assert "Item | Status\nCSV export | Deferred" in text and text.index("Maya") < text.index("Predictive")
    rs = Redstring(_folder(tmp_path, DOCX))
    rs.index()
    (d,) = rs.documents()
    assert (d["title"], d["date"]) == ("Pilot review", "2026-03-04")  # heading, file name; embedded title ignored
    assert '"title": "heading"' in d["metadata_from"] and '"date": "filename"' in d["metadata_from"]
    (c,) = rs.store().chunks(DOCX)
    assert c["page_start"] is None  # DOCX cites by line


def test_scanned_and_encrypted_pdfs_are_skipped_with_reasons(tmp_path):
    need("pypdf")
    r = Redstring(_folder(tmp_path, "scanned.pdf", "encrypted.pdf")).index()
    assert r.added == [] and sorted(r.skipped) == [("encrypted.pdf", "encrypted PDF"),
                                                   ("scanned.pdf", "no text layer (scanned?)")]


def test_owner_password_only_pdf_is_read(tmp_path):
    need("pypdf")
    text, pages, _, _ = loaders.extract(FIX / "owner_only.pdf")
    assert "Polling runs every 30 seconds" in text and len(pages) == 2
    r = Redstring(_folder(tmp_path, "owner_only.pdf", "encrypted.pdf")).index()
    assert r.added == ["owner_only.pdf"] and r.skipped == [("encrypted.pdf", "encrypted PDF")]


def test_missing_extra_lists_the_file_and_indexes_nothing(tmp_path, monkeypatch):
    _block(monkeypatch, "pypdf", "docx")
    r = Redstring(_folder(tmp_path, "pilot_report.pdf", DOCX)).index()
    assert r.added == [] and sorted(r.skipped) == [(DOCX, "install redstring-kg[docx]"),
                                                   ("pilot_report.pdf", "install redstring-kg[pdf]")]


def test_text_only_folder_is_the_same_with_and_without_extras(tmp_path, monkeypatch):
    def snapshot(folder):
        Redstring(folder).index()
        db = sqlite3.connect(folder / ".redstring" / "redstring.db")
        docs = db.execute("SELECT path, sha256, title, source, date, metadata_from FROM documents ORDER BY path").fetchall()
        chunks = db.execute("SELECT ord, text, char_start, char_end, line_start, line_end, page_start FROM chunks"
                            " ORDER BY doc_id, ord").fetchall()
        return docs, chunks
    src = FIX / "v010_index"
    with_extras = tmp_path / "a"
    shutil.copytree(src, with_extras, ignore=shutil.ignore_patterns(".redstring"))
    without = tmp_path / "b"
    shutil.copytree(src, without, ignore=shutil.ignore_patterns(".redstring"))
    a = snapshot(with_extras)
    _block(monkeypatch, "pypdf", "docx")
    assert snapshot(without) == a


def test_v010_index_is_migrated_forward(tmp_path):
    folder = tmp_path / "old"
    shutil.copytree(FIX / "v010_index", folder)
    db = folder / ".redstring" / "redstring.db"
    raw = sqlite3.connect(db)
    assert raw.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone() == ("1",)
    assert "page_start" not in {r[1] for r in raw.execute("PRAGMA table_info(chunks)")}
    raw.close()
    s = Store(db)
    cols = {r["name"] for r in s.db.execute("PRAGMA table_info(chunks)")}
    assert {"page_start", "page_end"} <= cols
    # older versions compare schema_version with their own and refuse the migrated index ("built with other settings")
    assert s.db.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0] == "3"
    assert s.fts and s.db.execute("SELECT COUNT(*) FROM chunks_fts").fetchone()[0] == 2  # keyword index built
    chunks, vecs = s.index()
    assert len(chunks) == 2 and all(c["page_start"] is None for c in chunks) and vecs.shape[0] == 2
    assert "page_labels" in {r["name"] for r in s.db.execute("PRAGMA table_info(documents)")}
    s.db.execute("ALTER TABLE documents DROP COLUMN page_labels")  # a schema-2 index migrated before the column
    s.close()
    s = Store(db)
    assert "page_labels" in {r["name"] for r in s.db.execute("PRAGMA table_info(documents)")}
    s.close()
    Store(db).close()  # opening again is a no-op
    r = Redstring(folder).index()
    assert r.unchanged == 2 and r.added == r.updated == []


def test_merged_passage_keeps_its_page_range():
    base = {"path": "r.pdf", "date": None, "title": None, "source": None}
    a = {**base, "text": "one", "char_start": 0, "char_end": 10, "line_start": 1, "line_end": 2, "page_start": 1,
         "page_end": 1}
    b = {**base, "text": "two", "char_start": 9, "char_end": 30, "line_start": 2, "line_end": 4, "page_start": 1,
         "page_end": 2}
    (p,) = document_passages([a, b])
    assert (p["page_start"], p["page_end"], p["line_end"]) == (1, 2, 4)
    (m,) = document_passages([{**a, "page_start": None, "page_end": None}])
    assert m["page_start"] is None


def test_cli_shows_pdf_pages_and_text_lines():
    from redstring.ask import Citation
    from redstring.cli import citation_line
    pdf = Citation(1, "r.pdf", 1, 4, 0, 9, "Report", None, "2026-06-24", "t", 1, 2)
    assert citation_line(pdf) == "[1] r.pdf p. 1–2  Report | 2026-06-24"
    assert citation_line(Citation(2, "r.pdf", 5, 6, 0, 9, None, None, None, "t", 2, 2)) == "[2] r.pdf p. 2"
    md = Citation(3, "a.md", 3, 7, 0, 9, None, None, None, "t")
    assert citation_line(md) == "[3] a.md:3-7"  # unchanged v0.1 form
    assert (pdf.line_start, pdf.line_end) == (1, 4)  # --json (asdict) keeps line ranges


# --- cleaning (Step 7 fixes) ------------------------------------------------------------------------------------

def test_ligatures_become_plain_letters_and_nothing_else_changes():
    assert "ﬁne ﬂow eﬀect oﬃce waﬄe ﬅ ﬆ".translate(loaders.LIGATURES) == "fine flow effect office waffle st st"
    assert "café ½ ² Ⅳ".translate(loaders.LIGATURES) == "café ½ ² Ⅳ"  # not NFKC


def test_hyphenation_joins_only_words_seen_elsewhere():
    pages = ["a pre-trained represen-\ntation", "the representation is comma-\nseparated"]
    assert loaders.clean_pages(pages) == ["a pre-trained representation", "the representation is comma-separated"]


def test_repeated_headers_and_footers_dropped_from_page_edges_only():
    page = "RFC 9110 HTTP Semantics June 2022\n{w} opens.\n{w} closes.\nFielding, et al. Standards Track Page {n}"
    words = ["Alpha", "Beta", "Gamma", "Delta"]
    pages = [page.format(n=n, w=w) for n, w in enumerate(words, 1)] + [
        "Body.\nRFC 9110 HTTP Semantics June 2022 is cited here\nEnd"]
    out = loaders.clean_pages(pages)
    assert out[0] == "Alpha opens.\nAlpha closes." and out[3] == "Delta opens.\nDelta closes."
    assert "cited here" in out[4]  # a different line: kept
    three = [page.format(n=n, w=w) for n, w in enumerate(words[:3], 1)]
    assert loaders.clean_pages(three)[0].startswith("RFC 9110")  # fewer than 4 pages: untouched


def test_dot_leader_contents_lines_dropped():
    page = ("Contents\nAbout the Federal Reserve ................................ 1\n"
            "1 Overview .......................................... 1\nPreface ......... iv\n"
            "The Board of Governors and the Government Performance and Results Act ........ 178\n"
            "The rate was 5.25 ... then 5.5 in 2023\nA long entry title that runs on and on .... 12")
    assert loaders.drop_dot_leaders(page) == ("Contents\nThe rate was 5.25 ... then 5.5 in 2023\n"
                                              "A long entry title that runs on and on .... 12")


def test_pdf_page_labels_used_when_present(tmp_path):
    need("pypdf")
    from redstring.ask import _pages
    assert loaders.extract(FIX / "labelled.pdf")[3] == ["iv", "1"]
    rs = Redstring(_folder(tmp_path, "labelled.pdf", "pilot_report.pdf"))
    rs.index()
    chunks, _ = rs.store().index()
    got = {c["path"]: _pages(c) for c in chunks}
    assert got == {"labelled.pdf": ("iv", "1", "label"), "pilot_report.pdf": (1, 2, "position")}


def test_docx_title_falls_back_to_short_first_paragraph_and_cells_stay_on_one_line(tmp_path):
    need("docx")
    text, _, title, _ = loaders.extract(FIX / "unstyled.docx")
    assert title == "CampusOne: A Campus System"
    assert "Garv Goel; Student; MSIT Delhi | Dr. P. Sehrawat; Faculty Guide" in text
    assert loaders.docx_cell("a\n\n b \nc") == "a; b; c"


def test_docx_first_paragraph_title_is_recorded_as_such(tmp_path):
    need("docx")
    rs = Redstring(_folder(tmp_path, "unstyled.docx"))
    rs.index()
    (d,) = rs.documents()
    assert d["title"] == "CampusOne: A Campus System" and '"title": "first_paragraph"' in d["metadata_from"]


def test_extractor_version_is_in_pdf_fingerprint_only(tmp_path, monkeypatch):
    need("pypdf")
    from redstring.ingest import read_document
    d = _folder(tmp_path, "pilot_report.pdf")
    (d / "a.md").write_text("# A\n\ntext\n", encoding="utf-8")
    before = {n: read_document(d / n, d, {})["sha256"] for n in ("pilot_report.pdf", "a.md")}
    monkeypatch.setattr(loaders, "EXTRACTOR_VERSION", "next")
    after = {n: read_document(d / n, d, {})["sha256"] for n in ("pilot_report.pdf", "a.md")}
    assert after["pilot_report.pdf"] != before["pilot_report.pdf"] and after["a.md"] == before["a.md"]
