"""v0.5.0 non-news folder (docs/v0.5.0_design.md D6): 40 documents from the redstring_test corpus that are not in the
Stage B index, chosen by seeded random choice, copied without their metadata. No LLM calls; redstring_test is only read.

python research/nonnews_select.py <redstring_test corpus dir> <copy of stage_B/redstring.db>
  -> research/eval_sets/nonnews/corpus/ (the 40 files), SOURCES.csv (attribution, licences), selection.json
"""
import csv
import hashlib
import io
import json
import random
import re
import sqlite3
import sys
import zipfile
from pathlib import Path

from pypdf import PdfReader, PdfWriter

from redstring.ingest import file_text, split_front_matter

SEED = 20261224
QUOTA = {"pdf": 16, "docx": 8, "md": 8, "txt": 8}
MAX_PAGES, WORDS_PER_PAGE, MIN_WORDS = 15, 500, 300
# redistribution allowed without a "unless stated otherwise" / third-party caveat or a US-only scope
LICENCES = {
    "US federal government work (not subject to US copyright; 17 U.S.C. 105)",
    "CC BY 4.0 (attribute Federal Register of Legislation with download date)",
    "http://creativecommons.org/licenses/by/4.0/", "CC BY 4.0", "IETF Trust Legal Provisions (BCP 78)",
    "Apache-2.0", "CC BY-SA 2.5 (prose)"}
OUT = Path("research/eval_sets/nonnews")
EMPTY_CORE = (b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<cp:coreProperties xmlns:cp="http://schemas.'
              b'openxmlformats.org/package/2006/metadata/core-properties"/>')
EMPTY_APP = (b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Properties xmlns="http://schemas.openxmlformats'
             b'.org/officeDocument/2006/extended-properties"/>')


def strip_pdf(raw: bytes) -> bytes:
    w = PdfWriter(clone_from=PdfReader(io.BytesIO(raw)))
    w.metadata = None  # the /Info dictionary
    w._root_object.pop("/Metadata", None)  # XMP
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


def strip_docx(raw: bytes) -> bytes:
    src, out = zipfile.ZipFile(io.BytesIO(raw)), io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "docProps/core.xml":
                data = EMPTY_CORE
            elif item.filename == "docProps/app.xml":
                data = EMPTY_APP
            z.writestr(item, data)
    return out.getvalue()


def strip_text(raw: bytes) -> bytes:
    text = raw.decode("utf-8-sig")
    front, offset, _ = split_front_matter(text)
    return text[offset:].encode("utf-8") if front else raw


def main(corpus: Path, stage_b_db: Path) -> int:
    rows = list(csv.DictReader(open(corpus / "manifest.csv", encoding="utf-8")))
    in_b = {p.replace("\\", "/").split("/")[-1] for (p,) in sqlite3.connect(stage_b_db).execute("SELECT path FROM documents")}
    assert len(in_b) == 487, len(in_b)
    cand = sorted((r for r in rows if r["first_stage"] in ("C", "D") and r["filename"] not in in_b), key=lambda r: r["doc_id"])
    random.Random(SEED).shuffle(cand)
    chosen, rejected, have = [], [], {k: 0 for k in QUOTA}
    tmp = OUT / "corpus"
    tmp.mkdir(parents=True, exist_ok=True)
    assert not any(tmp.iterdir()), f"{tmp} is not empty"
    for r in cand:
        fmt = r["format"]
        if have[fmt] >= QUOTA[fmt]:
            continue
        why = None
        if r["expected_status"] != "indexed" or r["language"] != "en":
            why = "not indexable text / not English"
        elif r["license"] not in LICENCES:
            why = "licence: " + r["license"]
        elif fmt == "pdf" and int(r["page_count"]) > MAX_PAGES:
            why = f"{r['page_count']} pages"
        if why is None:
            src = corpus / "master_2000" / r["rel_path"]
            raw = src.read_bytes()
            text = file_text(src, raw)[0]
            words = len(text.split())
            letters = sum(c.isascii() and c.isalpha() for c in text) / max(1, sum(not c.isspace() for c in text))
            if fmt != "pdf" and words > MAX_PAGES * WORDS_PER_PAGE:
                why = f"{words} words"
            elif words < MIN_WORDS:
                why = f"only {words} words"
            elif letters < 0.6:
                why = f"letters share {letters:.2f} (not readable English text)"
        if why:
            rejected.append({"doc_id": r["doc_id"], "format": fmt, "reason": why})
            continue
        name = r["filename"].split("__", 1)[1]
        new = {"pdf": strip_pdf, "docx": strip_docx}.get(fmt, strip_text)(raw)
        dst = tmp / name
        assert not dst.exists(), name
        dst.write_bytes(new)
        after = file_text(dst, new)[0]
        expected = strip_text(raw).decode("utf-8-sig") if fmt in ("md", "txt") else text
        assert after == expected, f"text changed by metadata stripping: {name}"
        if fmt == "pdf":
            rd = PdfReader(dst)
            assert not rd.metadata and "/Metadata" not in rd.trailer["/Root"], name
        have[fmt] += 1
        chosen.append({"file": name, "doc_id": r["doc_id"], "format": fmt, "title": r["title"],
                       "source_org": r["source_org"], "original_url": r["original_url"],
                       "landing_url": r["landing_url"], "license": r["license"], "license_url": r["license_url"],
                       "publication_date": r["publication_date"], "pages_or_words": r["page_count"] or f"{words} words",
                       "sha256": hashlib.sha256(new).hexdigest()})
        if have == QUOTA:
            break
    assert have == QUOTA, have
    with open(OUT / "SOURCES.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(chosen[0]))
        w.writeheader()
        w.writerows(sorted(chosen, key=lambda c: c["file"]))
    (OUT / "selection.json").write_text(json.dumps({
        "seed": SEED, "quota": QUOTA, "max_pages": MAX_PAGES, "max_words_non_pdf": MAX_PAGES * WORDS_PER_PAGE,
        "min_words": MIN_WORDS, "licences": sorted(LICENCES), "candidates": len(cand), "chosen": len(chosen),
        "rejected_before_quota_filled": rejected}, indent=1), encoding="utf-8")
    print(have, len(rejected), "rejected")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
