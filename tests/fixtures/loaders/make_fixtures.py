"""Rebuild the loader fixtures (committed; run only to change them): python tests/fixtures/loaders/make_fixtures.py
Needs pypdf and python-docx. The text PDF is written by hand (Helvetica, one text line per row) so it needs no PDF
writer library."""
from pathlib import Path

HERE = Path(__file__).parent
PAGES = [["Harborline pilot report", "Polling runs every 30 seconds for Harborline.",
          "Omar owns the release checklist."],
         ["Page two: open items", "CSV export stays deferred until January.", "Customer SMS remains disabled."]]


def text_pdf(pages: list[list[str]]) -> bytes:
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for lines in pages:
        ops = "BT /F1 12 Tf 72 720 Td 16 TL " + " ".join(f"({ln}) Tj T*" for ln in lines) + " ET"
        objs.append(f"<< /Length {len(ops)} >>\nstream\n{ops}\nendstream")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {len(objs)} 0 R "
                    f"/Resources << /Font << /F1 3 0 R >> >> >>")
        kids.append(f"{len(objs)} 0 R")
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offsets = b"%PDF-1.4\n", []
    for n, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def main():
    import docx
    import pypdf
    (HERE / "pilot_report.pdf").write_bytes(text_pdf(PAGES))
    w = pypdf.PdfWriter()
    w.add_blank_page(612, 792)
    w.add_blank_page(612, 792)
    with open(HERE / "scanned.pdf", "wb") as f:
        w.write(f)
    w = pypdf.PdfWriter(clone_from=HERE / "pilot_report.pdf")
    w.encrypt("secret", algorithm="RC4-128")
    with open(HERE / "encrypted.pdf", "wb") as f:
        w.write(f)
    w = pypdf.PdfWriter(clone_from=HERE / "pilot_report.pdf")
    w.encrypt(user_password="", owner_password="owner", algorithm="RC4-128")  # opens without a password
    with open(HERE / "owner_only.pdf", "wb") as f:
        w.write(f)
    d = docx.Document()
    d.add_paragraph("Internal draft")
    d.add_heading("Pilot review", level=1)
    d.add_paragraph("Maya approved 30-second polling for Harborline.")
    t = d.add_table(rows=2, cols=2)
    for r, (a, b) in enumerate([("Item", "Status"), ("CSV export", "Deferred")]):
        t.cell(r, 0).text, t.cell(r, 1).text = a, b
    d.add_paragraph("Predictive ETA is held back.")
    d.core_properties.title = "Embedded title (ignored)"
    d.save(HERE / "2026-03-04 pilot review.docx")
    d = docx.Document()  # hand-formatted: no Title / Heading style, a multi-line table cell
    d.add_paragraph("CampusOne: A Campus System")
    t = d.add_table(rows=1, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = "Garv Goel\nStudent\nMSIT Delhi", "Dr. P. Sehrawat\nFaculty Guide"
    d.add_paragraph("Abstract. Attendance is recorded by location.")
    d.save(HERE / "unstyled.docx")
    w = pypdf.PdfWriter(clone_from=HERE / "pilot_report.pdf")  # page labels: "iv", then "1"
    w.set_page_label(0, 0, style="/r", start=4)
    w.set_page_label(1, 1, style="/D", start=1)
    with open(HERE / "labelled.pdf", "wb") as f:
        w.write(f)
    (HERE / "metadata.jsonl").write_text('{"path": "pilot_report.pdf", "source": "pilot team", "date": "2026-06-24"}\n',
                                         encoding="utf-8")


if __name__ == "__main__":
    main()
